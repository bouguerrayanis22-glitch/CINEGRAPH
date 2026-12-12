## Version orale

CineGraph aide à voir les liens entre les films et les personnes du cinéma.
Je peux chercher le titre d'un film ou le nom d'une personne.
Wikidata trouve les résultats et vérifie les informations.
DBpedia peut ajouter des informations si le lien entre les deux bases est confirmé.
La fusion évite les doublons et garde l'origine de chaque information.
Le graphe montre les films, les personnes, les genres, les pays et les années.
Un clic sur un élément affiche ses détails sans lancer une nouvelle recherche.
Explorer ajoute des éléments voisins, dans une limite prévue.
La recherche par genre et par pays, le mode hors ligne et le plan B pyvis ont été abandonnés.
Les tests vérifient l'application sans appeler les vrais services.

## Glossaire

- **SPARQL** : langage qui pose des questions à un graphe de données, par exemple demander le réalisateur d'Inception.
- **Endpoint** : adresse web qui reçoit une question SPARQL, comme l'adresse de Wikidata utilisée par CineGraph.
- **QID** : identifiant d'un élément Wikidata, comme `Q25188` pour Inception.
- **`owl:sameAs`** : lien qui déclare que deux identifiants désignent la même chose, comme la ressource DBpedia d'Inception et `Q25188`.
- **Graphe de connaissances** : données présentées comme des éléments liés, par exemple le film Inception et son réalisateur.
- **Provenance** : origine d'une information, indiquée dans CineGraph comme Wikidata ou DBpedia.
- **Cache** : mémoire temporaire d'une réponse valide, gardée dix minutes pour éviter de refaire le même appel.
- **Plafond** : nombre maximal autorisé, par exemple 150 nœuds dans un graphe.
- **Nœud** : élément du graphe, comme le film Inception.
- **Relation** : lien nommé entre deux nœuds, comme « réalisé par » entre Inception et Christopher Nolan.

# Rapport des fichiers — CineGraph

## Vue d'ensemble

CineGraph est une application Streamlit qui construit et affiche un graphe de connaissances sur les films et les personnes du cinéma.
La recherche textuelle passe par le service `wbsearchentities`, puis Wikidata vérifie les candidats et fournit les données du graphe.
DBpedia est une source complémentaire, admise uniquement après confirmation d'un lien `owl:sameAs` non ambigu.
La fusion conserve la provenance des informations et ne rapproche pas deux personnes par leur seul nom.
Le graphe interactif affiche les films, personnes, genres, pays et années, avec leurs relations et un panneau de détails.
Explorer ajoute des voisins en quantité limitée ; le mode hors ligne, l'étape 11 (recherche par genre et pays) et le plan B pyvis sont abandonnés.

## Fichiers et dossiers

Les descriptions ci-dessous suivent les appels et imports du code actuel. Les fonctions mentionnées sont les principaux points d'entrée, pas l'inventaire exhaustif des symboles.

