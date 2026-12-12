# Cahier des charges — CineGraph

> Projet de M1 IA, module **Représentation des connaissances**. Équipe de 4 étudiants, 3 à 4 semaines.
> Ce document dit **quoi** construire. Le fichier `PLAN.md` dit **comment** et **dans quel ordre**.

## 1. Contexte et objectif

Les bases de connaissances ouvertes (Wikidata, DBpedia) décrivent les films, les personnes et leurs liens sous forme de **graphes de connaissances** interrogeables en **SPARQL**. Chaque source a ses propres propriétés, sa couverture et ses lacunes.

**CineGraph** est une application web en Python qui :

1. permet de rechercher un film, une personne (acteur, réalisateur, producteur), un genre ou un pays ;
2. interroge **Wikidata** (source principale) puis **DBpedia** (source complémentaire) en SPARQL ;
3. relie les deux sources par des **liens explicites** (`owl:sameAs`) ;
4. affiche le résultat sous forme de **graphe interactif et cliquable**, en indiquant la **source** de chaque information ;
5. permet d'**explorer** le graphe : un clic sur un nœud affiche ses détails, et un bouton « Explorer » charge ses voisins et les ajoute au graphe.

**Phrase pour la soutenance :**
> CineGraph interroge deux bases de connaissances ouvertes, les relie par des liens explicites, et montre le résultat sous forme d'un graphe que l'on peut explorer, en gardant la source de chaque information.

## 2. Périmètre

### Inclus

