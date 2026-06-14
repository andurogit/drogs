import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file if it exists
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

# Web server configuration
PORT = int(os.environ.get("PORT", 38769))
SECRET_KEY = os.environ.get("SECRET_KEY", "grok-studio-fallback-secret-key-9988")

# Default Mock Mode setting (can also be toggled in session/UI)
DEFAULT_MOCK_MODE = os.environ.get("MOCK_MODE", "true").lower() == "true"

# Fallback xAI API Key from environment if user does not supply one
DEFAULT_XAI_API_KEY = os.environ.get("XAI_API_KEY", "")

# Directory configurations
MEDIA_DIR = BASE_DIR / "media-library"
IMAGES_DIR = MEDIA_DIR / "images"
EDITS_DIR = MEDIA_DIR / "edits"
VIDEOS_DIR = MEDIA_DIR / "videos"
UPLOADS_DIR = MEDIA_DIR / "uploads"
METADATA_FILE = MEDIA_DIR / "metadata.json"

# Ensure directories exist
for directory in [IMAGES_DIR, EDITS_DIR, VIDEOS_DIR, UPLOADS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# OAuth Settings
OAUTH_PROVIDER = os.environ.get("OAUTH_PROVIDER", "").lower()
GITHUB_CLIENT_ID = os.environ.get("GITHUB_CLIENT_ID", "")
GITHUB_CLIENT_SECRET = os.environ.get("GITHUB_CLIENT_SECRET", "")