| fichier ou dossier | rôle en une phrase | fonctions principales (nom + ce qu'elle fait en 8 mots) | utilisé par | testé par |
|---|---|---|---|---|
| `app.py` | Assemble l'interface Streamlit, les recherches et les actions du graphe. | `_search_film` : récupère, fusionne et affiche un film ; `_search_person` : récupère une personne et ses films ; `_explore_selected_node` : ajoute les voisins sélectionnés ; `_render_graph_area` : affiche graphe, compteur et détails. | Streamlit lance ce fichier comme point d'entrée. | `tests/test_app.py` |
| `src/cinegraph/__init__.py` | Marque le paquet Python `cinegraph`. | Aucun traitement métier. | Les modules importent le paquet. | Couvert indirectement par les imports de la suite. |
| `src/cinegraph/config.py` | Regroupe endpoints, délais, plafonds, langues et User-Agent. | Constantes de configuration : fixent le comportement réseau et les limites. | Client SPARQL, Wikidata, DBpedia, récupération et interface. | `tests/test_config.py`, `tests/test_sparql_client.py`, tests de récupération et graphe. |
| `src/cinegraph/sparql_client.py` | Charge les modèles SPARQL et gère requêtes HTTP, cache, cadence et erreurs. | `load_query_template` : charge et valide un modèle SPARQL ; `query_sparql` : envoie une requête SPARQL formatée ; `request_json` : récupère et met en cache du JSON ; `request_sequence` : compte et cadence un parcours réseau. | `wikidata.py` et `dbpedia.py`. | `tests/test_sparql_client.py`, `tests/test_retry_after.py`, `tests/test_dbpedia.py`, `tests/test_wikidata.py`. |
| `src/cinegraph/wikidata.py` | Recherche et valide les films/personnes et parse leurs détails Wikidata. | `search_films` : valide les candidats comme films ; `search_people` : valide les candidats selon leur rôle ; `get_film_details` : charge les cinq ensembles de détails ; `get_person_films` : charge jusqu'à vingt films légers. | `fetch.py` pour recherche et exploration. | `tests/test_wikidata.py`, `tests/test_person_queries.py`, `tests/test_fetch.py`, `tests/test_exploration_fetch.py`. |
| `src/cinegraph/dbpedia.py` | Découvre des ressources DBpedia confirmées et parse leurs propriétés complémentaires. | `find_film_resource` : confirme une ressource DBpedia par QID ; `get_film_details` : charge les propriétés du film confirmé ; `get_person_details` : charge les descriptions d'une personne liée. | `fetch.py`. | `tests/test_dbpedia.py`, `tests/test_fetch.py`. |
| `src/cinegraph/fetch.py` | Orchestre les sources et transforme leurs erreurs en résultats structurés. | `fetch_film` : combine la recherche film et ses sources ; `fetch_person` : charge personne, films et total ; `fetch_exploration` : récupère les voisins Wikidata d'un nœud. | `app.py`. | `tests/test_fetch.py`, `tests/test_exploration_fetch.py`, tests d'interface dans `tests/test_app.py`. |
| `src/cinegraph/models.py` | Définit les structures typées des résultats et des valeurs sourcées. | `FilmData` : porte les données brutes d'un film ; `PersonData` : porte une personne et ses films ; `SourcedValue` : associe une valeur à sa provenance ; `MergedFilm` : porte le film fusionné et ses voisins. | Tous les modules métier, surtout `fetch.py`, `merge.py` et les graphes. | Tests de fusion, graphes, récupération et interface. |
| `src/cinegraph/merge.py` | Fusionne Wikidata et DBpedia en conservant les identifiants et la provenance. | `merge_film` : fusionne sans rapprochement par nom ; `merge_film_data` : fusionne le résultat orchestré d'un film. | `app.py`. | `tests/test_merge.py`, `tests/test_app.py`. |
| `src/cinegraph/graph_model.py` | Convertit les résultats fusionnés en nœuds et arêtes indexés. | `build_film_graph` : construit les relations détaillées d'un film ; `build_person_graph` : construit le graphe personne léger ; `add_to_graph` : fusionne sans doublon sous plafond. | `app.py`, `exploration_logic.py`, `graph_view.py`. | `tests/test_graph_model.py`, `tests/test_exploration_logic.py`. |
| `src/cinegraph/graph_view.py` | Prépare les objets visuels et rend le graphe et ses détails. | `build_agraph_elements` : prépare nœuds et arêtes colorés ; `prepare_node_details` : prépare les détails sans Streamlit ; `render_graph` : rend le graphe cliquable. | `app.py`. | `tests/test_graph_view.py`, `tests/test_app.py`. |
| `src/cinegraph/app_logic.py` | Regroupe les décisions pures sur la sélection, la session et les messages. | `select_graph_node` : valide la sélection cliquée ; `reset_session_state` : réinitialise l'état applicatif ; `message_for_status` : prépare un message français de recherche. | `app.py`. | `tests/test_app_logic.py`, `tests/test_app.py`. |
| `src/cinegraph/exploration_logic.py` | Décide si un nœud peut être exploré et limite les voisins ajoutés. | `exploration_availability` : détermine disponibilité et motif ; `limit_exploration_batch` : priorise et plafonne les nouveaux nœuds. | `app.py`. | `tests/test_exploration_logic.py`, `tests/test_app.py`. |
| `src/cinegraph/queries/` | Contient les modèles SPARQL du code et deux modèles conservés mais inutilisés en production. | Aucun code Python ; `sparql_client.py` charge les fichiers `.rq`. | `wikidata.py`, `dbpedia.py` via `sparql_client.py`. | `tests/test_sparql_client.py`, `tests/test_person_queries.py`, `tests/test_dbpedia.py`, `tests/test_wikidata.py`. |
| `tests/` | Regroupe tests unitaires, tests Streamlit et tests d'intégration locale sur fixtures. | Les fonctions `test_*` vérifient les parsers, limites, états et interfaces sans endpoint réel. | Exécuté par `pytest`. | La suite complète : 206 tests au dernier contrôle de rangement. |
| `tests/fixtures/` | Archive des réponses réelles sélectionnées et de payloads synthétiques utilisés en test. | Aucune fonction ; `tests/fixture_utils.py` charge les fixtures JSON. | `tests/test_dbpedia.py`, `tests/test_wikidata.py`, `tests/test_fetch.py`, `tests/test_reelle_fixtures.py`, entre autres. | `tests/test_reelle_fixtures.py` et les tests consommateurs des fixtures. |
| `docs/` | Contient spécification, recette, décisions de fusion et archives documentaires. | Aucun traitement applicatif. | Lecteurs du projet ; les tests ne chargent pas ces documents comme code. | Aucune validation automatisée de documentation recensée. |

## Comment fonctionnent les modules importants

### Recherche et récupération

- **`app.py`** reçoit les saisies Streamlit, appelle la récupération, stocke les résultats et pilote les interactions. Par exemple, une recherche « Inception » envoie le titre à `fetch_film_cached`, puis construit et affiche son graphe. Un clic sur un nœud met à jour la sélection ; il n'appelle pas de source de données.
- **`wikidata.py`** obtient des candidats par `wbsearchentities`, puis valide les identifiants avec des requêtes SPARQL ciblées. Pour « Inception », la requête `film_candidats.rq` vérifie que les candidats sont des films ; les détails chargent séparément les rôles, la distribution, les genres, les pays et la date minimale.
- **`dbpedia.py`** part d'un QID et accepte une ressource seulement si le lien `owl:sameAs` est exact. Un sitelink Wikipédia anglais peut fournir une candidate, mais le lien est vérifié ; le repli de film n'est accepté que s'il ne retourne qu'une ressource. Les valeurs mal typées sont ignorées avec avertissement au lieu d'annuler les données Wikidata.
- **`fetch.py`** coordonne les résultats et les erreurs. Une erreur DBpedia donne un résultat partiel qui conserve les données Wikidata. La recherche d'une personne charge la liste plafonnée de films et un total borné, sans charger tous les détails des films.
- **`sparql_client.py`** charge les modèles `.rq`, valide la forme JSON/SPARQL, applique le timeout configuré de 30 secondes et un cache de réponses valides de 10 minutes. Dans un parcours compté, deux appels réels sont espacés d'au moins une seconde ; une erreur de connexion peut avoir une seule reprise, mais les erreurs HTTP et timeouts de lecture ne sont pas repris.

### Modèles, fusion et affichage

- **`models.py`** sépare les résultats de source, données fusionnées et détails sourcés. Une durée DBpedia peut ainsi garder son unité et une description conserver sa langue et sa source.
- **`merge.py`** identifie les films Wikidata par QID et ne fusionne une ressource DBpedia qu'avec un QID identique confirmé. Pour les personnes, Christopher Nolan reste le même nœud quand il est réalisateur et producteur ; ses deux rôles et les deux relations sont conservés. Une personne sans lien explicite reste distincte même si son nom ressemble.
- **`graph_model.py`** convertit les données réelles disponibles en graphe. Il n'ajoute pas d'année si elle manque ; une personne ayant plusieurs rôles reste un nœud avec plusieurs relations. Les identifiants stables servent à éviter les doublons lors des ajouts.
- **`graph_view.py`** transforme le graphe en objets `streamlit-agraph`, avec couleurs par type, provenance visible, zoom et déplacement. Les fonctions pures préparent aussi les détails avant leur rendu Streamlit. Pour un film dont le seul libellé est son QID, `display_node_label` affiche « Sans titre (QID) » sans modifier la donnée.
- **`app_logic.py`** conserve les décisions testables séparément de l'affichage : choix d'homonyme, sélection de nœud, réinitialisation et messages français. Ainsi, cliquer sur un nœud ne déclenche pas de récupération.
- **`exploration_logic.py`** décide quels nœuds peuvent être explorés et sélectionne au plus 20 nouveaux nœuds par clic. Le plafond total du graphe est 150. Lors d'une exploration de film, les types de voisins sont priorisés avant les acteurs.
- **`config.py`** donne les limites communes : recherches textuelles au plus 50 candidats, distribution affichée au plus 20 acteurs, liste de films d'une personne au plus 20, exploration au plus 20 nouveaux nœuds, graphe au plus 150 nœuds. Le total de films d'une personne s'arrête à 21 pour représenter « 20+ ».

## Les requêtes SPARQL

Les fichiers suivants sont présents dans `src/cinegraph/queries/`. Les modèles employés par le programme sont marqués « runtime ». `dbpedia_probe.rq` et `wikidata_personnes_metadonnees.rq` sont conservés mais ne sont pas appelés par le code de production.

| fichier `.rq` | ce qu'il demande | étape d'utilisation |
|---|---|---|
| `film_candidats.rq` | Valide des QID comme films et renvoie labels, dates minimales et réalisateurs. | Runtime — validation des résultats de recherche film. |
| `film_personnes.rq` | Renvoie réalisateurs et producteurs d'un film. | Runtime — détails Wikidata du film. |
| `film_distribution.rq` | Renvoie au plus 20 acteurs, leur ordre éventuel et leur total. | Runtime — détails Wikidata du film. |
| `film_genres.rq` | Renvoie les genres et leurs libellés. | Runtime — détails Wikidata du film. |
| `film_pays.rq` | Renvoie les pays d'origine et leurs libellés. | Runtime — détails Wikidata du film. |
| `film_date_sortie.rq` | Renvoie la date P577 minimale. | Runtime — détails Wikidata du film. |
| `wikidata_personnes_validation.rq` | Valide des personnes humaines ayant un film dans le rôle demandé. | Runtime — recherche acteur, réalisateur ou producteur. |
| `wikidata_personne_films.rq` | Sélectionne au plus 20 films légers d'une personne selon son rôle. | Runtime — recherche ou exploration de personne. |
| `wikidata_personne_films_total.rq` | Compte jusqu'à 21 films pour représenter un total exact ou « 20+ ». | Runtime — recherche de personne. |
| `wikidata_sitelinks_en.rq` | Lit les sitelinks anglais Wikipédia des QID fournis. | Runtime — découverte d'une ressource DBpedia candidate. |
| `dbpedia_sameas_exact.rq` | Vérifie le triplet exact ressource DBpedia–QID Wikidata. | Runtime — confirmation d'une ressource film candidate. |
| `dbpedia_sameas_film_fallback.rq` | Recherche les ressources `dbo:Film` liées explicitement au QID. | Runtime — repli de découverte film, accepté si unique. |
| `dbpedia_person_lookup.rq` | Cherche une ressource de personne par lien `owl:sameAs` exact. | Runtime — découverte DBpedia d'une personne. |
| `dbpedia_properties.rq` | Lit descriptions, durées et relations de personnes autorisées. | Runtime — propriétés d'un film DBpedia confirmé. |
| `dbpedia_person_sameas.rq` | Cherche les QID des personnes DBpedia liées au film. | Runtime — identifiants Wikidata des personnes liées au film. |
| `dbpedia_person_properties.rq` | Lit les descriptions française et anglaise d'une personne. | Runtime — détails DBpedia d'une personne confirmée. |
| `dbpedia_probe.rq` | Envoie une requête triviale de connectivité. | Non appelée par le code runtime ; modèle conservé. |
| `wikidata_personnes_metadonnees.rq` | Demande classe, profession et labels des personnes. | Non appelée par le code runtime ; son modèle est testé comme fichier. |

Les `.rq` de `docs/requetes-exploration/` sont des requêtes d'investigation archivées, pas des modèles appelés par l'application.

## Les décisions de conception et leurs raisons

- **Recherche textuelle par `wbsearchentities`** : le texte sert à obtenir une liste limitée de QID candidats via l'API Wikidata. SPARQL valide ensuite le type de film ou le rôle de personne. Le code évite donc de parcourir les labels de toute la base avec un filtre textuel.
- **Fusion uniquement par `owl:sameAs` confirmé** : les noms identiques ou proches ne prouvent pas l'identité. Le QID est utilisé comme identifiant stable lorsque le lien existe ; sinon la ressource DBpedia garde un identifiant `db:`.
- **DBpedia : compléter, pas comparer** : Wikidata reste la source principale. CineGraph ne présente pas de tableau de divergences ; les valeurs DBpedia restent identifiées par leur provenance et ne remplacent pas les champs principaux de Wikidata.
- **Libellés fr/en/mul** : le code privilégie le français, puis l'anglais, puis `mul` lorsque les résultats le fournissent. Pour les films recherchés, le libellé de la recherche peut servir de repli ; une entité sans label exploitable ne doit pas être maquillée en donnée de source.
- **Totaux bornés** : les listes d'acteurs et de films de personnes sont plafonnées à 20. Le compteur de films demande au plus 21 résultats afin de distinguer un nombre exact de « 20+ » sans compter une liste illimitée.
- **Explorer léger et plafonné** : l'exploration d'une personne ajoute ses films légers, non leurs détails complets. Un clic ajoute au plus 20 nouveaux nœuds ; le graphe entier est limité à 150 nœuds. Explorer ne sollicite pas DBpedia.
- **Cadence et cache** : le client limite les appels à un intervalle minimal d'une seconde, met en cache les réponses JSON valides pendant 10 minutes et met en cache la découverte DBpedia par QID pendant 24 heures. Les échecs ne deviennent pas des réponses cache valides.
- **Familles d'erreurs explicites** : les résultats distinguent connexion, timeout de lecture, HTTP, réponse invalide et absence de données. Le code conserve notamment un graphe Wikidata si DBpedia échoue ; une erreur HTTP n'est pas reprise automatiquement.
- **Tests sans réseau** : les tests simulent les réponses et utilisent des fixtures locales. Ils couvrent les conversions, parsers, plafonds, états Streamlit et cas d'erreur sans contacter les endpoints.

## Limites connues

- La recherche d'une personne montre un échantillon plafonné à 20 films ; la requête sélectionne d'abord cet échantillon, puis trie les résultats récupérés par date. Ce n'est pas un classement exhaustif de toute sa filmographie.
- Une distribution de film peut être ramenée à 20 acteurs ; le total est affiché séparément.
- Le type **Producteur** existe dans l'interface et les tests, mais n'a pas été observé directement dans la recette navigateur rapportée.
- Le plafond total de 150 n'a pas été observé directement dans le navigateur ; il est vérifié par des tests hors réseau.
- L'indisponibilité de DBpedia et de Wikidata est couverte par des tests simulés et des fixtures, pas par une garantie de disponibilité actuelle des services.
- La traduction automatique du navigateur a été observée comme cause probable de textes de page transformés ; elle doit être désactivée pour `localhost:8501`.
- Le mode hors ligne est abandonné. La recherche par genre et par pays / étape 11 est abandonnée : Genre, Pays et Année restent des nœuds visibles et cliquables, non explorables. Le plan B pyvis est abandonné ; l'application utilise `streamlit-agraph`.
- Le rapport décrit le code présent. Les documents de spécification plus anciens peuvent contenir des options abandonnées ou des descriptions historiques ; ils ne changent pas le comportement effectif de l'application.
