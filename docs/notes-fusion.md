# Notes de fusion et périmètre

## Périmètre Wikidata : films uniquement

Le graphe du jalon 1 porte sur les films, pas sur les séries ni les mini-séries. Les résultats d'une recherche textuelle doivent donc être validés comme films avant d'être proposés.

Exemple : Q987305 porte le titre « Dune », mais sa classe P31 est Q1259759 (« mini-série »). Il est exclu des résultats de films, même si la recherche API le décrit comme un film de 2000 réalisé par John Harrison. Cette règle évite de confondre une mini-série avec un film dans le graphe.

## Libellés Wikidata multilingues

Le défaut observé venait du fait que les requêtes ne demandaient que les libellés `fr` et `en`. La vérification `wbgetentities` sans filtre de langue a montré que Q25191 n'a ni libellé `fr` ni `en`, mais porte le libellé `mul` « Christopher Nolan ». Q60834962 n'a pas de libellé `fr` ni `en`, mais porte `mul` « Dune ». Q242951 possède « Emma Thomas » en `fr`, `en` et `mul`.

La chaîne de libellés retenue pour l'étape Wikidata est : Wikidata `fr`, `en`, `mul`, puis le libellé connu de `wbsearchentities` pour un film, et enfin le QID. Aucune recherche dans « toute autre langue » n'est faite en SPARQL : elle a expiré et ne fait pas partie de la liste de langues autorisée. DBpedia reste une source complémentaire à l'étape 3 pour les champs vides, pas une recherche de libellé générique. Aucun QID brut ne doit être affiché si une valeur de repli lisible existe.

Une requête SPARQL qui cherchait aussi un libellé dans toute autre langue via un agrégat `MIN` a expiré en lecture après 30,326 s. Elle n'a pas été relancée. Le libellé `mul` de Q25191 reste confirmé par `wbgetentities`; l'implémentation devra éviter un parcours coûteux des libellés de toutes langues.

## Performance des requêtes de détails

La requête combinée expirait ; les requêtes séparées répondent en environ 1 s ; la cause probable est le couplage de variables non liées entre branches, non prouvée.

## Observation DBpedia (étape 3 en cours)

La requête de découverte `owl:sameAs` vers `https://dbpedia.org/sparql` a expiré en lecture après le timeout configuré de 30 s. Elle dépasse le seuil de 10 s à signaler pour le mode dégradé de l'étape 4; aucune reprise n'a été tentée pour cet appel.

Le probe trivial `SELECT ?s WHERE { ?s ?p ?o } LIMIT 1` a d'abord subi un `ConnectTimeout` (42,095 s observées, sans réponse HTTP). La reprise autorisée, espacée de 2 s, a répondu HTTP 200 en 0,794 s avec un résultat. Le endpoint a donc répondu à la requête triviale, mais cela ne permet pas de conclure si la requête `owl:sameAs` est trop coûteuse ou si la disponibilité du endpoint est intermittente.

Lors d'un essai à un QID avec la requête simple `?resource owl:sameAs <http://www.wikidata.org/entity/Q25188>`, l'endpoint a répondu HTTP 200 en 7,956 s. La réponse contenait 30 ressources DBpedia associées à ce même QID, dont `http://dbpedia.org/resource/Inception` et plusieurs URI de titres sans rapport apparent. Une requête directe sur le triplet Inception → Q25188 a confirmé ce lien (HTTP 200, 2,428 s). Le lien explicite est donc confirmé pour cette URI, mais la cardinalité inattendue interdit de traiter aveuglément tous les résultats comme un appariement univoque.

Une recherche élargie à Q25188, Q60834962 et Q484048 a subi deux `ConnectTimeout` (42,096 s puis 42,092 s observées), sans réponse HTTP après la reprise unique. Les propriétés DBpedia, Amélie et l'absence de lien restent donc à vérifier; aucune propriété n'est retenue sur la base de suppositions.

### Inventaire ciblé d'Inception

Une requête réelle limitée à 100 lignes sur les prédicats `dbo:` et `dbp:` a répondu HTTP 200 après une reprise : première tentative `ConnectTimeout` (42,852 s), puis réponse en 1,433 s. Elle montrait notamment `dbo:Work/runtime` = `148.0` avec l'unité `minute`, `dbo:runtime` = `8880.0`, `dbo:director`, `dbo:producer`, `dbo:starring` et des valeurs `dbo:description` dans plusieurs langues. La limite de 100 lignes ne permet pas de considérer cet inventaire comme exhaustif.

