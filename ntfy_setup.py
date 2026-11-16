"""One-time ntfy setup: creates a private random topic and sends a test alert.

On the public ntfy.sh server, ANYONE who knows your topic name can read your
alerts and send fake ones. So we generate a long random name that can't be
guessed, and store it in .env (readable only by you). Don't share or screenshot it.

Then run:  .venv/bin/python ntfy_setup.py
"""
import os
import secrets
import sys

import requests
from dotenv import load_dotenv, set_key

from alerts import ENV_PATH

load_dotenv(ENV_PATH)
server = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
topic = os.getenv("NTFY_TOPIC", "").strip()

if topic:
    print("A topic is already configured - reusing it.")
else:
    topic = "reachy-guard-" + secrets.token_urlsafe(18)   # ~144 bits of randomness
    set_key(ENV_PATH, "NTFY_TOPIC", topic)
    os.chmod(ENV_PATH, 0o600)
    print("Created a new private topic and saved it to .env.")

print(f"""
On your phone:
  1. Install the free 'ntfy' app (iOS App Store / Google Play).
  2. Tap '+' (Subscribe to topic).
  3. Server: {server}   (the default is fine)
  4. Topic name (copy it exactly):

        {topic}

Press Enter here once you've subscribed, and I'll send a test alert.""")
input()

try:
    r = requests.post(f"{server}/{topic}", timeout=15,
                      data="Reachy Guard is connected. Alerts will appear here.".encode(),
                      headers={"Title": "Reachy Guard", "Tags": "white_check_mark"})
except Exception as exc:
    sys.exit(f"Could not reach the ntfy server ({type(exc).__name__}). Check your internet.")
print("Test sent - check your phone." if r.ok else f"Server rejected it (HTTP {r.status_code}).")
