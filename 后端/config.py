import os

# --- LLM ---
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-aeb4f1d32ac44a949a58828582e1dbdf")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro")

# --- Upload ---
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "doc"}
DATA_ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls"}
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")

# --- LLM parameters ---
LLM_TEMPERATURE = 0.7
LLM_MAX_TOKENS = 16384
LLM_CHAT_MAX_TOKENS = 2048  # smaller = faster for chat responses
LLM_SECTION_MAX_TOKENS = 8192   # per-section content generation (Phase 3b)
LLM_HEADER_MAX_TOKENS = 4096    # title + abstract + keywords (Phase 3a)
LLM_REFS_MAX_TOKENS = 4096      # references (Phase 3c)

# --- Quality presets ---
QUALITY_PRESETS = {
    "low": {
        "label": "快速生成",
        "desc": "段落精炼，生成速度快",
        "section_tokens": 4096,
        "header_tokens": 2048,
        "refs_tokens": 2048,
        "min_paras": 1,
        "max_paras": 1,
        "min_chars": 50,
        "ref_count": 5,
        "abstract_words": "300-400",
    },
    "medium": {
        "label": "标准生成",
        "desc": "内容详实，平衡质量与速度",
        "section_tokens": 8192,
        "header_tokens": 4096,
        "refs_tokens": 4096,
        "min_paras": 2,
        "max_paras": 3,
        "min_chars": 80,
        "ref_count": 8,
        "abstract_words": "500-700",
    },
    "high": {
        "label": "深度生成",
        "desc": "内容详尽，学术水准最高",
        "section_tokens": 16384,
        "header_tokens": 8192,
        "refs_tokens": 8192,
        "min_paras": 2,
        "max_paras": 4,
        "min_chars": 150,
        "ref_count": 12,
        "abstract_words": "800-1000",
    },
}
DEFAULT_QUALITY = "medium"
