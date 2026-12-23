import logging
import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parents[2]


def _api_key() -> str:
    """The dashboard key. Without one, use a random key instead of a published default."""
    key = os.getenv("API_KEY")
    if key:
        return key
    key = secrets.token_urlsafe(24)
    logging.getLogger("IssuePilot").warning(
        "API_KEY is not set. Temporary key for this run: %s", key
    )
    return key


class Config:
    GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
    REPO_NAME = os.getenv("REPO_NAME")  # format: "owner/repo"
    MODEL_PATH = os.getenv("MODEL_PATH", "model_artifacts/model.pkl")
    VECTORIZER_PATH = os.getenv("VECTORIZER_PATH", "model_artifacts/vectorizer.pkl")
    STORAGE_FILE = os.getenv("STORAGE_FILE", "storage.json")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    API_KEY = _api_key()
    WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
    FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", REPO_ROOT / "frontend"))
    TRAINING_DATA = Path(os.getenv("TRAINING_DATA", REPO_ROOT / "data" / "labeled_issues.json"))
