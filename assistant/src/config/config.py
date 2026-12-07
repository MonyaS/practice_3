from getenv import Env

Env.set_prefix("")

environment = Env("ENV", default="local")
debug = Env("DEBUG", type=bool, default=False)
projectId = Env("PROJECT_ID", type=int, default=90)

port = Env("PORT", type=int, default=3009)
project = Env("PROJECT", default="assistant")
projectAlias = Env("PROJECT_ALIAS", default="assistant")
build = Env("MONITOR_BUILD", default="1")

sentryDsn = Env("SENTRY_DSN", default="https://e166da0fb1622039678f7cf4f642fce9@sentry.itstep.org/135")

redisSocket = Env("REDIS_SOCK", default="")
redisDb = Env("REDIS_DB", default="")

MILVUS_DB_HOST = Env("MILVUS_DB_HOST", default="http://localhost")
MILVUS_DB_PORT = Env("MILVUS_DB_PORT", default="19530")
MILVUS_DB_NAME = Env("MILVUS_DB_NAME", default="assistant_app")

# Main SQL Db credentials
DB_HOST = Env("DB_HOST", default="").get()
DB_PORT = Env("DB_PORT", default="").get()
DB_PASSWORD = Env("DB_PASSWORD", default="").get()
DB_USERNAME = Env("DB_USERNAME", default="").get()
DB_NAME = Env("DB_NAME", default="").get()

# MCP server credentials
MCP_HOST = Env("MCP_HOST", default="https://mcp.itstep.org")

# Neuro credentials
NEURO_HOST = Env("NEURO_HOST")
NEURO_TOKEN = Env("NEURO_TOKEN")
# Neuro credentials
GEMINI_TOKEN = Env("GEMINI_TOKEN",default="AIzaSyAF-vL0MriCYzozHh6At-mbn1g5qFukUxg")

OPENAI_TOKEN = Env("OPENAI_TOKEN")

EMBEDDING_MODEL = "BAAI/bge-m3"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
# How many candidates to fetch from the vector store before reranking.
RERANKER_CANDIDATES = 20
# Minimum reranker relevance (sigmoid of the cross-encoder score, 0..1) for a
# chunk to be returned. Chunks below this are treated as not relevant.
RERANKER_SCORE_THRESHOLD = 0.3

ORDER_FOR_PROMPTS =[
    "uk",
    "ru",
    "en"
]





class FileConfig(object):
    CACHE_TYPE = "FileSystemCache"
    CACHE_DIR = "runtime/cache"
