from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[3]
_local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
DATA_DIR = Path(_local_app_data) / "Shopora"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = f"sqlite:///{(DATA_DIR / 'shopora.db').as_posix()}"
