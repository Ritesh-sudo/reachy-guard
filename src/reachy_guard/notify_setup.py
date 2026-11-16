"""Interactive phone-alert setup (ntfy / Telegram). Secrets go to a private settings file."""
import getpass
import os
import secrets
import sys

import requests
from dotenv import load_dotenv, set_key

from .paths import config_dir, env_path


def _prepare_env_file():
    config_dir().mkdir(parents=True, exist_ok=True)
    path = env_path()
    if not path.exists():
        path.touch(mode=0o600)
    os.chmod(path, 0o600)
    load_dotenv(path, override=True)
    return str(path)


def setup_ntfy():
    """Create a private random ntfy topic and send a test alert.

    On the public ntfy.sh server, ANYONE who knows your topic name can read your
    alerts and send fake ones, so we generate a long random name that can't be guessed.
    """
    path = _prepare_env_file()
    server = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    topic = os.getenv("NTFY_TOPIC", "").strip()
    if topic:
        print("A topic is already configured - reusing it.")
    else:
        topic = "reachy-guard-" + secrets.token_urlsafe(18)   # ~144 bits of randomness
        set_key(path, "NTFY_TOPIC", topic)
        print("Created a new private topic.")

    print(f"""
On your phone:
  1. Install the free 'ntfy' app (iOS App Store / Google Play).
  2. Tap '+' (Subscribe to topic).
  3. Server: {server}   (the default is fine)
  4. Topic name (copy it exactly, and don't share it):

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


def setup_telegram():
    """Store a Telegram bot token, find YOUR chat id, and send a test message.

    Before running: in Telegram open @BotFather, send /newbot, follow the prompts, then
    open a chat with your NEW bot and send it any message (a bot can't message you first).
    NOTE: Telegram alerts upload the video clip to Telegram's servers.
    """
    path = _prepare_env_file()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        token = getpass.getpass("Paste the token from @BotFather (input hidden): ").strip()
        if not token:
            sys.exit("No token given. Nothing saved.")
    base = f"https://api.telegram.org/bot{token}"

    def call(method, **data):
        try:
            r = requests.post(f"{base}/{method}", data=data, timeout=30)
        except Exception as exc:   # type only: the message could contain the token
            sys.exit(f"Could not reach Telegram ({type(exc).__name__}). Check your internet.")
        if not r.ok:
            sys.exit(f"Telegram rejected the request (HTTP {r.status_code}). "
                     f"{'The token looks wrong.' if r.status_code in (401, 404) else ''}")
        return r.json()["result"]

    me = call("getMe")
    print(f"Token OK - bot is @{me['username']}")

    # Anyone on Telegram can message a public bot, so don't blindly trust the newest
    # message: show who it is and make the user confirm.
    chats = {}
    for update in call("getUpdates"):
        chat = (update.get("message") or {}).get("chat")
        if chat and chat.get("type") == "private":
            chats[chat["id"]] = chat
    if not chats:
        sys.exit(f"No messages found. Message @{me['username']} (say 'hi') on Telegram, "
                 f"then run this again.")
    chat = list(chats.values())[-1]
    who = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) or "(no name)"
    username = f" (@{chat['username']})" if chat.get("username") else ""
    print(f"\nMost recent chat with the bot: {who}{username}")
    if len(chats) > 1:
        print(f"WARNING: {len(chats)} different people have messaged this bot.")
    if input("Is that you? Alerts (with video) will be sent to this chat. [y/N] ").strip().lower() != "y":
        sys.exit("Cancelled. Nothing saved.")

    set_key(path, "TELEGRAM_BOT_TOKEN", token)
    set_key(path, "TELEGRAM_CHAT_ID", str(chat["id"]))
    os.chmod(path, 0o600)
    call("sendMessage", chat_id=chat["id"], text="Reachy Guard is connected. You'll get alerts here.")
    print("Saved. A test message was sent - check Telegram.")
