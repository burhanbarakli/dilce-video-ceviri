"""Shared locations for the portable local runtime (no network calls)."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def runtime_dir():
    if os.environ.get("DILCE_RUNTIME_DIR"):
        return Path(os.environ["DILCE_RUNTIME_DIR"]).expanduser().resolve()
    try:
        return Path(json.loads((ROOT / ".local-runtime.json").read_text())["path"])
    except (OSError, ValueError, KeyError, TypeError):
        return ROOT / ".runtime"


def models_ready():
    from model_catalog import profile_ready
    return profile_ready("cpu") and profile_ready("translation") and profile_ready("vad")


def models_dir():
    if os.environ.get("DILCE_MODELS_DIR"):
        return Path(os.environ["DILCE_MODELS_DIR"]).expanduser().resolve()
    try:
        return Path(json.loads((ROOT / ".model-storage.json").read_text())["path"])
    except (OSError, ValueError, KeyError, TypeError):
        return runtime_dir() / "models"


def check_model_storage():
    """Do not silently recreate a missing removable mount on the internal drive."""
    path = models_dir()
    if path.parts[:2] == ("/", "Volumes") and len(path.parts) > 2:
        if not os.path.ismount(str(Path(*path.parts[:3]))):
            raise RuntimeError("Modellerin bulunduğu harici disk bağlı değil. Diski bağlayıp yeniden deneyin: " + str(path))
    if os.name == "nt" and path.drive and not Path(path.anchor).exists():
        raise RuntimeError("Model diski bağlı değil: " + path.drive)
    return path
