"""Configuration commune de CineGraph."""

WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
WIKIDATA_API_ENDPOINT = "https://www.wikidata.org/w/api.php"
DBPEDIA_ENDPOINT = "https://dbpedia.org/sparql"

USER_AGENT = "CineGraph/0.1 (projet M1 IA, Universite de Bejaia; contact: yanis.bouguerra@se.univ-bejaia.dz)"
REQUEST_TIMEOUT_SECONDS = 30
NETWORK_REQUEST_MIN_INTERVAL_SECONDS = 1
NETWORK_RESPONSE_CACHE_TTL_SECONDS = 600
DBPEDIA_DISCOVERY_CACHE_TTL_SECONDS = 24 * 60 * 60

WIKIDATA_SEARCH_LIMIT = 50
ACTOR_RESULT_LIMIT = 20
SEARCH_RESULT_LIMIT = 20
EXPLORATION_NODE_LIMIT = 20
EXPLORATION_REQUEST_ATTEMPT_LIMIT = 6
GRAPH_NODE_LIMIT = 150

LANGUAGES = ("fr", "en")
WIKIDATA_LABEL_LANGUAGES = ("fr", "en", "mul")
