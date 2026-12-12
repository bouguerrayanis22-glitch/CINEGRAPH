# CineGraph

CineGraph est une application web Python qui explore les liens entre les films et les personnes du cinéma.
Elle recherche des films ou des personnes dans Wikidata et vérifie les candidats avec des requêtes ciblées.
DBpedia complète certaines informations seulement lorsqu'un lien explicite avec Wikidata est confirmé.
Les résultats sont fusionnés sans rapprochement hasardeux par nom, puis affichés comme un graphe cliquable.
Un clic montre les détails ; Explorer ajoute des voisins en respectant les limites du graphe.

Projet de M1 IA — module Représentation des connaissances.

## Lancement sous Windows PowerShell

Prérequis : Python 3.11+ installé sur l'ordinateur. Lors de la première
installation, ouvrir PowerShell dans le dossier du projet et exécuter :

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Le téléchargement des dépendances nécessite une connexion Internet. Pour les
lancements suivants, exécuter :

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Désactiver la traduction automatique du navigateur pour `localhost:8501` : elle modifie les textes de la page.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Les tests utilisent des réponses simulées et des fixtures locales ; ils n'appellent pas les endpoints réels.

## Exemples de recherche

- **Film** : `Inception`, `Interstellar` ou `Dune`.
- **Réalisateur** : `Christopher Nolan`.
- **Acteur** : `Leonardo DiCaprio`.

Le sélecteur propose Film, Acteur, Réalisateur et Producteur. La recherche par genre et par pays (étape 11) est abandonnée ; ces éléments restent des nœuds du graphe, visibles et cliquables, mais non explorables.

## Décisions de l'équipe

- Wikidata est la source principale ; DBpedia est une source complémentaire, liée uniquement par `owl:sameAs` confirmé.
- Le mode hors ligne et le plan B pyvis sont abandonnés.
- Les données gardent leur provenance et les entités ne sont pas fusionnées sur la seule ressemblance de nom.

## Limites

- La recherche d'une personne affiche au plus 20 films ; « 20+ » signifie que le total est au moins 21.
- Explorer ajoute au plus 20 nouveaux nœuds par clic et le graphe est plafonné à 150 nœuds.
- Les résultats et la disponibilité dépendent des données et des endpoints publics ; le type Producteur et le plafond total n'ont pas été observés directement pendant la recette.

## Documents

- [Cahier des charges](docs/cahier-des-charges.md)
- [Architecture](docs/architecture.md)
- [Rapport des fichiers](docs/rapport-fichiers.md)
- [Notes de fusion](docs/notes-fusion.md)
- [Recette](docs/recette.md)
- [Soutenance](docs/soutenance.md)
- [Guide de lecture du code](docs/guide-de-lecture.md)
- [Checklist du jour de la soutenance](docs/checklist-jour-j.md)

## Déclaration

[À COMPLÉTER PAR L'ÉQUIPE : mention éventuelle de l'usage d'outils d'assistance selon les règles du module]
