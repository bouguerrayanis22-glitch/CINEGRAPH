# Recette du jalon 1 — CineGraph

Première date d'observation consignée : 3 décembre 2026. Les compléments
ci-dessous sont rapportés par l'équipe ; leur date n'a pas été précisée.

## Méthode et limites

Les observations « direct » ci-dessous sont celles rapportées par l'équipe après
des essais dans le navigateur, lancé avec
`.\.venv\Scripts\python.exe -m streamlit run app.py`. Elles ne sont pas des
observations effectuées par l'agent. Les tests automatisés utilisent la couche
de récupération simulée et ne font aucun appel réseau. AppTest ne vérifie pas le
clic réel dans `streamlit-agraph` ; les clics décrits ici ont été observés par
l'équipe.

Aucun fichier n'est présent dans `docs/captures/` dans le dépôt au moment de la
vérification ; il n'y a **aucune capture** enregistrée. La colonne « Capture »
le signale sans inventer de fichiers.

L'utilisateur confirme avoir vu le spinner pendant la recherche (`spinner=vu`)
et la légende (`legend=vue`, `legend_contents=oui`). La légende présente la
couleur de fond par type de nœud — Film, Acteur, Réalisateur, Producteur, Genre,
Pays et Année de sortie — et la couleur de bordure par provenance — Wikidata,
DBpedia ou les deux — conformément à `graph_view.py::render_legend`.

## Cas d'acceptation

| Cas | Saisie / action | Résultat attendu | Résultat observé | Statut | Capture |
|---|---|---|---|---|---|
| A1 — Film connu | `Inception` ; recherche additionnelle `Interstellar` | Graphe du film, voisins réels et sources affichés. | **Direct :** les deux recherches ont été faites dans le navigateur. Les détails quantitatifs/source ne sont pas consignés ici ; construction et provenance couvertes par tests hors réseau. | Direct + simulé | À réaliser : `A1-inception-graphe-sources.png` |
| A2 — Titre français | `Le Fabuleux Destin d'Amélie Poulain` | Film trouvé avec un libellé français. | **Direct :** recherche effectuée ; réussite rapportée. | Direct | À réaliser : `A2-amelie-titre-francais.png` |
| A3 — Film peu documenté | Titre non communiqué | Graphe réduit et valide, sans données inventées. | **Direct :** cas essayé ; le titre et les détails du résultat ne sont pas consignés. Les tests hors réseau couvrent les données absentes. | Direct + simulé | Aucune capture proposée : le titre n'est pas connu. |
| A4 — Titre inexistant | `zzzxqqq` | Message d'absence de résultat. | **Direct :** recherche effectuée ; aucun résultat rapporté. | Direct | À réaliser : `A4-titre-inexistant.png` |
| A5 — Recherche vide | Champ vide, puis « Rechercher » | Avertissement ; aucune récupération réseau. | **Direct :** champ vide essayé. **Simulé :** AppTest vérifie l'absence d'appel à la récupération. Le texte exact observé n'est pas consigné. | Direct + simulé | À réaliser : `A5-recherche-vide.png` |
| A6 — Homonymes | `Dune`, puis choix d'un résultat | Liste de candidats et chargement du résultat choisi. | **Direct :** homonymes Dune et choix essayés. | Direct | À réaliser : `A6-dune-homonymes.png` |
| A7 — DBpedia indisponible | Erreur DBpedia simulée | Graphe Wikidata conservé avec avertissement. | **Simulé :** couvert par les tests avec réponse DBpedia simulée. **Non vérifié en direct :** l'équipe précise ne pas avoir observé ce cas dans le navigateur. | Simulé ; direct non vérifié | Aucune capture directe prévue. |
| A8 — Wikidata indisponible | Erreur Wikidata simulée | Message d'erreur clair, sans graphe de succès trompeur. | **Simulé :** couvert par AppTest. **Non vérifié en direct :** aucune indisponibilité durable n'a été observée. | Simulé ; direct non vérifié | Aucune capture directe prévue. |
| A9 — Clic sur un nœud | Sélectionner successivement deux nœuds | Le panneau suit la sélection sans nouvelle recherche. | **Direct :** clics et panneau de détails observés. Les défauts de texte (« titre répété », `wd :Q…`, identifiant périmé) et le cadre `NotFoundError removeChild` disparaissent lorsque la traduction automatique d'Edge est désactivée pour `localhost:8501` ; cause probable documentée ci-dessous. | Direct ; comportement sans réseau couvert par tests | À réaliser : `A9-premier-clic-details.png` et `A9-second-clic-details.png` |
| A10 — Explorer | Nolan, film léger Le Chevalier noir, acteur ; sélectionner Genre/Pays/Année ; film complet Inception | Ajout sans doublon, limite de 20, types non explorables sans bouton, détails complets non réexplorables. | **Direct :** Nolan exploré et second clic désactivé « déjà exploré » ; acteur exploré sans doublon ; film léger ajouté avec message de plafond de 20 ; Genre, Pays, Année sans bouton et mention non-explorable ; Inception complet désactivé « Détails déjà chargés ». Le premier essai sur Le Chevalier noir a reçu HTTP 502 après deux tentatives ; graphe conservé à 34 nœuds et message français, puis une tentative ultérieure a ajouté des nœuds. **Simulé / non vérifié direct :** rôle Producteur et plafond total de 150. | Direct + simulé ; Producteur et plafond total non vérifiés en direct | À réaliser : `A10-nolan-apres-exploration.png`, `A10-acteur-sans-doublon.png`, `A10-type-non-explorable.png`, `A10-film-details-deja-charges.png` |
| A11 — Recherche par personne | Christopher Nolan (Réalisateur), Leonardo DiCaprio (Acteur) | Personne validée, total/liste bornés, graphe et détails cohérents. | **Direct :** recherches et validations Nolan et DiCaprio observées ; les réponses réelles archivées et les tests hors réseau complètent la preuve des données. | Direct + simulé | Nolan est visible dans `A10-nolan-apres-exploration.png` ; aucune capture dédiée à DiCaprio dans la sélection de 12. |
| A12 — Mode hors ligne | Sans objet | Non applicable. | Mode hors ligne abandonné par décision de l'équipe ; la démonstration repose sur le cache de session. | Non applicable | Sans objet. |
| A13 — Tests sans endpoint réel | `.\.venv\Scripts\python.exe -m pytest -q` | Toute la suite passe sans appel réel. | Résultat complet consigné ci-dessous. | Simulé — suite locale | Sans objet. |

