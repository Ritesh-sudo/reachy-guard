"""`reachy-guard doctor` and `reachy-guard voice-test`."""
import json
import sys
import time

import cv2
import numpy as np

from . import __version__
from .faces import load_enrolled
from .models import face_models
from .paths import clips_dir, config_dir, data_dir, enroll_dir
from .runner import ROBOT_HELP, VOICE_HELP, _open_robot


def doctor(robot=False):
    print(f"reachy-guard {__version__} (Python {sys.version.split()[0]})")
    print(f"  settings : {config_dir()}")
    print(f"  data     : {data_dir()}")
    print(f"  clips    : {clips_dir()}")

    try:
        face_models()
        print("OK   face models present")
    except Exception as exc:
        print(f"FAIL face models: {type(exc).__name__}: {exc}")

    people = load_enrolled()
    if people:
        print(f"OK   enrolled: {', '.join(people)}")
    else:
        print("WARN nobody enrolled yet (run: reachy-guard enroll <name>)")

    cap = cv2.VideoCapture(0)
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    print("OK   webcam works" if ok else
          "FAIL webcam not available (check camera permission for your terminal)")

    for mod, extra in (("reachy_mini", "robot"), ("vosk", "voice")):
        try:
            __import__(mod)
            print(f"OK   {mod} installed")
        except ImportError:
            print(f"--   {mod} not installed (optional: pip install 'reachy-guard[{extra}]')")

    if robot:
        with _open_robot() as mini:
            print("OK   connected to the robot")
            frame = None
            for _ in range(20):
                frame = mini.media.get_frame()
                if frame is not None:
                    break
                time.sleep(0.25)
            print(f"{'OK  ' if frame is not None else 'FAIL'} robot camera "
                  f"{'frame ' + str(frame.shape) if frame is not None else 'gave no frame in 5s'}")


def voice_test():
    """Can we hear "Reachy, secure my room" / "Reachy, I am here"? Fully offline (Vosk)."""
    try:
        import vosk
        from .voice import GRAMMAR, SAMPLE_RATE, phrase_to_command, to_vosk_bytes
    except ImportError:
        sys.exit(VOICE_HELP)
    from .models import vosk_model

    vosk.SetLogLevel(-1)
    recognizer = vosk.KaldiRecognizer(vosk.Model(vosk_model()), SAMPLE_RATE, json.dumps(GRAMMAR))
    with _open_robot() as mini:
        mini.media.start_recording()
        print('Listening. Say "Reachy, secure my room" or "Reachy, I am here". (Ctrl+C to stop)\n')
        start, last_report, captured, levels = time.time(), time.time(), 0, []
        try:
            while True:
                chunk = mini.media.get_audio_sample()
                if chunk is None or len(chunk) == 0:
                    time.sleep(0.005)
                    continue
                captured += len(chunk)
                levels.append(float(np.sqrt(np.mean(chunk ** 2))))
                if recognizer.AcceptWaveform(to_vosk_bytes(chunk)):
                    heard = json.loads(recognizer.Result()).get("text", "").strip()
                    command = phrase_to_command(heard)
                    if command:
                        print(f'  >>> {command.upper():8} recognizer said: "{heard}"')
                    elif heard:
                        print(f'  (no command)  recognizer said: "{heard}"')
                now = time.time()
                if now - last_report >= 10:
                    level = float(np.mean(levels)) if levels else 0.0
                    print(f"[mic] level {level:.4f} "
                          f"{'(SILENT - check microphone permission)' if level < 1e-5 else '(ok)'}"
                          f" | received {captured / SAMPLE_RATE:.1f}s of audio in {now - start:.1f}s")
                    last_report, levels = now, []
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            mini.media.stop_recording()