Une requête ciblée sur Inception a ensuite répondu HTTP 200 en 0,771 s. Elle confirmait `dbo:description` en anglais (« 2010 film directed by Christopher Nolan ») et en français (« film de Christopher Nolan, sorti en 2010 »), ainsi que des valeurs pour `dbo:director`, `dbo:producer`, `dbo:starring`, `dbp:director` et `dbp:starring`. Aucune ligne `dbo:abstract` ni date de sortie n'apparaissait dans cette réponse ciblée; cela reste une observation limitée à cette requête et à cet instant.

La même réponse contenait de nombreux `rdfs:label` fr/en sur la ressource Inception, dont des titres sans rapport apparent (par exemple « CorelDRAW » et « 1941 (film) »). Ne pas choisir un label DBpedia à partir de cette réponse. L'explication par les liens `owl:sameAs` et leur traitement par le endpoint est plausible, mais n'est pas prouvée.

Après correction du filtre de langue pour inclure aussi les littéraux sans langue (notamment les valeurs numériques), la requête ciblée a subi deux `ConnectTimeout` (42,068 s puis 42,096 s observées). Aucune réponse HTTP ni fixture n'a été obtenue. Conformément à la règle d'arrêt, aucun autre appel DBpedia n'a été envoyé après ces échecs. Les durées, la date de sortie et les autres films n'ont donc pas été revalidés.

### Dernières observations avant la mise en pause

Les contrôles d'identité ont confirmé un lien `owl:sameAs` exact entre `http://dbpedia.org/resource/Inception` et Q25188, ainsi qu'entre `http://dbpedia.org/resource/Dune_(2021_film)` et Q60834962. Pour Amélie (Q484048), la candidate obtenue par sitelink n'a rien renvoyé ; la recherche de repli limitée aux ressources de type `dbo:Film` a trouvé une seule ressource : `http://dbpedia.org/resource/Amélie`. Ces résultats sont enregistrés dans les fixtures `reelle_dbpedia_sameas_exact_*.json` et `reelle_dbpedia_sameas_film_fallback_Q484048.json`.

Une requête ciblée sur les dix personnes liées à Inception a confirmé pour chacune un lien `owl:sameAs` vers un QID Wikidata : Christopher Nolan (Q25191), Cillian Murphy (Q202589), Elliot Page (Q173399), Joseph Gordon-Levitt (Q177311), Ken Watanabe (Q211553), Leonardo DiCaprio (Q38111), Marion Cotillard (Q8927), Michael Caine (Q123351), Tom Berenger (Q299317) et Tom Hardy (Q208026). Cela vérifie leurs liens d'identité, pas l'exhaustivité de la distribution ni les propriétés DBpedia de ces personnes.

Le dernier contrôle exact a échoué deux fois par `ConnectTimeout`, après 42,066 s puis 42,058 s, sans réponse HTTP. Conformément à la règle d'arrêt, tous les appels réseau DBpedia sont mis en pause ; aucune autre tentative live ne sera faite pour cette étape. À la date de ces observations, l'étape 3 restait inachevée : `dbpedia.py` n'était pas créé et les cases 3.2 à 3.5 étaient décochées.

### Mise à jour après validation hors réseau

L'étape 3.2–3.5 a depuis été implémentée et vérifiée uniquement à partir des fixtures enregistrées : appariement exact par sitelink, repli `dbo:Film` accepté seulement s'il est unique, propriétés confirmées sans `rdfs:label`, et liens de personnes par `owl:sameAs`. Les erreurs du client SPARQL sont propagées. `pytest` passe avec 40 tests ; cela valide le code et les réponses archivées, pas la disponibilité actuelle de DBpedia. Aucun appel réseau n'a été effectué pendant cette mise à jour et l'endpoint reste en pause.

### Découverte d'une ressource DBpedia par film

Pour un QID donné, CineGraph lit d'abord dans Wikidata le sitelink vers la page
Wikipédia anglaise et en déduit une ressource DBpedia candidate. Ce sitelink ne
prouve pas l'identité : une requête DBpedia vérifie toujours le `owl:sameAs`
exact de cette ressource vers le même QID avant de l'accepter.

Si le sitelink est absent, ambigu ou ne passe pas cette vérification, le repli
interroge directement DBpedia pour une ressource de type `dbo:Film` portant le
`owl:sameAs` du QID ; le repli n'est accepté que s'il est non ambigu. Aucun
rapprochement par ressemblance de noms n'est effectué. La découverte finale
(ressource trouvée ou absence) est mise en cache par QID pendant 24 h au moyen
de `st.cache_data`. Ce cache est partagé entre sessions Streamlit, mais ne
contient que la correspondance publique QID→URI ; ce partage n'expose aucune
donnée privée et n'est pas problématique. Une ressource DBpedia modifiée peut
toutefois rester obsolète jusqu'à expiration du TTL.

## Conception légère — recherche personne et Explorer

