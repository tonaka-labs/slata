#!/usr/bin/env python3
import os
import yaml
import logging
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from src.fetcher import fetch_youtube, fetch_github_trending, fetch_hacker_news
from src.summarizer import summarize_video, summarize_github, summarize_hn
from src.obsidian_writer import save_note
from src.notifier import send

LOG_DIR = Path(__file__).parent / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=LOG_DIR / "daily-digest.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def main():
    config_path = Path(__file__).parent / "config.yaml"
    config = yaml.safe_load(config_path.read_text())

    logging.info("Daily digest 시작")

    videos = fetch_youtube(
        channels=config["youtube_channels"],
        lookback_hours=config["digest"]["lookback_hours"],
        transcript_languages=config["digest"]["transcript_languages"],
    )
    logging.info(f"유튜브 영상 {len(videos)}개 수집")

    github_items = fetch_github_trending() if config["sources"]["github_trending"] else []
    hn_items = fetch_hacker_news(config["sources"]["hn_limit"]) if config["sources"]["hacker_news"] else []

    if not videos and not github_items and not hn_items:
        logging.info("수집된 콘텐츠 없음, 생략")
        return

    saved = []

    for v in videos:
        summary = summarize_video(v["title"], v["channel"], v["transcript"])
        path = save_note(title=v["title"], summary=summary, url=v["url"])
        saved.append(path)
        logging.info(f"저장: {path}")

    if github_items:
        summary = summarize_github(github_items)
        today = datetime.now().strftime("%Y-%m-%d")
        path = save_note(title=f"GitHub Trending {today}", summary=summary)
        saved.append(path)

    if hn_items:
        summary = summarize_hn(hn_items)
        today = datetime.now().strftime("%Y-%m-%d")
        path = save_note(title=f"Hacker News {today}", summary=summary)
        saved.append(path)

    today = datetime.now().strftime("%Y.%m.%d")
    lines = [f"*Slata Daily Digest — {today}*", f"노트 {len(saved)}개 저장 완료"]
    for p in saved:
        lines.append(f"• `{p}`")
    send("\n".join(lines))
    logging.info("전송 완료")


if __name__ == "__main__":
    main()
