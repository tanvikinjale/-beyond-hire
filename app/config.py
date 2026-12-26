import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Files on this computer. On Render they are lost at every restart, so resumes go to a bucket there (RESUME_BUCKET)
DATA_DIR = Path(os.getenv("DATA_DIR") or (ROOT / "data"))
# Send cookies only over HTTPS when deployed (set COOKIE_SECURE=1 on Render)
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
RESUME_DIR = DATA_DIR / "resumes"
DB_PATH = DATA_DIR / "beyond_hire.db"  # old SQLite file, only read by scripts/sqlite_to_postgres.py
FRONTEND_DIR = ROOT / "frontend" / "dist"  # the built React app (npm run build)

for d in (DATA_DIR, RESUME_DIR):
    d.mkdir(parents=True, exist_ok=True)


def _f(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


def _database_url(raw):
    """Hosts hand out postgres:// or postgresql:// URLs; SQLAlchemy needs the driver (psycopg 3) named too."""
    raw = raw.strip()
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            return "postgresql+psycopg://" + raw[len(prefix):]
    return raw


DATABASE_URL = _database_url(os.getenv("DATABASE_URL", ""))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip()
GEMINI_FALLBACK_MODELS = [
    m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",") if m.strip()
]
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001").strip()

W_LLM = _f("W_LLM", 0.60)
W_EMBED = _f("W_EMBED", 0.25)
W_ACADEMIC = _f("W_ACADEMIC", 0.15)
# Most requests one ranking may send to Gemini. After that, the remaining resumes get the local scorer.
MAX_AI_CALLS = max(0, int(_f("MAX_AI_CALLS", 300)))
# The fairness check tells HR when the AI score changes by more than this without name, gender words, college etc.
FAIRNESS_GAP = _f("FAIRNESS_GAP", 10)
# The time zone of the office: interviews are suggested during its working hours
TIMEZONE = os.getenv("TIMEZONE", "").strip() or "Asia/Kolkata"
# The secret an AI assistant needs to read data through /mcp (see mcp_server.py). Empty: the MCP server is off.
MCP_TOKEN = os.getenv("MCP_TOKEN", "").strip()
# Sends "forgot password" emails through brevo.com (see mailer.py). MAIL_FROM is a sender address verified there.
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
if BREVO_API_KEY.lower() == "off":
    BREVO_API_KEY = ""
MAIL_FROM = os.getenv("MAIL_FROM", "").strip()
# The address people open the app at, for links in emails. Render sets RENDER_EXTERNAL_URL itself.
APP_URL = (os.getenv("APP_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip() or "http://localhost:5173").rstrip("/")
# Records every AI step on the LangSmith website (see tracing.py). Without a key it's off.
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "").strip()
if LANGSMITH_API_KEY.lower() == "off":
    LANGSMITH_API_KEY = ""
LANGSMITH_ENDPOINT = os.getenv("LANGSMITH_ENDPOINT", "").strip() or "https://api.smith.langchain.com"
# Where the records go in LangSmith: this agent, and local, development, staging or production
LANGSMITH_AGENT_ID = os.getenv("LANGSMITH_AGENT_ID", "").strip() or "hiringagent"
LANGSMITH_AGENT_ENVIRONMENT = os.getenv("LANGSMITH_AGENT_ENVIRONMENT", "").strip() or "local"
# Also send resumes, prompts and answers. Only for made-up resumes!
LANGSMITH_SHOW_TEXT = os.getenv("LANGSMITH_SHOW_TEXT", "0").strip() == "1"
# Keep resumes in this online storage bucket instead of in DATA_DIR/resumes (see files.py)
RESUME_BUCKET = os.getenv("RESUME_BUCKET", "").strip()
LLM_CONCURRENCY = max(1, int(_f("LLM_CONCURRENCY", 2)))

MAX_FILE_MB = 15
RESUME_EXTS = {".pdf", ".docx", ".txt", ".md"}
SHEET_EXTS = {".xlsx", ".csv"}


def gemini_enabled() -> bool:
    return bool(GEMINI_API_KEY)
