import hashlib

import numpy as np
import pytest

from reachy_guard import models
from reachy_guard.alerts import AlertGate
from reachy_guard.enroll import clean_name
from reachy_guard.runner import ARMED, IDLE, decide


def test_decide_policy():
    assert decide(IDLE, "arm", False) == (ARMED, "armed")
    assert decide(ARMED, "disarm", True) == (IDLE, "disarmed")
    # voice alone must never disarm
    assert decide(ARMED, "disarm", False) == (ARMED, "rejected")
    assert decide(IDLE, "disarm", True) == (IDLE, None)


def test_phrase_to_command():
    pytest.importorskip("vosk")
    from reachy_guard.voice import phrase_to_command
    assert phrase_to_command("richie secure my room") == "arm"
    assert phrase_to_command("[unk] i am here") == "disarm"
    assert phrase_to_command("secure my room") is None      # needs a wake word
    assert phrase_to_command("hello there") is None


def test_alert_gate_fires_and_cancels():
    gate = AlertGate(confirm_frames=3, post_roll=1.0, cooldown=5.0, owner_grace=2.0)
    frame, t, events = np.zeros((2, 2, 3), np.uint8), 0.0, []
    for _ in range(3):
        t += 0.1
        events.append(gate.update(t, frame, True, False, []))
    assert events[-1] == ("started", None)
    t += 0.1
    assert gate.update(t, frame, True, True, [])[0] == "cancelled"   # owner shows up


def test_clean_name_rejects_path_tricks():
    assert clean_name(" Alice ") == "alice"
    for bad in ("../x", "a/b", "", "x" * 40):
        with pytest.raises(SystemExit):
            clean_name(bad)


def test_paths_override(tmp_path, monkeypatch):
    from reachy_guard import paths
    monkeypatch.setenv("REACHY_GUARD_HOME", str(tmp_path))
    assert paths.enroll_dir() == tmp_path / "enrolled"
    assert paths.env_path() == tmp_path / ".env"


def test_bad_checksum_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("REACHY_GUARD_HOME", str(tmp_path))

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_content(self, n): yield b"not the real model"

    monkeypatch.setattr(models.requests, "get", lambda *a, **k: FakeResp())
    dest = tmp_path / "models" / "x.onnx"
    with pytest.raises(RuntimeError):
        models._download("http://example/x", hashlib.sha256(b"other").hexdigest(), dest)
    assert not dest.exists()
    assert not list((tmp_path / "models").glob("*.part"))
