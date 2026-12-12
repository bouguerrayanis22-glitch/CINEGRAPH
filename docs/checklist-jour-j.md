# Checklist — jour de la soutenance

## Avant l'arrivée du jury

- [ ] Désactiver la traduction automatique du navigateur pour `localhost:8501`.
- [ ] Vérifier que l'environnement `.venv` est prêt et que ses dépendances sont disponibles.
- [ ] Lancer l'application avant le début de la présentation avec `.\.venv\Scripts\python.exe -m streamlit run app.py`.
- [ ] Ouvrir le navigateur en plein écran et ne garder qu'une seule fenêtre d'application.
- [ ] Ouvrir la vidéo de secours dans un autre onglet et vérifier qu'elle peut être lue.
- [ ] Garder les captures de secours accessibles ; leurs noms proposés figurent dans `docs/recette.md`.

## Dans les dix minutes avant la démonstration

- [ ] Sans arrêter ni relancer Streamlit, rechercher `Inception` et vérifier que le graphe s'affiche.
- [ ] Rechercher `Christopher Nolan` avec le type **Réalisateur** et vérifier la liste de films.
- [ ] Ces recherches réchauffent les réponses mises en cache pour dix minutes ; un redémarrage de Streamlit vide le cache du processus.
- [ ] Si le serveur doit être relancé, refaire les deux recherches d'échauffement dans les dix minutes précédant la démonstration.

## Pendant la démonstration

- [ ] Attendre au moins dix secondes entre deux recherches pour laisser les services répondre.
- [ ] Ne jamais cliquer deux fois rapidement sur **Rechercher** ou **Explorer ce nœud**.
- [ ] Lire le compteur d'appels et les messages avant de passer à l'étape suivante.
- [ ] En cas de HTTP 429, ne pas relancer : respecter le délai `Retry-After` affiché ; si aucun délai n'est indiqué, attendre une minute.
- [ ] En cas de HTTP 502, attendre et ne pas multiplier les tentatives ; le message conseille de réessayer plus tard.
- [ ] Si une étape reste en erreur, passer à la vidéo ou aux captures au lieu d'émettre d'autres requêtes.

## Vérification de sortie

- [ ] Fermer la démonstration proprement après la séance.
- [ ] Noter les problèmes et les observations directes pour compléter `docs/recette.md`.
