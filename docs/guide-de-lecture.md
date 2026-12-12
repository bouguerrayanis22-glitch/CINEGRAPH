# Guide de lecture du code — CineGraph

## Ordre conseillé

| Ordre | Fichier | À quoi il sert |
|---:|---|---|
| 1 | `README.md` | Donne le but du projet, son lancement et ses limites principales. |
| 2 | `app.py` | Montre les contrôles de l'interface et l'ordre des actions utilisateur. |
| 3 | `src/cinegraph/config.py` | Présente les endpoints, délais et plafonds communs. |
| 4 | `src/cinegraph/sparql_client.py` | Explique le chargement des requêtes, les appels HTTP, le cache et les erreurs. |
| 5 | `src/cinegraph/wikidata.py` | Suit la recherche de candidats et la lecture des données Wikidata. |
| 6 | `src/cinegraph/dbpedia.py` | Montre comment une ressource DBpedia est confirmée et lue. |
| 7 | `src/cinegraph/fetch.py` | Relie les recherches aux sources et construit les résultats de récupération. |
| 8 | `src/cinegraph/models.py` | Définit les données transportées entre les modules. |
| 9 | `src/cinegraph/merge.py` | Explique la fusion prudente par identifiant confirmé. |
| 10 | `src/cinegraph/graph_model.py` | Convertit les données en nœuds et relations sans doublon. |
| 11 | `src/cinegraph/graph_view.py` | Prépare les éléments visuels et rend le graphe cliquable. |
| 12 | `src/cinegraph/app_logic.py` | Isole les règles de sélection, de réinitialisation et de messages. |
| 13 | `src/cinegraph/exploration_logic.py` | Décide ce qui peut être exploré et applique les limites. |
| 14 | `src/cinegraph/queries/` | Contient les requêtes `.rq` chargées par le client SPARQL. |
| 15 | `tests/` et `tests/fixtures/` | Montre comment les comportements sont vérifiés sans endpoint réel. |

## Trace complète d'une recherche « Inception »

La colonne « reçoit » indique l'entrée utile au passage ; « renvoie » décrit le résultat ou l'effet. Les appels réseau ci-dessous sont simulés par les tests. `fetch_film_cached` est un point d'orchestration, tandis que le cache des réponses est appliqué plus bas dans `sparql_client.py`.

| Fichier et fonction | Reçoit | Renvoie |
|---|---|---|
| `app.py::_search_film` | Le texte `Inception` et aucun QID sélectionné. | Ouvre un suivi d'appels réseau, appelle la récupération puis délègue le rendu du résultat. |
| `fetch.py::fetch_film_cached` | Le titre et éventuellement un QID. | Délègue à `fetch_film` et renvoie un `SourceResult`. |
| `fetch.py::fetch_film` | Le titre. | Coordonne candidats Wikidata, détails, DBpedia et résultat final ; gère les erreurs sous forme de statut. |
| `wikidata.py::search_films` | Le titre `Inception`. | Renvoie une liste de `FilmSearchResult` après recherche et validation. |
| `wikidata.py::_search_entity_candidates` | Le titre. | Appelle `wbsearchentities` avec une limite de 50 et renvoie des candidats QID/libellé. |
| `sparql_client.py::request_json` | URL API, paramètres de recherche et validateur de réponse. | Renvoie le JSON valide, depuis le cache ou après une requête. |
| `wikidata.py::_validate_film_candidates` | Les QID et le titre de recherche. | Envoie `film_candidats.rq` et transmet les résultats au parseur. |
| `sparql_client.py::query_sparql` | Nom de modèle, remplacements et endpoint Wikidata par défaut. | Charge le `.rq`, envoie la requête et renvoie le JSON SPARQL validé. |
| `wikidata.py::_parse_film_candidates` | Le JSON SPARQL, les candidats et le texte recherché. | Renvoie les films valides, avec libellé, année si connue, réalisateurs et ordre de pertinence. |
| `wikidata.py::get_film_details` | QID retenu et libellé de repli connu. | Lance cinq requêtes puis renvoie `FilmDetails` : personnes, distribution, genres, pays et date. |
| `dbpedia.py::get_film_details` | QID du film. | Cherche une ressource liée, vérifie `owl:sameAs`, lit ses propriétés et renvoie `DBpediaFilmDetails` ou `None`. |
| `fetch.py::_film_data` | Candidat choisi et détails des deux sources. | Construit `FilmData`, avec données et sources conservées séparément. |
| `merge.py::merge_film_data` | Le `FilmData` et son complément DBpedia facultatif. | Renvoie un `MergedFilm`, en refusant tout QID DBpedia différent. |
| `graph_model.py::build_film_graph` | Le `MergedFilm`. | Renvoie les listes de `GraphNode` et `GraphEdge` correspondant aux données disponibles. |
| `graph_model.py::add_to_graph` | Graphe, nœuds et relations calculés. | Ajoute les entités sans doublon et sans dépasser le plafond. |
| `app.py::_apply_fetch_result` | Le titre et `SourceResult`. | Met le graphe et les messages dans l'état de session. |
| `app.py::_render_graph_area` et `graph_view.py::render_graph_canvas` | Le graphe et le nœud précédemment sélectionné. | Affichent le graphe et renvoient l'identifiant cliqué ; aucun chargement de données n'est lancé par le clic. |
| `graph_view.py::prepare_node_details` | Le nœud sélectionné ou `None`. | Prépare les détails à afficher, séparément de leur rendu Streamlit. |

