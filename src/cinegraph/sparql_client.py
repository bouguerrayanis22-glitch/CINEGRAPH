"""Client HTTP minimal pour les requêtes SPARQL."""

from __future__ import annotations

import math
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Callable, Iterator

import requests
import streamlit as st

from cinegraph import config
from cinegraph.config import REQUEST_TIMEOUT_SECONDS, USER_AGENT, WIKIDATA_ENDPOINT

QUERY_DIRECTORY = Path(__file__).with_name("queries")
RETRY_PAUSE_SECONDS = 2
MAX_RETRY_AFTER_SECONDS = 600
QID_PATTERN = re.compile(r"^Q[0-9]+$")


@dataclass
class RequestSequence:
    """État de cadence et de progression partagé par un parcours de recherche."""

    on_progress: Callable[[int], None] | None = None
    request_count: int = 0
    last_request_completed_at: float | None = None
    progress_defer_depth: int = 0
    max_attempts: int | None = None

    def report_progress(self) -> None:
        if self.on_progress is not None and self.progress_defer_depth == 0:
            self.on_progress(self.request_count)


_ACTIVE_REQUEST_SEQUENCE: ContextVar[RequestSequence | None] = ContextVar(
    "cinegraph_request_sequence",
    default=None,
)
_JSON_RESPONSE_CACHE_ENABLED: ContextVar[bool] = ContextVar(
    "cinegraph_json_response_cache_enabled",
    default=True,
)


@contextmanager
def request_sequence(
    on_progress: Callable[[int], None] | None = None,
    *,
    max_attempts: int | None = None,
) -> Iterator[RequestSequence]:
    """Ouvre un parcours isolé afin de cadencer et compter ses vrais appels réseau."""
    if max_attempts is not None and (
        isinstance(max_attempts, bool)
        or not isinstance(max_attempts, int)
        or max_attempts < 0
    ):
        raise ValueError("max_attempts doit être un entier positif ou nul.")
    sequence = RequestSequence(
        on_progress=on_progress,
        max_attempts=max_attempts,
    )
    token = _ACTIVE_REQUEST_SEQUENCE.set(sequence)
    try:
        yield sequence
    finally:
        _ACTIVE_REQUEST_SEQUENCE.reset(token)


@contextmanager
def defer_request_progress() -> Iterator[None]:
    """Diffère les mises à jour UI jusqu'à la sortie d'un bloc mis en cache."""
    sequence = _ACTIVE_REQUEST_SEQUENCE.get()
    if sequence is None:
        yield
        return

    start_count = sequence.request_count
    sequence.progress_defer_depth += 1
    try:
        yield
    finally:
        sequence.progress_defer_depth -= 1
        if sequence.request_count > start_count:
            sequence.report_progress()


@contextmanager
def uncached_json_responses() -> Iterator[None]:
    """Désactive le cache des réponses brutes dans un parcours déjà mis en cache."""
    token = _JSON_RESPONSE_CACHE_ENABLED.set(False)
    try:
        yield
    finally:
        _JSON_RESPONSE_CACHE_ENABLED.reset(token)


class RemoteRequestError(RuntimeError):
    """Erreur réseau distante présentée en français."""


class RequestBudgetExceededError(RemoteRequestError):
    """Le parcours a atteint son budget d'appels réseau."""

    def __init__(self, max_attempts: int) -> None:
        super().__init__(
            f"Le budget de {max_attempts} tentatives réseau est atteint."
        )
        self.max_attempts = max_attempts


class ConnectionFailureError(RemoteRequestError):
    """Connexion impossible après la reprise autorisée."""


class ReadTimeoutError(RemoteRequestError):
    """Le serveur ne répond pas dans le délai de lecture."""


class HttpResponseError(RemoteRequestError):
    """Le serveur a répondu avec un statut HTTP d'erreur."""

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


class InvalidJsonResponseError(RemoteRequestError):
    """Le serveur a renvoyé un document qui n'est pas du JSON valide."""


class InvalidSparqlResponseError(RemoteRequestError):
    """Le JSON SPARQL ne contient pas la structure attendue."""


