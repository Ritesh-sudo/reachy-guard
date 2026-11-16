"""Shared alert tools: save a video clip, send a notification."""
import glob
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

import cv2
import requests
from dotenv import load_dotenv


def save_clip(frames_with_times, path):
    """Write frames to an mp4. Uses the real elapsed time to pick the fps,
    so the clip plays at true speed even if processing was slower than the camera."""
    if len(frames_with_times) < 2:
        return False
    # A full disk could break the robot's own software, so refuse to fill it.
    try:
        free_mb = shutil.disk_usage(os.path.dirname(os.path.abspath(path))).free / 1024 ** 2
        if free_mb < _env_float("CLIP_MIN_FREE_MB", 500):
            print(f"    NOT saving clip: only {free_mb:.0f} MB of disk space free.")
            return False
    except OSError:
        pass
    duration = frames_with_times[-1][0] - frames_with_times[0][0]
    fps = max(len(frames_with_times) / max(duration, 0.001), 1.0)
    h, w = frames_with_times[0][1].shape[:2]
    # H.264 ("avc1") plays inline in Telegram and is much smaller; mp4v is the fallback.
    for codec in ("avc1", "mp4v"):
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*codec), fps, (w, h))
        if writer.isOpened():
            break
    for _, frame in frames_with_times:
        writer.write(frame)
    writer.release()
    return os.path.exists(path)


# ---------------------------------------------------------------------------
# Where clips live, and how long they are kept. Settings (all optional) in .env:
#   CLIP_DIR=/path/to/folder     default: ./alerts
#   CLIP_RETENTION_DAYS=14       clips older than this are deleted
#   CLIP_MAX_GB=1                if the folder is bigger, the OLDEST clips go first
#                                (small default: the robot has only 16 GB, shared with its OS)
#   CLIP_MIN_FREE_MB=500         never write a clip if the disk has less free space
# ---------------------------------------------------------------------------
CLIP_PATTERN = "unknown_*.mp4"


