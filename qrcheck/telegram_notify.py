import requests
from django.conf import settings


def telegram_notify(message):

    token = settings.TELEGRAM_BOT_TOKEN
    chat_id = settings.TELEGRAM_MAIN_STAFF_CHAT_ID

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    payload = {
        'chat_id': chat_id,
        'text': message,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=10
        )

        response.raise_for_status()

        return response.json()

    except requests.RequestException as e:
        print(f"Telegram notification error: {e}")
        return None