def parse_retry_after(
    value: str | None,
    *,
    now: datetime | None = None,
) -> int | None:
    """Convertit Retry-After en secondes, bornées à dix minutes."""
    if not isinstance(value, str) or not value.strip():
        return None

    header_value = value.strip()
    if re.fullmatch(r"[0-9]+", header_value):
        return min(int(header_value), MAX_RETRY_AFTER_SECONDS)

    try:
        retry_at = parsedate_to_datetime(header_value)
    except (TypeError, ValueError, OverflowError):
        return None
    if retry_at.tzinfo is None:
        return None

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    seconds = max(0, math.ceil((retry_at - current_time).total_seconds()))
    return min(seconds, MAX_RETRY_AFTER_SECONDS)


def validate_qid(qid: str) -> str:
    """Valide et renvoie un identifiant Wikidata de forme Q suivie de chiffres."""
    if not isinstance(qid, str) or QID_PATTERN.fullmatch(qid) is None:
        raise ValueError(f"Identifiant Wikidata invalide : {qid!r}")
    return qid


def format_qid_values(qids: list[str] | tuple[str, ...]) -> str:
    """Construit des valeurs wd:Q... après validation de chaque identifiant."""
    if not qids:
        raise ValueError("La liste des identifiants Wikidata ne peut pas être vide.")
    return " ".join(f"wd:{validate_qid(qid)}" for qid in qids)


def escape_sparql_literal(value: str) -> str:
    """Échappe le contenu d'un littéral SPARQL, sans ajouter ses guillemets."""
    if not isinstance(value, str):
        raise TypeError("La saisie à échapper doit être du texte.")
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


def load_query_template(
    query_name: str,
    replacements: dict[str, str] | None = None,
) -> str:
    """Lit un modèle `.rq` en UTF-8 et applique ses marqueurs validés."""
    if Path(query_name).name != query_name or not query_name.endswith(".rq"):
        raise ValueError(f"Nom de requête invalide : {query_name!r}")

    query_path = QUERY_DIRECTORY / query_name
    try:
        query = query_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FileNotFoundError(f"Fichier de requête introuvable : {query_name}") from exc

    for marker, replacement in (replacements or {}).items():
        if not marker.startswith("__") or not marker.endswith("__"):
            raise ValueError(f"Marqueur de requête invalide : {marker!r}")
        if marker not in query:
            raise ValueError(f"Marqueur absent du modèle {query_name} : {marker}")
        query = query.replace(marker, replacement)

    unresolved = re.findall(r"__[A-Z][A-Z0-9_]*__", query)
    if unresolved:
        raise ValueError(f"Marqueurs non remplacés dans {query_name} : {unresolved}")
    return query


def _wait_for_request_slot(sequence: RequestSequence | None) -> None:
    if sequence is None or sequence.last_request_completed_at is None:
        return

    minimum_interval = config.NETWORK_REQUEST_MIN_INTERVAL_SECONDS
    elapsed = monotonic() - sequence.last_request_completed_at
    remaining = minimum_interval - elapsed
    if remaining > 0:
        sleep(remaining)


def _send_request(
    url: str,
    *,
    request_method: str,
    headers: dict[str, str],
    timeout: int,
    params: dict[str, Any] | None,
    data: dict[str, str] | None,
    sequence: RequestSequence | None,
) -> requests.Response:
    _wait_for_request_slot(sequence)
    if sequence is not None:
        if (
            sequence.max_attempts is not None
            and sequence.request_count >= sequence.max_attempts
        ):
            raise RequestBudgetExceededError(sequence.max_attempts)
        sequence.request_count += 1
    try:
        if request_method == "GET":
            return requests.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout,
            )
        return requests.post(
            url,
            data=data,
            headers=headers,
            timeout=timeout,
        )
    finally:
        if sequence is not None:
            sequence.last_request_completed_at = monotonic()


