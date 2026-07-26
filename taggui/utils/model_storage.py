import os
import sys
from pathlib import Path


def get_application_directory() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_default_models_directory() -> Path:
    return get_application_directory() / 'models'


def configure_huggingface_storage(
        models_directory: Path | str | None = None) -> Path:
    models_directory = Path(models_directory or get_default_models_directory())
    models_directory = models_directory.expanduser().resolve()
    cache_directory = models_directory / '.cache'
    cache_directory.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('HF_ENDPOINT', 'https://hf-mirror.com')
    # The user-selected location must win over stale process-level variables;
    # otherwise a packaged build may silently write back to the system drive.
    os.environ['HF_HOME'] = str(cache_directory)
    os.environ['HUGGINGFACE_HUB_CACHE'] = str(cache_directory / 'hub')
    return models_directory