La recherche d'une personne charge la personne et la liste de ses films avec
uniquement l'identifiant, le libellé et l'année. Elle ne récupère pas les détails
complets de chaque film ; son budget maximal est de 6 appels réseau, dont un
appel séparé pour le total des films.

**Explorer est léger.** Les nœuds ajoutés (par exemple les films d'un acteur)
utilisent uniquement les données de listes : identifiant, libellé, année et
relation. Aucun détail complet ni appel DBpedia par film. Les détails complets
(personnes, distribution, genres, pays et date) ne sont chargés depuis Wikidata
que lorsqu'un film précis est exploré, un seul à la fois. Explorer ne fait
jamais d'appel DBpedia. Budget maximal : 6 tentatives réseau par clic, espacées
d'au moins une seconde, reprises de connexion comprises. Un nœud déjà exploré
est marqué et ne déclenche aucun nouvel appel.

L'exploration d'une personne suit exclusivement le type du nœud sélectionné :
Acteur → P161, Réalisateur → P57, Producteur → P162. Les autres rôles présents
dans ses détails ne sont pas chargés par ce clic. Ainsi, Christopher Nolan
reste un seul nœud lorsqu'il est réalisateur et producteur ; si ce nœud est de
type Réalisateur, Explorer charge ses films via P57 et les relie par
« réalisé par », sans charger les crédits Producteur P162. C'est une limite
fonctionnelle assumée, pas une fusion de personnes distinctes.

## Délai réseau et progression vivante

Chaque parcours de recherche utilise un délai minimal d'une seconde entre deux
appels réseau réellement lancés. Les réponses JSON valides sont mises en cache
individuellement pendant 10 minutes ; un cache hit ne lance aucun appel et
n'ajoute aucun délai. Le cache de découverte DBpedia par QID conserve son TTL
distinct de 24 heures ; ses requêtes de découverte ne sont pas cachées
séparément, afin qu'une erreur ne laisse pas une réponse brute en cache. Les
erreurs HTTP, timeouts, JSON invalide et enveloppes SPARQL invalides ne sont pas
mémorisés comme réponses valides.

La progression est portée par `st.status` dans l'interface, hors des fonctions
`st.cache_data`. Streamlit 1.67.0 capture et rejoue les éléments UI émis dans
une fonction cachée ; les helpers cachés n'émettent donc aucun élément. La
découverte DBpedia diffère son signal de progression jusqu'au retour du cache.
Le texte compte uniquement les appels réseau réellement lancés, sans total
prédéfini.

Avec l'horloge simulée du test, un parcours de 11 appels immédiats ajoute
exactement 10 secondes (10 intervalles). Le délai de reprise déjà prévu de
2 secondes pour une erreur de connexion satisfait l'intervalle minimal et
n'entraîne pas de seconde pause. Aucun sleep réel n'est exécuté par `pytest`.

## Compléter, pas comparer

Wikidata est la source principale : une valeur présente n'est jamais remplacée. DBpedia complète uniquement les champs vides, en suivant `owl:sameAs` depuis le QID, jamais par ressemblance de noms. Chaque champ conserve sa source, visible dans le panneau de détails; aucune différence entre sources n'est affichée. DBpedia ne contient pas toutes les entités : sans lien `owl:sameAs`, aucune complétion DBpedia n'est possible.

## Distribution d'Inception

Aucun qualificatif d'ordre P1545 n'est présent sur les déclarations P161 de la distribution d'Inception. En l'absence de cet ordre éditorial, le tri par QID est arbitraire; l'interface doit indiquer « 20 affichés sur N ».

Les libellés des genres proviennent de Wikidata et peuvent être très spécifiques; ils ne doivent pas être simplifiés ni remplacés par des catégories inventées.

## Étape 5 — Fusion simple

La fusion identifie le film par son QID Wikidata et n'accepte les détails DBpedia que si `DBpediaFilmDetails.wikidata_qid`, issu du lien `owl:sameAs`, correspond exactement à ce QID. Une ressource sans ce lien explicite ou avec un autre QID est rejetée. Le titre, l'année et la date Wikidata restent prioritaires; les descriptions DBpedia gardent leur langue et les durées gardent leur unité. Chaque détail conserve sa provenance.

Les personnes Wikidata sont indexées par `wd:<QID>`. Une personne DBpedia rejoint cette entité uniquement si son QID explicite est identique. Sans QID correspondant, elle reste distincte sous `db:<nom_ressource>`, même si son nom ressemble ou est identique à celui d'une personne Wikidata. Il n'y a pas de rapprochement par nom.

Pour afficher une personne DBpedia non reliée, le libellé est dérivé du dernier segment de l'URI de ressource : décodage URL puis remplacement des underscores par des espaces (par exemple `Am%C3%A9lie_Poulain` devient « Amélie Poulain »). L'identifiant `db:` garde le segment décodé avec ses underscores. Ce choix ne s'appuie pas sur `rdfs:label`, dont les valeurs sont polluées dans les observations archivées; le nom dérivé reste un libellé d'affichage, pas une preuve d'identité.

Le nettoyage est limité aux valeurs blanches et aux doublons ayant le même identifiant stable. Les tests de fusion utilisent des objets de données locaux et ne contactent aucun endpoint.

## Diagnostic ciblé d'Interstellar — bloc A

Trois requêtes HTTP réelles ont été utilisées dans le budget du bloc A : recherche
Wikidata du titre (`Q13417189`, HTTP 200, 0,819 s), récupération du sitelink anglais
par le modèle `wikidata_sitelinks_en.rq` (HTTP 200, 10,398 s, article
`Interstellar_(film)`), puis une seule requête DBpedia de propriétés pour la
ressource `http://dbpedia.org/resource/Interstellar_(film)`.

La requête DBpedia a répondu HTTP 200, `Content-Type: application/sparql-results+json`,
en 0,366 s avec 14 bindings. Le début des 300 premiers caractères du corps montre
une enveloppe SPARQL JSON et une première valeur `dbo:Work/runtime` de type
littéral avec langue `arz` ; ce n'était ni une page d'erreur HTTP ni une réponse
JSON visiblement tronquée.

Le passage de cette réponse en mémoire dans `_parse_film_properties` a levé
`InvalidSparqlResponseError: La réponse SPARQL ne contient pas l'URI attendue pour
value.` Le code exige une URI pour les valeurs `dbo:director`, `dbo:producer` et
`dbo:starring`. La binding précise ayant déclenché l'erreur n'a pas été conservée ;
on ne peut donc pas identifier son prédicat ni démontrer si le terme renvoyé est
une anomalie DBpedia. Le constat prouvé est que le parseur du programme rejette
une binding inattendue sans indiquer le prédicat ni son type réel. Aucun nouvel
appel DBpedia n'a été tenté.

À la fin du bloc A1, la correction proposée mais pas encore appliquée à ce stade
était d'inclure le prédicat et le type de terme dans le diagnostic, puis d'ignorer
uniquement les valeurs optionnelles de personne mal typées, avec un avertissement
explicite et conservation des autres données valides. Le bloc A2 ci-dessous met
en œuvre la tolérance champ par champ.

## Bloc A2 — tolérance champ par champ

Une nouvelle requête réelle sur `dbpedia_properties.rq` a été envoyée pour
Interstellar après affichage du texte SPARQL. La réponse brute a été enregistrée
avant tout décodage dans
`tests/fixtures/reelle_dbpedia_interstellar.json` : HTTP 200,
`application/sparql-results+json`, 0,453 s, 14 bindings, 3 372 octets.

La première binding donne `dbo:Work/runtime` comme littéral `فيلم 2014`,
`xml:lang=arz`, sans datatype. La binding qui faisait échouer l'ancien parseur
est `dbo:director`, dont `value` est également un littéral (`فيلم 2014`,
`xml:lang=arz`) au lieu d'une URI ; `dbo:producer` et `dbo:starring` présentent
le même type de valeur. Les descriptions sont aussi en langue `arz`, hors des
langues fr/en retenues. Ces champs ne constituent pas des personnes ni une durée
numérique et sont ignorés individuellement avec un avertissement.

Le test hors réseau reproduit l'ancien échec sur la fixture brute :
`InvalidSparqlResponseError` à `dbo:director`, `value.type=literal`. Le parseur
corrigé tolère les valeurs de détail mal typées, conserve les URI de personnes
uniquement si elles sont bien de type `uri` et une ressource DBpedia valide, et
préserve le datatype et l'unité déclarés des durées numériques.

Un second appel réel à `dbpedia_sameas_exact.rq` a confirmé le lien exact
`http://dbpedia.org/resource/Interstellar_(film)` →
`http://www.wikidata.org/entity/Q13417189` (HTTP 200,
`application/sparql-results+json`, 0,327 s, une binding). Sa réponse brute est
archivée dans `tests/fixtures/reelle_dbpedia_sameas_interstellar.json`.

Les tests hors réseau combinant la réponse brute des propriétés et le modèle
Wikidata vérifient que le résultat reste sourcé par Wikidata et DBpedia, avec
l'avertissement discret « Certaines informations DBpedia n'ont pas pu être lues ».
La vérification complète dans l'interface après modification n'a pas été faite :
le budget de deux appels réels a été utilisé pour les deux requêtes DBpedia, sans
relancer une recherche complète Wikidata.