## Problèmes connus et à vérifier

- **Traduction automatique du navigateur (cause probable) :** observation
  directe de l'équipe dans Edge sur `localhost:8501` : désactiver la traduction
  automatique fait disparaître les défauts de texte (« The Dark Knight :
  Le Chevalier noir » rendu « Le Chevalier noir : Le Chevalier noir »,
  `wd :Q…`, identifiant périmé) ainsi que le cadre rouge
  `NotFoundError removeChild`. La traduction est une cause probable car elle
  modifie le texte et le DOM de la page ; ce n'est pas un défaut corrigé dans
  le code. Le README donne maintenant cette consigne. Si `removeChild` revient
  alors que la traduction est désactivée, le conserver comme incident distinct
  à investiguer.
- **Identifiant stable du composant graphe :** `render_graph_canvas` appelle
  `agraph(nodes, edges, make_graph_config())`. La signature locale de
  `streamlit-agraph` est `agraph(nodes, edges, config)` et ne reçoit pas de
  clé stable. La disparition de l'incident avec la traduction Edge désactivée
  est observée directement ; elle ne prouve pas qu'une clé stable serait
  inutile si l'erreur se reproduit dans ces conditions.
- **Explorer — conservation après succès Nolan :** l'équipe a observé l'ajout
  de films, mais n'a pas précisé si le graphe précédent était conservé ; ce
  point reste non vérifié en direct.
- **Explorer — plafond total de session :** l'avertissement quand les 150
  nœuds sont atteints n'a pas été vérifié en direct ; comportement couvert par
  tests hors réseau.
- **Explorer — type Producteur :** le bouton n'a pas été vérifié en direct
  pour un nœud Producteur ; comportement couvert par tests hors réseau.
- **Explorer — autres cas de fusion :** l'exploration de l'acteur testé n'a
  créé aucun film en double, mais les autres associations et fusions de sources
  ou de rôles ne sont pas exhaustivement vérifiées dans le navigateur.
- **Explorer — comportement multi-rôle de Nolan :** l'exploration a ajouté des
  films, mais l'équipe n'a pas vérifié spécifiquement que seul le rôle
  Réalisateur (P57) était utilisé.
- **Explorer — incident HTTP 502 :** la première exploration du film léger
  Le Chevalier noir a échoué après deux tentatives réseau ; le graphe est resté
  à 34 nœuds et un message en français a été affiché. La tentative suivante,
  après attente, a ajouté des nœuds. Le texte exact du message et le détail de
  la progression n'ont pas été consignés.
- **Panneau — titre répété :** le titre composé « The Dark Knight :
  Le Chevalier noir » était rendu « Le Chevalier noir : Le Chevalier noir »
  avec la traduction automatique d'Edge. L'équipe indique que le rendu redevient
  correct quand la traduction est désactivée ; aucun titre source n'est
  normalisé dans le code.
