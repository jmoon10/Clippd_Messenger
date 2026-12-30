import os
import requests
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
MESSAGE = None

def send_message(message):
    MESSAGE = f"UPDATE: \n{message}"
    if not BOT_TOKEN or not CHAT_ID:
        raise ValueError("Missing BOT_TOKEN or CHAT_ID in .env file")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": MESSAGE
    }

    # response = requests.post(url, json=payload)
    print("Response Sent!")

from my_teams import get_teams
def create_message():
    message_list = []
    teams = get_teams()

    for team in teams:
        message_list.append(f"{team['name']} is now rank {team['ranking']}!")

    return "\n".join(message_list)
    

def send_update():
    message = create_message()
    return send_message(message)