- Recherche avec un **sélecteur de type** : Film, Acteur, Réalisateur et Producteur.
- Libellés en **français et en anglais** (français d'abord, repli sur l'anglais).
- Gestion des homonymes (plusieurs résultats : l'utilisateur choisit).
- Fusion simple et prudente des deux sources.
- Graphe interactif : zoom, déplacement, clic sur un nœud, panneau de détails, bouton « Explorer ».
- Messages clairs : recherche vide, aucun résultat, erreur réseau, source indisponible.

### Exclus (décisions fermes)

- Mode hors ligne : abandonné par décision de l'équipe ; la démonstration repose sur le cache de session.
- La recherche par genre et par pays (étape 11) est abandonnée par décision de l'équipe. Genre, Pays et Année restent des nœuds du graphe, visibles et cliquables, mais non explorables.
- Pas d'assistant IA ni de modèle de langage dans l'application.
- Pas de comparaison entre sources (pas de tableau de différences, pas de détection de conflits).
- Pas de normalisation avancée (seulement un nettoyage simple).
- Pas de base de données locale, pas de compte utilisateur.
- Pas de React ni de code HTML/JavaScript écrit à la main.

## 3. Choix techniques

| Élément | Choix | Raison |
|---|---|---|
| Langage | **Python 3.11+** | Un seul langage, courant en IA, facile à expliquer |
| Interface | **Streamlit** | Application web sans écrire de HTML/JS |
| Graphe cliquable | **streamlit-agraph** (renvoie à Python l'identifiant du nœud cliqué) | Permet le clic et l'exploration |
| Plan B du graphe | `st.selectbox` listant les nœuds + graphe `pyvis` | Si `streamlit-agraph` est incompatible avec la version de Streamlit installée |
| Requêtes | `requests` + SPARQL `SELECT`, format `application/sparql-results+json` | Simple et standard |
| Tests | `pytest`, **sans jamais appeler les vrais endpoints** | Tests rapides et reproductibles |

L'agent doit **tester `streamlit-agraph` dès le début** (étape 7.1) pour confirmer qu'il fonctionne avec la version de Streamlit installée, et figer les versions dans `requirements.txt`.

## 4. Sources de données

| Source | Endpoint | Rôle |
|---|---|---|
| Wikidata | `https://query.wikidata.org/sparql` | Source principale : identification de l'entité, relations, libellés fr/en |
| DBpedia | `https://dbpedia.org/sparql` | Source complémentaire : résumé, informations additionnelles |

Lien entre les deux : une ressource DBpedia est reliée à l'entité Wikidata par `owl:sameAs`. Les propriétés exactes (ex. réalisateur, acteurs, producteur, genre, pays, date) **ne sont jamais supposées** : elles sont vérifiées sur les vrais endpoints, source par source.

## 5. Données du graphe

**Types de nœuds :** Film, Acteur, Réalisateur, Producteur, Genre, Pays, Année de sortie.

**Relations :** réalisé par · avec (acteur) · produit par · genre · produit dans (pays) · sorti en.

**Un nœud contient :** `id`, `label` (fr, sinon en), `type`, `sources` (`wikidata`, `dbpedia`, ou les deux), `details`, identifiants d'origine.

**Une relation contient :** `source`, `target`, `label`, `sources`.

> Aucune relation et aucune donnée ne sont inventées : tout provient des réponses réelles des sources.

## 6. Fonctionnalités

Priorité : **M** = obligatoire, **S** = souhaitée (si le temps le permet).

| ID | Fonctionnalité | Priorité |
|---|---|---|
| F1 | Page d'accueil présentant CineGraph | M |
| F2 | Recherche d'un **film** par titre (fr/en), choix en cas d'homonymes | M |
| F3 | Requête SPARQL Wikidata (infos du film) | M |
| F4 | Requête SPARQL DBpedia (infos complémentaires, via `owl:sameAs`) | M |
| F5 | Fusion simple des deux sources, avec provenance | M |
| F6 | Conversion en nœuds et relations | M |
| F7 | Graphe interactif : zoom, déplacement, **clic sur un nœud** | M |
| F8 | Panneau de détails du nœud sélectionné (infos + sources) | M |
| F9 | Messages clairs (vide, aucun résultat, réseau, source indisponible) | M |
| F10 | Source indiquée partout : couleur, légende, panneau | M |
| F11 | Recherche par **personne** (acteur, réalisateur, producteur) | M |
| F12 | **Bouton « Explorer »** : charge les voisins d'un nœud et les ajoute au graphe | M |
| F15 | Bouton « Réinitialiser le graphe » | M |

### Détail de F11 et F12

- **Personne :** le graphe montre la personne et ses films (**plafond : 20 films**, avec avertissement si plus), puis le réalisateur, le genre et l'année de ces films seulement si le plafond total de nœuds le permet.
- **Explorer (F12) :** sur un nœud sélectionné, le bouton « Explorer » interroge les sources pour ses voisins (ex. pour un acteur : ses autres films ; pour un film : ses acteurs). Les nouveaux nœuds s'**ajoutent** au graphe existant, sans doublons (même identifiant = même nœud). Plafond par exploration : 20 nœuds. Plafond total du graphe : 150 nœuds, avec avertissement.

## 7. Règles de fusion (simples et prudentes)

1. Un film Wikidata et une ressource DBpedia sont **la même entité** uniquement s'il existe un lien `owl:sameAs` explicite.
2. Même règle pour les personnes. **Sans lien explicite, on garde deux nœuds distincts**, même si les noms sont identiques.
3. Un nœud fusionné garde la liste de ses sources et ses identifiants d'origine.
4. Nettoyage minimal : suppression des doublons confirmés (même identifiant) et des valeurs vides.
5. Les cas incertains sont consignés dans `docs/notes-fusion.md`.

Ce choix (prudence plutôt que fusion hasardeuse) est **assumé** et expliqué dans le rapport.

## 8. Exigences non fonctionnelles

- **Respect des endpoints publics :** `LIMIT` obligatoire sur toutes les requêtes, `User-Agent` explicite (nom du projet + contact), timeout de 30 s, pas de requêtes en rafale, cache (`st.cache_data` avec durée de vie).
- **Sécurité :** la saisie de l'utilisateur est échappée (guillemets, antislash) avant d'entrer dans une requête SPARQL ; aucune clé secrète dans le code.
- **Robustesse :** une source indisponible n'empêche pas d'afficher l'autre (avec avertissement) ; propriétés absentes gérées par `OPTIONAL`.
- **Qualité du code :** annotations de types, fonctions courtes, commentaires en français, tests `pytest` avec réponses simulées.
- **Lisibilité :** utilisable sur une petite fenêtre ; textes de l'interface en français.

## 9. Critères d'acceptation

| # | Cas | Résultat attendu |
|---|---|---|
| A1 | Recherche du film « Inception » | Un graphe avec le film, au moins un réalisateur, plusieurs acteurs et au moins un genre ; la source de chaque nœud est indiquée |
| A2 | Recherche d'un film connu en français (ex. « Le Fabuleux Destin d'Amélie Poulain ») | Le film est trouvé, libellés en français |
| A3 | Film peu documenté | Graphe réduit mais valide, aucune donnée inventée |
| A4 | Titre inexistant (ex. « zzzxqqq ») | Message « aucun résultat » |
| A5 | Recherche vide | Message demandant de saisir un terme |
| A6 | Titre ambigu (plusieurs films) | Liste de choix proposée |
| A7 | DBpedia indisponible (simulé) | Graphe Wikidata affiché + avertissement |
| A8 | Wikidata indisponible (simulé) | Message d'erreur clair |
| A9 | Clic sur un nœud | Détails affichés dans le panneau |
| A10 | Clic sur un acteur puis « Explorer » | Ses films s'ajoutent au graphe, sans doublon |
| A11 | Recherche d'un réalisateur (ex. « Christopher Nolan ») | La personne et ses films, plafonnés, avec avertissement si dépassement |
| A13 | `pytest` | Tous les tests passent, sans appel réseau réel |

**Films et personnes de démonstration :** « Inception », « Le Parrain / The Godfather », « Le Fabuleux Destin d'Amélie Poulain » ; « Christopher Nolan », « Leonardo DiCaprio ». L'agent vérifie leur présence réelle dans les sources.

## 10. Risques et solutions

| Risque | Solution |
|---|---|
| Requête de recherche par titre trop lente sur Wikidata (balayage de toutes les étiquettes) | Utiliser le service de recherche de Wikidata dans SPARQL (`SERVICE wikibase:mwapi`, recherche d'entités), jamais un `FILTER` sur toutes les étiquettes |
| Endpoint lent, en panne ou limité | Timeout, cache et mode dégradé avec l'autre source |
| `streamlit-agraph` incompatible ou peu maintenu | Test dès l'étape 7.1 ; plan B `selectbox` + `pyvis` |
| Trop de nœuds (acteur très prolifique) | Plafonds par recherche, par exploration et total |
| DBpedia a moins de données ou des libellés surtout anglais | Assumé et documenté ; affichage de ce qui existe |
| Périmètre trop grand | Jalons : l'étape « genre / pays » est la première à sauter si le temps manque |

## 11. Livrables

- Code source dans `src/cinegraph/` et `app.py`, tests dans `tests/`.
- `README.md` (installation, lancement, requêtes SPARQL utilisées).
- `docs/architecture.md`, `docs/notes-fusion.md`, `docs/recette.md`, `docs/soutenance.md`.
- Captures d'écran et démonstration.

## 12. Glossaire (pour la soutenance)

- **Graphe de connaissances :** des entités (nœuds) reliées par des relations typées.
- **SPARQL :** langage d'interrogation des graphes de connaissances (comme SQL pour les bases relationnelles).
- **Endpoint :** adresse web qui accepte les requêtes SPARQL.
- **QID :** identifiant d'une entité Wikidata (la lettre `Q` suivie d'un nombre).
- **`owl:sameAs` :** déclaration « ces deux ressources désignent la même chose ».
- **Provenance :** l'origine de chaque information (ici Wikidata, DBpedia ou les deux).
