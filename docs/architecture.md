# Architecture de CineGraph

## Cheminement des données

```mermaid
flowchart LR
    U[Utilisateur] --> A[app.py<br/>interface et état de session]
    A --> F[fetch.py<br/>orchestration]
    F --> W[wikidata.py]
    F --> D[dbpedia.py]
    W --> C[sparql_client.py]
    D --> C
    Q[Modèles .rq] --> C
    C --> WE[API et endpoint SPARQL Wikidata]
    C --> DE[Endpoint SPARQL DBpedia]
    F --> M[models.py<br/>résultats typés]
    A --> MF[merge.py]
    MF --> GM[graph_model.py]
    GM --> GV[graph_view.py]
    GV --> A
    A --> AL[app_logic.py<br/>sélection et messages]
    A --> EL[exploration_logic.py<br/>disponibilité et plafonds]
    EL --> F
```

Le parcours d'une recherche de film est le suivant :

1. `app.py` lit le titre et appelle `fetch.py`.
2. `wikidata.py` utilise `wbsearchentities` pour obtenir une liste limitée de QID, puis une requête SPARQL vérifie lesquels sont des films.
3. Wikidata fournit les détails du film par des requêtes ciblées.
4. `dbpedia.py` cherche une ressource complémentaire et vérifie son lien explicite avec le même QID.
5. `fetch.py` renvoie un résultat structuré ; `merge.py` et `graph_model.py` le transforment en graphe.
6. `graph_view.py` affiche les nœuds, les relations, la provenance et le panneau de détails.

Lors d'un clic, le composant renvoie un identifiant à l'application. La sélection et l'affichage du panneau ne récupèrent pas de données. Le bouton **Explorer** suit un autre chemin : `exploration_logic.py` vérifie le type et les limites, `fetch.py` interroge Wikidata, puis le nouveau lot est ajouté au graphe existant.

## Rôle des modules

| Module | Responsabilité |
|---|---|
| `app.py` | Interface Streamlit, états de session, recherche, sélection, exploration et reset. |
| `config.py` | Endpoints, User-Agent, timeout, cadence, langues, cache et plafonds. |
| `sparql_client.py` | Chargement des fichiers `.rq`, HTTP JSON, cache, tempo, validation et erreurs. |
| `wikidata.py` | Recherche et validation de films/personnes, parsing des réponses et détails Wikidata. |
| `dbpedia.py` | Découverte de ressources DBpedia confirmées, parsing des détails et avertissements. |
| `fetch.py` | Orchestration des appels et construction des résultats partiels ou en erreur. |
| `models.py` | Structures de données typées et détails munis de leur provenance. |
| `merge.py` | Fusion prudente des données et déduplication par identifiant stable. |
| `graph_model.py` | Construction des nœuds et arêtes, ajout sans doublon et limite totale. |
| `graph_view.py` | Préparation des éléments `streamlit-agraph`, légende, détails et compteur. |
| `app_logic.py` | Règles pures de sélection, de réinitialisation et de messages français. |
| `exploration_logic.py` | Disponibilité du bouton Explorer, priorité et plafond par lot. |
| `queries/` | Modèles SPARQL paramétrés par des marqueurs validés. |

## Identité et fusion

- Un élément Wikidata garde un identifiant `wd:<QID>` ; une ressource DBpedia sans QID correspondant garde `db:<nom de ressource>` ; une année utilise `year:<année>`.
- Une ressource DBpedia n'est rattachée à un film Wikidata qu'après vérification d'un `owl:sameAs` exact vers le même QID. Le sitelink Wikipédia anglais ne sert que de candidate ; le repli `dbo:Film` est accepté uniquement s'il est non ambigu.
- Les personnes ne sont rapprochées que si leur QID est identique. Un nom identique ou ressemblant n'est pas une preuve.
- Une personne multi-rôle reste un nœud et garde ses rôles. Chaque rôle produit sa relation propre, par exemple « réalisé par » et « produit par ».
- Wikidata reste la source principale. Les informations DBpedia gardent leur provenance et ne remplacent pas les champs principaux de Wikidata. Il n'y a pas de tableau de comparaison des sources.
- Les champs absents ne sont pas inventés. Une année absente ne crée pas de nœud année.

## Plafonds, cadence et appels réseau

Les nombres ci-dessous proviennent des constantes et chemins d'appel du code. Les comptes sont des tentatives réelles sur cache froid, sans erreur, sauf quand un budget maximal est précisé.

| Action ou limite | Valeur dans le code |
|---|---|
| Candidats retournés par `wbsearchentities` | Au plus 50. |
| Acteurs d'un film affichés | Au plus 20 ; le total est renvoyé séparément. |
| Films chargés pour une personne | Au plus 20 ; un total de 21 signifie « 20+ ». |
| Nouveaux nœuds acceptés par clic Explorer | Au plus 20. |
| Nœuds dans le graphe complet | Au plus 150. |
| Tentatives réseau pour un clic Explorer | Au plus 6, reprises de connexion comprises. |
| Timeout HTTP | 30 secondes. |
| Intervalle minimal entre les appels d'un parcours | 1 seconde. |
| Cache des réponses JSON valides | 10 minutes. |
| Cache de la découverte DBpedia par QID | 24 heures. |

Sur le chemin réussi habituel, une recherche Inception froide compte 11 appels : 1 recherche API, 1 validation SPARQL, 5 requêtes de détails Wikidata et 4 appels dans le parcours de découverte/propriétés DBpedia (dont 1 requête Wikidata pour le sitelink anglais). Selon la découverte DBpedia, le total peut aller de 9 à 12 ; le cache peut le réduire et une reprise de connexion peut l'augmenter.

Une recherche de personne utilise 4 appels de base (recherche API, validation, liste de films, total) et jusqu'à 2 appels DBpedia si une ressource liée et ses détails sont trouvés. Une exploration de film léger utilise 5 requêtes Wikidata pour ses détails, avec un budget de 6 tentatives ; une exploration de personne utilise une requête de liste de films. Un clic qui sélectionne seulement un nœud ne fait aucun appel réseau.

Les erreurs HTTP ne sont pas reprises automatiquement. Une erreur de connexion peut être reprise une seule fois ; un timeout de lecture n'est pas repris. Les erreurs sont présentées avec leur source et, si disponibles, leur code HTTP et leur indication `Retry-After`.

## Limites et décisions

- La recherche de personne renvoie un échantillon de 20 films et un total borné ; cet échantillon n'est pas une filmographie exhaustive.
- Certains détails dépendent de la présence et de la qualité des données sur les endpoints publics.
- Les tests utilisent des réponses simulées et des fixtures locales ; ils vérifient le comportement sans garantir la disponibilité actuelle des services.
- La recherche par genre et par pays (étape 11) est abandonnée ; ces types restent des nœuds visibles et cliquables, non explorables.
- Le mode hors ligne est abandonné. Le plan B pyvis est abandonné ; l'interface utilise `streamlit-agraph`.
