"""Model files, downloaded automatically on first use and checked against a pinned
SHA-256 so a tampered or truncated download is rejected."""
import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

from .paths import models_dir

_ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"

YUNET = ("face_detection_yunet_2023mar.onnx",
         f"{_ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
         "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4")
SFACE = ("face_recognition_sface_2021dec.onnx",
         f"{_ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
         "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")
VOSK_NAME = "vosk-model-small-en-us-0.15"
VOSK_ZIP = (f"{VOSK_NAME}.zip",
            f"https://alphacephei.com/vosk/models/{VOSK_NAME}.zip",
            "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _download(url, sha256, dest: Path):
    """Download to a temp file, verify the checksum, then move into place."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {dest.name} (one-time) ...", file=sys.stderr)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False, suffix=".part") as tmp:
        tmp_path = Path(tmp.name)
        try:
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                for block in r.iter_content(1 << 20):
                    tmp.write(block)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
    if _sha256(tmp_path) != sha256:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch for {dest.name}; refusing to use it.")
    shutil.move(str(tmp_path), dest)


def _ensure_file(spec) -> Path:
    name, url, sha = spec
    path = models_dir() / name
    if not path.exists():
        _download(url, sha, path)
    return path


def face_models():
    """Return (detector_path, recognizer_path), downloading them if needed."""
    return str(_ensure_file(YUNET)), str(_ensure_file(SFACE))


def vosk_model() -> str:
    """Return the folder of the offline speech model, downloading it if needed."""
    target = models_dir() / VOSK_NAME
    if not target.is_dir():
        zip_path = models_dir() / VOSK_ZIP[0]
        _download(VOSK_ZIP[1], VOSK_ZIP[2], zip_path)
        with zipfile.ZipFile(zip_path) as z:
            root = models_dir().resolve()
            for member in z.namelist():            # guard against path traversal
                if not (root / member).resolve().is_relative_to(root):
                    raise RuntimeError("Unsafe path in model archive.")
            z.extractall(models_dir())
        zip_path.unlink(missing_ok=True)
    return str(target)
