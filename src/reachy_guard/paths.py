"""Where reachy-guard keeps its files.

Everything lives in per-user folders chosen by the OS (via platformdirs), so the
package works the same no matter where it was installed from or what directory
you run it in. Override with REACHY_GUARD_HOME to put it all in one folder.
"""
import os
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

APP = "reachy-guard"


def _override():
    home = os.environ.get("REACHY_GUARD_HOME")
    return Path(home).expanduser() if home else None


def config_dir() -> Path:
    return _override() or Path(user_config_dir(APP))


def data_dir() -> Path:
    return _override() or Path(user_data_dir(APP))


def env_path() -> Path:
    """Settings file (notification secrets). Created owner-read/write only."""
    return config_dir() / ".env"


def enroll_dir() -> Path:
    """One .npy file per enrolled person (face embeddings: private!)."""
    return data_dir() / "enrolled"


def models_dir() -> Path:
    return data_dir() / "models"


def clips_dir() -> Path:
    """Alert clips. CLIP_DIR in the settings overrides this."""
    return Path(os.path.expanduser(os.getenv("CLIP_DIR", ""))) if os.getenv("CLIP_DIR") \
        else data_dir() / "alerts"


def private_mkdir(path: Path) -> Path:
    """Create a folder only the current user can read (it holds biometric data)."""
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path