def _env_float(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


def clip_dir():
    return os.path.expanduser(os.getenv("CLIP_DIR", "alerts"))


def purge_old_clips(directory, max_age_days=None, max_total_gb=None):
    """Delete expired clips, then the oldest ones if the folder is over its size cap.

    Safety: only plain files named unknown_*.mp4 directly inside `directory` are
    ever considered. Subfolders, symlinks and every other file are left alone, so a
    wrong CLIP_DIR cannot make this delete unrelated data. Returns how many were deleted.
    """
    max_age_days = _env_float("CLIP_RETENTION_DAYS", 14) if max_age_days is None else max_age_days
    max_total_gb = _env_float("CLIP_MAX_GB", 1) if max_total_gb is None else max_total_gb

    clips = [f for f in glob.glob(os.path.join(directory, CLIP_PATTERN))
             if os.path.isfile(f) and not os.path.islink(f)]
    clips.sort(key=os.path.getmtime)                    # oldest first
    now, deleted = time.time(), 0

    for f in list(clips):
        if now - os.path.getmtime(f) > max_age_days * 86400:
            os.remove(f)
            clips.remove(f)
            deleted += 1

    cap = max_total_gb * 1024 ** 3
    while clips and sum(os.path.getsize(f) for f in clips) > cap:
        os.remove(clips.pop(0))
        deleted += 1
    return deleted


# ---------------------------------------------------------------------------
# Telegram. The token and chat id live in .env (never in code, never printed).
# ---------------------------------------------------------------------------
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(ENV_PATH)
TELEGRAM_TIMEOUT = 60       # seconds; uploading a clip on slow wifi can take a while


def telegram_configured():
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def _send_telegram(message, clip_path):
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    base = f"https://api.telegram.org/bot{token}"
    try:
        if clip_path and os.path.exists(clip_path):
            with open(clip_path, "rb") as video:
                r = requests.post(f"{base}/sendVideo", timeout=TELEGRAM_TIMEOUT,
                                  data={"chat_id": chat_id, "caption": message,
                                        "supports_streaming": "true"},
                                  files={"video": video})
        else:
            r = requests.post(f"{base}/sendMessage", timeout=TELEGRAM_TIMEOUT,
                              data={"chat_id": chat_id, "text": message})
        if r.ok:
            print("    Telegram: sent.")
        else:
            print(f"    Telegram: FAILED (HTTP {r.status_code}).")
    except Exception as exc:
        # Print only the exception type: requests errors can contain the URL,
        # and the URL contains the bot token.
        print(f"    Telegram: FAILED ({type(exc).__name__}).")


# ---------------------------------------------------------------------------
# ntfy: push notifications to your phone. TEXT ONLY - the video never leaves
# this computer. On the public ntfy.sh server the topic name is the only secret.
# ---------------------------------------------------------------------------
NTFY_TIMEOUT = 15


def ntfy_configured():
    return bool(os.getenv("NTFY_TOPIC"))


def push(message, priority="default", tags="information_source"):
    """Send a text-only status message to your phone (arm/disarm notices etc.)."""
    if ntfy_configured():
        threading.Thread(target=_send_ntfy, args=(message, priority, tags)).start()


def _send_ntfy(message, priority="high", tags="warning"):
    server = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    headers = {"Title": "Reachy Guard", "Priority": priority, "Tags": tags}
    if os.getenv("NTFY_TOKEN"):              # only needed for a private/self-hosted server
        headers["Authorization"] = f"Bearer {os.getenv('NTFY_TOKEN')}"
    try:
        r = requests.post(f"{server}/{os.getenv('NTFY_TOPIC')}", data=message.encode("utf-8"),
                          headers=headers, timeout=NTFY_TIMEOUT)
        print("    ntfy: sent." if r.ok else f"    ntfy: FAILED (HTTP {r.status_code}).")
    except Exception as exc:                 # type only: the URL contains the secret topic
        print(f"    ntfy: FAILED ({type(exc).__name__}).")


def notify(message, clip_path):
    """Send the alert: terminal + macOS notification + ntfy (text only).
    Telegram (which uploads the VIDEO) is used only if you set it up yourself."""
    clip_name = os.path.basename(clip_path) if clip_path else "no clip"
    print(f"\n*** ALERT: {message}\n    clip: {clip_path}\n")
    # The pop-up is macOS-only. On the robot (Linux) there is no screen to show it on,
    # and the phone alert below is what matters.
    if sys.platform == "darwin" and shutil.which("osascript"):
        try:
            # Passing arguments as a list (not a shell string) keeps odd characters safe.
            subprocess.run(["osascript", "-e",
                            f'display notification "{message}" with title "Reachy Guard" '
                            f'sound name "Sosumi"'], check=False, timeout=5)
        except Exception as exc:
            print(f"    (desktop notification failed: {type(exc).__name__})")
    if ntfy_configured():
        text = f"{message} at {datetime.now().strftime('%H:%M:%S')}. Clip saved on the guard computer: {clip_name}"
        threading.Thread(target=_send_ntfy, args=(text,)).start()
    else:
        print("    (ntfy not configured - run ntfy_setup.py)")
    if telegram_configured():
        threading.Thread(target=_send_telegram, args=(message, clip_path)).start()


class AlertGate:
    """Decides WHEN an alert fires. States:

        WATCHING  -> (unknown seen N frames in a row, nobody allowed around) -> RECORDING
        RECORDING -> (post-roll over)  -> event "finished", then COOLDOWN
        RECORDING -> (allowed person appears) -> alert CANCELLED, back to WATCHING
        COOLDOWN  -> WATCHING after a quiet period
        PAUSED    : shown instead of WATCHING while an allowed person is in the room

    An allowed person counts as "present" for owner_grace seconds after they were
    last seen, so turning your back or stepping out of frame for a moment does not
    arm the alarm.
    """

    def __init__(self, confirm_frames=8, post_roll=8.0, cooldown=30.0, owner_grace=15.0):
        self.confirm_frames = confirm_frames
        self.post_roll = post_roll
        self.cooldown = cooldown
        self.owner_grace = owner_grace
        self.label = "WATCHING"
        self.streak = 0
        self.recording = None
        self.record_until = 0.0
        self.cooldown_until = 0.0
        self.owner_last_seen = -1e9

    def update(self, now, frame, saw_unknown, owner_here, pre_roll):
        """Call once per frame. Returns None, ("started", None), ("cancelled", None)
        or ("finished", frames_with_times)."""
        if owner_here:
            self.owner_last_seen = now
        owner_present = now - self.owner_last_seen < self.owner_grace

        if self.recording is not None:
            if owner_present:                       # you showed up: no alert
                self.recording, self.streak = None, 0
                self.label = "PAUSED (owner here)"
                return ("cancelled", None)
            self.recording.append((now, frame.copy()))
            self.label = "RECORDING"
            if now >= self.record_until:
                frames, self.recording, self.streak = self.recording, None, 0
                self.cooldown_until = now + self.cooldown
                return ("finished", frames)
            return None

        if now < self.cooldown_until:
            self.label = f"COOLDOWN {int(self.cooldown_until - now)}s"
            return None

        if owner_present:
            self.streak = 0                         # don't build up a streak while you're here
            self.label = "PAUSED (owner here)"
            return None

        self.label = "WATCHING"
        self.streak = self.streak + 1 if saw_unknown else 0
        if self.streak >= self.confirm_frames:
            self.recording = list(pre_roll)
            self.record_until = now + self.post_roll
            return ("started", None)
        return None
