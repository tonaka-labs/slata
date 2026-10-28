#!/usr/bin/env python3
import os
import time
import yaml
import logging
import logging.handlers
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from src.bot_handler import handle_message

LOG_DIR = Path(__file__).parent / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
_handler = logging.handlers.TimedRotatingFileHandler(
    LOG_DIR / "bot.log", when="midnight", backupCount=7, encoding="utf-8"
)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_handler])

config = yaml.safe_load((Path(__file__).parent / "config.yaml").read_text())


def poll():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    base_url = f"https://api.telegram.org/bot{token}"
    offset = None

    logging.info("Slata 봇 시작")

    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message"]}
            if offset:
                params["offset"] = offset

            res = requests.get(f"{base_url}/getUpdates", params=params, timeout=35)
            updates = res.json().get("result", [])

            for update in updates:
                offset = update["update_id"] + 1
                message = update.get("message")
                if message:
                    handle_message(message, config)

        except Exception as e:
            logging.error(f"폴링 오류: {e}")
            time.sleep(5)


if __name__ == "__main__":
    poll()
