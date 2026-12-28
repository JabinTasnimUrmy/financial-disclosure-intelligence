import os
from pathlib import Path

DATA = Path(os.getenv("DATA_FOLDER", "data"))
RAW = DATA / "raw"
READY = DATA / "ready"
COMPANIES = Path(os.getenv("COMPANY_LIST", "config/companies.csv"))
SEC_CONTACT = os.getenv("SEC_CONTACT", "").strip()
SEC_REQUESTS_PER_SECOND = 5
VECTORS = DATA / "vectors"
MODELS = DATA / "models"
EMBEDDING_MODEL = "nomic-ai/nomic-embed-text-v1.5-Q"
QUERY_PREFIX = "search_query: "
PASSAGE_PREFIX = "search_document: "
EMBEDDING_THREADS = int(os.getenv("EMBEDDING_THREADS", "10"))
TEXTS_PER_BATCH = 16
TEXTS_PER_SAVE = 480
DATABRICKS_HOST = os.getenv("DATABRICKS_HOST", "").strip()
DATABRICKS_TOKEN = os.getenv("DATABRICKS_TOKEN", "").strip()
SEARCH_INDEX = os.getenv("SEARCH_INDEX", "workspace.disclosure.passage_index")
ANSWER_MODEL = "system.ai.gpt-oss-120b"
WEB = Path("web")
ADDED_COMPANIES = Path("config/added.csv")
PREVIOUS = DATA / "previous"
CHANGES = DATA / "changes"
FINDINGS = Path("web/data")
MEASURED = Path("results/change_test.json")
RUNS = DATA / "runs"
RECORDED = Path("web/recorded")
EXAMS = DATA / "exams"
EXAM_RESULTS = Path("results")