- **Identifiant incohérent dans le panneau de détails :** observation directe
  de l'équipe : le film de 2000 affiche `Identifiant : wd :Q166262` et
  `QID : Q190525`; Interstellar (2014) affiche le même `Identifiant :
  wd :Q166262` avec `QID : Q13417189`. La fixture
  `tests/fixtures/reelle_wikidata_films_christopher_nolan_20261204_190230.json`
  identifie `Q166262` comme **Batman Begins**, `Q190525` comme **Memento** et
  `Q13417189` comme **Interstellar**. En reconstruisant le graphe de Nolan
  depuis cette fixture, les nœuds sont indexés par leur propre identifiant :
  `wd:Q190525` / `Q190525` / sources `wikidata`, puis
  `wd:Q13417189` / `Q13417189` / sources `wikidata`. `prepare_node_details`
  et l'AppTest de sélection envoient également les chaînes exactes
  `Identifiant : wd:Q190525` et `Identifiant : wd:Q13417189`. Aucun découpage
  sur `:` ni construction qui réassocie ces identifiants n'a été trouvé dans
  le chemin de préparation/rendu ; `SELECTED_NODE_KEY` passe à chaque
  identifiant cliqué dans le test. L'équipe rapporte que l'écart disparaît avec
  la traduction Edge désactivée ; c'est la cause probable, pas une preuve d'un
  défaut d'association dans le modèle.
- **Film sans libellé exploitable :** `Q124758311` n'a aucun
  `filmLabelFr`, `filmLabelEn` ou `filmLabelMul` dans la fixture Nolan et le
  parseur conserve le QID comme libellé de donnée. La couche d'affichage
  présente désormais `Sans titre (Q124758311)` pour ce cas sans modifier
  `GraphNode.label`. Test hors réseau :
  `test_untitled_film_uses_a_presentation_label_without_changing_node_data`.
  Cette correction n'a pas encore été vérifiée directement dans le navigateur.
- **Liste de films d'une personne :** la liste est un échantillon de 20 films,
  sélectionné sans classement de pertinence Wikidata ; le total est borné et
  les personnes ayant au moins 21 films sont indiquées « 20+ ». L'ordre final
  d'affichage trie les dates disponibles, mais ne garantit pas les 20 films les
  plus récents.
- **Personne multi-rôles dans Explorer :** l'exploration suit uniquement le
  rôle du type de nœud sélectionné. Christopher Nolan reste un seul nœud avec
  ses rôles Réalisateur et Producteur ; si le nœud est de type Réalisateur,
  Explorer utilise P57 et relie les films par « réalisé par », sans charger ses
  crédits Producteur P162 dans le même clic. Comportement couvert par tests
  hors réseau ; vérification navigateur à faire au bloc D.
- **Interstellar / DBpedia :** une réponse brute archivée contient des valeurs
  littérales mal typées pour les propriétés de personnes et une durée non
  numérique. Le parseur les ignore champ par champ et conserve l'avertissement ;
  les tests utilisent les réponses archivées. Le cas d'indisponibilité/erreur
  DBpedia dans l'interface reste simulé, non vérifié directement en navigateur.
- **Erreur HTTP Wikidata :** l'incident transitoire a été observé en direct et
  une nouvelle tentative a réussi. Le message affiche maintenant le code et un
  conseil adapté pour HTTP 400, 429 et 5xx ; vérifié hors réseau par les tests du
  bloc A, sans nouvel appel réel.
- **Petite fenêtre :** l'équipe rapporte avoir testé l'interface dans une petite
  fenêtre. Aucune dimension de fenêtre ni capture n'a été fournie ; le résultat
  visuel détaillé reste donc non mesuré.

## Captures à réaliser pour la livraison

Aucune capture n'est actuellement enregistrée dans `docs/captures/`. Liste
proposée (12 fichiers au maximum) ; les noms sont des cibles, aucun fichier
image n'a été créé :

| Fichier à enregistrer | Contenu à cadrer | Cas |
|---|---|---|
| `A1-inception-graphe-sources.png` | Graphe obtenu après la recherche Inception, avec légende et panneau visibles. | A1 |
| `A2-amelie-titre-francais.png` | Recherche du titre français et résultat affiché. | A2 |
| `A4-titre-inexistant.png` | Résultat et message après `zzzxqqq`. | A4 |
| `A5-recherche-vide.png` | Champ vide et avertissement affiché. | A5 |
| `A6-dune-homonymes.png` | Liste des homonymes Dune avant le choix. | A6 |
| `A9-premier-clic-details.png` | Premier nœud sélectionné et ses détails. | A9 |
| `A9-second-clic-details.png` | Autre nœud sélectionné et panneau mis à jour. | A9 |
| `A10-nolan-apres-exploration.png` | Graphe après exploration de Nolan, avec les films ajoutés. | A10, A11 |
| `A10-acteur-sans-doublon.png` | Résultat après exploration d'un acteur, sans film en double. | A10 |
| `A10-type-non-explorable.png` | Nœud Genre/Pays/Année sélectionné, sans bouton Explorer et avec le message. | A10 |
| `A10-film-details-deja-charges.png` | Film complet sélectionné, bouton désactivé et message associé. | A10 |
| `petite-fenetre.png` | Application dans la petite fenêtre testée, graphe et détails lisibles. | Recette responsive |

## Résultat de la suite automatisée

Commande : `.\.venv\Scripts\python.exe -m pytest -q`

```text
........................................................................ [ 34%]
........................................................................ [ 69%]
..............................................................           [100%]
206 passed in 7.83s
```