def _request_json_uncached(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    timeout: int = REQUEST_TIMEOUT_SECONDS,
    params: dict[str, Any] | None = None,
    data: dict[str, str] | None = None,
    sequence: RequestSequence | None = None,
    payload_validator: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Effectue un GET/POST JSON; reprend une seule fois les erreurs de connexion."""
    request_method = method.upper()
    if request_method not in {"GET", "POST"}:
        raise ValueError(f"Méthode HTTP non prise en charge : {method}")

    for attempt in range(2):
        try:
            response = _send_request(
                url,
                request_method=request_method,
                headers=headers,
                timeout=timeout,
                params=params,
                data=data,
                sequence=sequence,
            )
        except requests.exceptions.ReadTimeout as exc:
            raise ReadTimeoutError(
                f"Le serveur n'a pas répondu dans le délai de lecture de {timeout} s."
            ) from exc
        except requests.exceptions.ConnectTimeout as exc:
            if attempt == 0:
                sleep(RETRY_PAUSE_SECONDS)
                continue
            raise ConnectionFailureError(
                "La connexion au serveur a expiré après une nouvelle tentative."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            if attempt == 0:
                sleep(RETRY_PAUSE_SECONDS)
                continue
            raise ConnectionFailureError(
                "Connexion impossible au serveur après une nouvelle tentative."
            ) from exc

        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            status = response.status_code
            retry_after_seconds = (
                parse_retry_after(response.headers.get("Retry-After"))
                if status == 429
                else None
            )
            raise HttpResponseError(
                status,
                f"Le serveur a renvoyé l'erreur HTTP {status}.",
                retry_after_seconds=retry_after_seconds,
            ) from exc

        try:
            payload = response.json()
        except (ValueError, requests.exceptions.JSONDecodeError) as exc:
            raise InvalidJsonResponseError(
                "Le serveur a renvoyé une réponse qui n'est pas du JSON valide."
            ) from exc
        if not isinstance(payload, dict):
            raise InvalidJsonResponseError(
                "La réponse JSON du serveur n'a pas la forme d'un objet."
            )
        if payload_validator is not None:
            payload_validator(payload)
        return payload

    raise AssertionError("La boucle de reprise doit retourner ou lever une erreur.")


@st.cache_data(
    ttl=config.NETWORK_RESPONSE_CACHE_TTL_SECONDS,
    show_spinner=False,
)
def _cached_request_json(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    timeout: int,
    params: dict[str, Any] | None,
    data: dict[str, str] | None,
    _sequence: RequestSequence | None,
    _payload_validator: Callable[[dict[str, Any]], Any] | None,
) -> dict[str, Any]:
    """Cache uniquement les réponses JSON valides, sans émettre d'éléments UI."""
    return _request_json_uncached(
        url,
        method=method,
        headers=headers,
        timeout=timeout,
        params=params,
        data=data,
        sequence=_sequence,
        payload_validator=_payload_validator,
    )


def request_json(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    timeout: int = REQUEST_TIMEOUT_SECONDS,
    params: dict[str, Any] | None = None,
    data: dict[str, str] | None = None,
    payload_validator: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Renvoie une réponse JSON valide, avec cache optionnel sans effet UI."""
    sequence = _ACTIVE_REQUEST_SEQUENCE.get()
    previous_count = sequence.request_count if sequence is not None else 0
    try:
        if not _JSON_RESPONSE_CACHE_ENABLED.get():
            return _request_json_uncached(
                url,
                method=method,
                headers=headers,
                timeout=timeout,
                params=params,
                data=data,
                sequence=sequence,
                payload_validator=payload_validator,
            )
        return _cached_request_json(
            url,
            method=method,
            headers=headers,
            timeout=timeout,
            params=params,
            data=data,
            _sequence=sequence,
            _payload_validator=payload_validator,
        )
    finally:
        if (
            sequence is not None
            and sequence.request_count > previous_count
            and sequence.progress_defer_depth == 0
        ):
            sequence.report_progress()


def query_sparql(
    query_name: str,
    replacements: dict[str, str] | None = None,
    *,
    endpoint: str = WIKIDATA_ENDPOINT,
) -> dict[str, Any]:
    """Lit un fichier `.rq`, envoie la requête et renvoie la réponse JSON brute."""
    query = load_query_template(query_name, replacements)
    return request_json(
        endpoint,
        method="POST",
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": USER_AGENT,
        },
        data={"query": query},
        payload_validator=sparql_bindings,
    )


def sparql_bindings(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Renvoie les bindings SPARQL; une réponse vide produit une liste vide."""
    try:
        bindings = payload["results"]["bindings"]
    except (KeyError, TypeError) as exc:
        raise InvalidSparqlResponseError(
            "La réponse SPARQL ne contient pas de liste de résultats valide."
        ) from exc
    if not isinstance(bindings, list):
        raise InvalidSparqlResponseError(
            "La liste des résultats SPARQL a un format invalide."
        )
    return bindings
