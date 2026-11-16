"""One-time Telegram setup: finds YOUR chat id and sends a test message.

Before running this:
  1. In Telegram, open @BotFather, send /newbot, follow the prompts.
  2. Paste the token BotFather gives you into the .env file (TELEGRAM_BOT_TOKEN=...).
  3. Open a chat with your NEW bot and send it any message, e.g. "hi".
     (A bot cannot message you until you have messaged it first.)

Then run:  .venv/bin/python telegram_setup.py
"""
import os
import sys

import requests
from dotenv import load_dotenv, set_key

from alerts import ENV_PATH

load_dotenv(ENV_PATH)
token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
if not token:
    sys.exit("No token yet. Put your BotFather token in .env as TELEGRAM_BOT_TOKEN=...")

base = f"https://api.telegram.org/bot{token}"


def call(method, **data):
    try:
        r = requests.post(f"{base}/{method}", data=data, timeout=30)
    except Exception as exc:       # print the type only: the message could contain the token
        sys.exit(f"Could not reach Telegram ({type(exc).__name__}). Check your internet.")
    if not r.ok:
        sys.exit(f"Telegram rejected the request (HTTP {r.status_code}). "
                 f"{'The token looks wrong.' if r.status_code in (401, 404) else ''}")
    return r.json()["result"]


me = call("getMe")
print(f"Token OK - bot is @{me['username']}")

# Anyone on Telegram can message a public bot, so we must not blindly trust the
# newest message. Show who it is and make YOU confirm.
chats = {}
for update in call("getUpdates"):
    chat = (update.get("message") or {}).get("chat")
    if chat and chat.get("type") == "private":
        chats[chat["id"]] = chat           # later messages overwrite earlier ones
if not chats:
    sys.exit(f"No messages found. Open Telegram, message @{me['username']} (say 'hi'), "
             f"then run this again.")

chat = list(chats.values())[-1]
who = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) or "(no name)"
username = f" (@{chat['username']})" if chat.get("username") else ""
print(f"\nMost recent chat with the bot: {who}{username}")
if len(chats) > 1:
    print(f"WARNING: {len(chats)} different people have messaged this bot.")
if input("Is that you? Alerts will be sent to this chat. [y/N] ").strip().lower() != "y":
    sys.exit("Cancelled. Nothing saved.")

set_key(ENV_PATH, "TELEGRAM_CHAT_ID", str(chat["id"]))
os.chmod(ENV_PATH, 0o600)
call("sendMessage", chat_id=chat["id"],
     text="Reachy Guard is connected. You'll get alerts here.")
print("Saved. A test message was sent - check Telegram.")
