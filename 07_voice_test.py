"""Step 6a: VOICE TEST - can we hear "Reachy, secure my room" / "Reachy, I am here"?

Runs fully offline (Vosk) on the audio from the robot's microphone. In the
simulator that is your Mac's default microphone. Nothing is recorded or sent anywhere.

The recognizer doesn't know the word "Reachy", so it listens for "richie" - which
sounds the same. It is also restricted to ONLY these two phrases (anything else is
heard as "[unk]"), which makes it far more accurate than open-ended dictation.

The Reachy Mini daemon must be running. Stop with Ctrl+C.
"""
import json
import sys
import time

import numpy as np
import vosk
from reachy_mini import ReachyMini

from voice import GRAMMAR, MODEL_DIR, SAMPLE_RATE, phrase_to_command, to_vosk_bytes


def main():
    vosk.SetLogLevel(-1)
    recognizer = vosk.KaldiRecognizer(vosk.Model(MODEL_DIR), SAMPLE_RATE, json.dumps(GRAMMAR))

    with ReachyMini(media_backend="default") as mini:
        mini.media.start_recording()
        print(f'Listening. Say  "Reachy, secure my room"  or  "Reachy, I am here".  (Ctrl+C to stop)\n')
        start = time.time()
        captured = 0
        last_report = start
        level_acc = []
        try:
            while True:
                chunk = mini.media.get_audio_sample()
                if chunk is None or len(chunk) == 0:
                    time.sleep(0.005)
                    continue
                captured += len(chunk)
                level_acc.append(float(np.sqrt(np.mean(chunk ** 2))))

                if recognizer.AcceptWaveform(to_vosk_bytes(chunk)):
                    heard = json.loads(recognizer.Result()).get("text", "").strip()
                    command = phrase_to_command(heard)
                    if command == "arm":
                        print(f'  >>> ARM      recognizer said: "{heard}"')
                    elif command == "disarm":
                        print(f'  >>> DISARM   recognizer said: "{heard}"')
                    elif heard:
                        # Shown so you can see what it ACTUALLY hears when a phrase doesn't work.
                        print(f'  (no command)  recognizer said: "{heard}"')

                # Every 10s: is the mic alive, and are we getting all the audio?
                now = time.time()
                if now - last_report >= 10:
                    level = np.mean(level_acc) if level_acc else 0.0
                    print(f"[mic] level {level:.4f} "
                          f"{'(SILENT - check macOS microphone permission)' if level < 1e-5 else '(ok)'}"
                          f" | received {captured / SAMPLE_RATE:.1f}s of audio in {now - start:.1f}s")
                    last_report, level_acc = now, []
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            mini.media.stop_recording()


if __name__ == "__main__":
    sys.exit(main())