## Trois requêtes SPARQL à montrer

Ces explications suivent les clauses des fichiers du dépôt, sans envoyer de requête.

### 1. `src/cinegraph/queries/film_candidats.rq`

| Ligne ou clause | Explication simple |
|---|---|
| `SELECT DISTINCT` | Demande une seule ligne par combinaison de résultats distincte. |
| `?film`, les variables `?filmLabel...`, `?releaseDate`, `?director...` | Demande l'identifiant du film, ses libellés, sa date et les informations de ses réalisateurs. |
| `VALUES ?film { __FILM_QIDS__ }` | Limite la vérification à la liste de QID fournie par la recherche. |
| `?film wdt:P31/wdt:P279* wd:Q11424.` | Garde les éléments déclarés comme films, directement ou par une sous-classe. |
| Les trois clauses `OPTIONAL` sur `rdfs:label` | Demande les libellés fr, en et mul ; une langue absente n'élimine pas le film. |
| Le bloc `OPTIONAL` avec `MIN(?date)` | Cherche la date de sortie la plus ancienne disponible. |
| Le bloc `OPTIONAL` avec `wdt:P57 ?director` | Ajoute les réalisateurs et leurs libellés lorsqu'ils existent. |
| `ORDER BY ?film ?director` | Rend l'ordre des lignes déterministe par film et réalisateur. |
| `LIMIT 500` | Empêche la requête de renvoyer un résultat sans borne. |

### 2. `src/cinegraph/queries/film_distribution.rq`

| Ligne ou clause | Explication simple |
|---|---|
| `VALUES ?film { __FILM_QID__ }` | Travaille sur le film choisi. |
| Le sous-select `COUNT(DISTINCT ?actorItem)` | Compte le nombre total d'acteurs différents pour l'avertissement. |
| `?film p:P161 ?statement` puis `ps:P161 ?actor` | Lit les acteurs et leurs déclarations Wikidata. |
| `OPTIONAL { ?statement pq:P1545 ?ordinal. }` | Lit leur ordre éditorial s'il est renseigné. |
| Les trois `OPTIONAL` de labels | Cherche les libellés fr, en et mul sans inventer ceux qui manquent. |
| `ORDER BY` sur ordre puis QID | Place d'abord les acteurs ordonnés ; trie les autres de façon stable. |
| `LIMIT 20` | Renvoie au plus vingt acteurs à afficher. |

### 3. `src/cinegraph/queries/dbpedia_sameas_exact.rq`

| Ligne ou clause | Explication simple |
|---|---|
| `PREFIX owl: ...` | Donne un nom court au vocabulaire qui contient `sameAs`. |
| `VALUES ?resource { __DBPEDIA_RESOURCE__ }` | Fixe la ressource DBpedia candidate à vérifier. |
| `VALUES ?wikidataUri { __WIKIDATA_ENTITY_URI__ }` | Fixe l'identifiant Wikidata attendu. |
| `?resource owl:sameAs ?wikidataUri.` | Demande si le lien exact entre ces deux valeurs existe. |
| `SELECT DISTINCT ?resource ?wikidataUri` | Renvoie les deux identifiants si la déclaration est présente. |
| `LIMIT 1` | La requête ne demande qu'une confirmation. |

## Tests utiles pour suivre la trace

- `tests/test_wikidata.py::test_search_inception_returns_one_film_and_deduplicates_directors` vérifie la recherche Wikidata avec une réponse simulée.
- `tests/test_fetch.py::test_fetch_success_keeps_both_sources_and_wikidata_provenance` vérifie l'orchestration des deux sources.
- `tests/test_merge.py::test_fuses_film_and_completes_only_missing_wikidata_fields` vérifie les règles de fusion.
- `tests/test_graph_model.py::test_builds_reference_inception_graph_with_exact_nodes_edges_and_sources` vérifie les nœuds et relations générés.
- `tests/test_app.py::test_clicked_node_is_stored_and_shown_in_details` vérifie qu'un clic change les détails sans relancer la recherche.
