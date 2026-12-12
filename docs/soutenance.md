# Soutenance — CineGraph

## Message en une phrase

CineGraph recherche des films et des personnes dans Wikidata, complète certaines informations avec DBpedia quand un lien explicite le confirme, puis montre les résultats dans un graphe cliquable.

## Plan de présentation — 10 minutes

| Durée | Partie | À présenter |
|---|---|---|
| 0:30 | Introduction | Le besoin : voir les liens entre films et personnes, pas seulement lire une liste. |
| 1:30 | SPARQL et graphes de connaissances | Expliquer simplement une question envoyée à une base de faits, puis les nœuds et leurs relations. |
| 1:30 | Architecture | Recherche de candidats, validation Wikidata, complément DBpedia, fusion prudente, puis graphe. |
| 5:00 | Démonstration | Suivre les étapes ci-dessous ; montrer un clic et deux explorations. |
| 1:00 | Décisions et limites | Identité confirmée par `owl:sameAs`, plafonds, réseau, fonctions abandonnées et données manquantes. |
| 0:30 | Conclusion | Résumer ce que le graphe rend visible et les limites à garder en tête. |

## Parcours de démonstration — 5 minutes

Les comptes ci-dessous sont les appels réseau attendus sur cache froid, sans erreur ni reprise. Un appel de connexion repris compte comme une tentative supplémentaire ; un cache hit peut réduire le nombre réel. L'interface affiche les appels réellement effectués.

| Étape | Geste | Appels attendus |
|---|---|---:|
| 1 | Choisir **Film**, rechercher `Inception`, attendre l'affichage du graphe et ouvrir la légende. | 11 sur le chemin habituel réussi : recherche API (1), validation SPARQL (1), détails Wikidata (5), découverte et confirmation DBpedia (2), propriétés DBpedia (1), liens des personnes (1). Selon le résultat DBpedia, le total peut varier de 9 à 12. |
| 2 | Cliquer sur un nœud Film, puis sur un nœud Acteur ; lire le panneau de détails. | 0 pour chaque clic. |
| 3 | Choisir **Réalisateur**, rechercher `Christopher Nolan`, puis lire le graphe de films légers. | 6 si la personne est trouvée dans DBpedia et ses détails sont chargés ; 5 si aucune ressource DBpedia liée n'est trouvée. |
| 4 | Dans le graphe de Nolan, choisir un film léger et cliquer **Explorer ce nœud**. | 5 requêtes Wikidata pour les détails du film ; au plus 6 tentatives réseau selon le budget d'exploration. |
| 5 | Cliquer sur un Acteur du graphe, puis **Explorer ce nœud**. | 1 requête Wikidata pour la liste de ses films. |
| 6 | Choisir **Film**, rechercher `zzzxqqq` et lire le message d'absence de résultat. | 1 appel à l'API de recherche si le cache est froid ; aucun appel SPARQL si aucun candidat n'est renvoyé. |

Si une étape est ralentie ou échoue, ne pas multiplier les clics : lire le message et passer au plan de secours si nécessaire. Pour un `429`, respecter le délai affiché ; pour un `502`, attendre et ne pas relancer immédiatement.

## Questions probables du jury

1. **Qu'est-ce qu'un graphe de connaissances ?**  
   Des éléments, comme un film et un réalisateur, reliés par des relations nommées.
2. **À quoi sert SPARQL ?**  
   À demander des informations à une base organisée en graphe.
3. **Pourquoi utiliser Wikidata et DBpedia ?**  
   Wikidata fournit les données principales ; DBpedia apporte quelques informations complémentaires.
4. **Comment savez-vous que deux ressources désignent la même personne ou le même film ?**  
   Le code exige un lien `owl:sameAs` exact vers le même QID ; il ne fusionne pas sur le nom seul.
5. **Que se passe-t-il sans lien entre les bases ?**  
   Les ressources restent séparées et les données Wikidata sont conservées.
6. **Pourquoi la source de chaque détail est-elle importante ?**  
   Elle permet de savoir d'où vient l'information affichée.
7. **Pourquoi la recherche passe-t-elle par `wbsearchentities` ?**  
   L'API fournit une liste limitée de candidats ; SPARQL vérifie ensuite leur type ou leur rôle.
8. **Que signifie « 20+ » ?**  
   Le programme compte au plus 21 films ; 21 signifie qu'il y en a au moins 21.
9. **Pourquoi Explorer est-il limité ?**  
   Pour éviter des réponses trop lourdes et garder le graphe lisible : 20 nouveaux nœuds par clic et 150 au total.
10. **Que fait Explorer sur une personne ?**  
    Il charge les films du rôle sélectionné, sans charger tous leurs détails ni appeler DBpedia.
11. **Que se passe-t-il si une source ne répond pas ?**  
    Une erreur Wikidata arrête la recherche ; une erreur DBpedia conserve les données Wikidata avec un avertissement.
12. **Comment les résultats sont-ils testés ?**  
    Les tests utilisent des réponses simulées et des fixtures locales, sans appeler les endpoints réels.

## Plan de secours

- Garder une vidéo de démonstration prête dans un autre onglet et préparer des captures d'écran dans `docs/captures/`.
- Au moment de la rédaction, aucune vidéo de secours n'est enregistrée dans le dépôt ; l'équipe doit la créer et la vérifier avant la soutenance.
- Les noms de captures proposés sont listés dans `docs/recette.md`.
- Si le réseau est lent ou limité, ne pas enchaîner les requêtes : expliquer les étapes avec la vidéo ou les captures.
- Si la vidéo et les captures ne sont pas prêtes, présenter le graphe déjà chargé seulement si l'application est encore ouverte ; ne pas prétendre qu'un cas non montré a été vérifié en direct.
