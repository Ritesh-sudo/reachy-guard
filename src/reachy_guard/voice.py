"""Offline voice commands: listens to the robot's microphone in a background thread
and puts "arm" / "disarm" into a queue when it hears the exact phrases.

The recognizer doesn't know the word "Reachy", so it listens for "richie" (same
sound). It is restricted to just the two phrases - anything else is "[unk]".
"""
import json
import queue
import threading
import time

import numpy as np
import vosk

from .models import vosk_model

ARM_PHRASE = "richie secure my room"       # = "Reachy, secure my room"
DISARM_PHRASE = "richie i am here"         # = "Reachy, I am here"
SAMPLE_RATE = 16000
COMMAND_DEBOUNCE = 3.0                     # ignore repeats of a command within this many seconds


def to_vosk_bytes(chunk):
    """Robot audio is float32 stereo; Vosk wants 16-bit mono bytes."""
    mono = chunk.mean(axis=1) if chunk.ndim == 2 else chunk
    return (np.clip(mono, -1, 1) * 32767).astype(np.int16).tobytes()


# The recognizer often hears the wake word "Reachy" as "[unk]" (unknown) or a near
# miss, so we do NOT require it to be heard exactly. We require the command part
# at the END, preceded by 1-2 wake-ish words. A bare "secure my room" with nothing
# before it is ignored, which keeps random conversation from triggering commands.
WAKE_WORDS = {"richie", "ritchie", "reach", "[unk]"}
ARM_BODY = ("secure", "my", "room")
DISARM_BODY = ("i", "am", "here")

# Phrases the recognizer is allowed to output (all with a wake-word variant in front).
GRAMMAR = ([f"{w} {' '.join(body)}" for w in ("richie", "ritchie", "reach")
            for body in (ARM_BODY, DISARM_BODY)] + ["[unk]"])


def phrase_to_command(text):
    """'richie secure my room' / '[unk] secure my room' -> 'arm'; '... i am here' -> 'disarm'."""
    words = text.split()
    for body, command in ((ARM_BODY, "arm"), (DISARM_BODY, "disarm")):
        n = len(body)
        prefix = words[:-n]
        if (len(words) > n and tuple(words[-n:]) == body
                and 1 <= len(prefix) <= 2 and all(w in WAKE_WORDS for w in prefix)):
            return command
    return None


class VoiceListener(threading.Thread):
    """Background thread. Read commands from `.commands` (a queue.Queue)."""

    @staticmethod
    def preload():
        """Make sure the speech model is downloaded (call before opening the robot)."""
        vosk_model()

    def __init__(self, mini):
        super().__init__(daemon=True)
        vosk.SetLogLevel(-1)
        self.mini = mini
        self.commands = queue.Queue()
        # NOT named _stop: that would shadow a method inside threading.Thread
        self._stop_event = threading.Event()
        self._recognizer = vosk.KaldiRecognizer(
            vosk.Model(vosk_model()), SAMPLE_RATE,
            json.dumps(GRAMMAR))
        self.last_level = 0.0              # recent mic loudness, for diagnostics

    def run(self):
        self.mini.media.start_recording()
        last_cmd_at = 0.0
        try:
            while not self._stop_event.is_set():
                chunk = self.mini.media.get_audio_sample()
                if chunk is None or len(chunk) == 0:
                    time.sleep(0.005)
                    continue
                self.last_level = float(np.sqrt(np.mean(chunk ** 2)))
                if self._recognizer.AcceptWaveform(to_vosk_bytes(chunk)):
                    text = json.loads(self._recognizer.Result()).get("text", "").strip()
                    cmd = phrase_to_command(text)
                    now = time.time()
                    if cmd and now - last_cmd_at > COMMAND_DEBOUNCE:
                        last_cmd_at = now
                        self.commands.put(cmd)
        finally:
            try:
                self.mini.media.stop_recording()
            except Exception:
                pass

    def stop(self):
        self._stop_event.set()
        self.join(timeout=3)
