#!/usr/bin/env python3
import os
import subprocess
import sys
import yaml
import logging
import logging.handlers
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from src.fetcher import fetch_youtube, fetch_github_trending, fetch_hacker_news
from src.summarizer import summarize_video, summarize_github, summarize_hn
from src.obsidian_writer import save_note, archive_past_quarters
from src.intake import process, absorb
from src.notifier import send

LOG_DIR = Path(__file__).parent / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
_handler = logging.handlers.TimedRotatingFileHandler(
    LOG_DIR / "daily-digest.log", when="midnight", backupCount=7, encoding="utf-8"
)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_handler])


BOT_LAUNCHD_LABEL = "com.tonaka.slata-bot"


def update_yt_dlp():
    """yt-dlp 를 최신으로 올리고, 버전이 바뀌면 봇을 다시 띄운다.

    인스타·유튜브는 막는 방식을 자주 바꿔서 yt-dlp 가 낡으면 릴스 받기가 먼저 깨진다(#4).
    봇은 상주 프로세스라 이미 불러온 yt-dlp 를 계속 쓰므로, 새 버전을 쓰려면 재시작이 필요하다.
    """
    def version():
        r = subprocess.run([sys.executable, "-c", "import yt_dlp;print(yt_dlp.version.__version__)"],
                           capture_output=True, text=True)
        return r.stdout.strip()

    try:
        before = version()
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp"],
                       check=True, capture_output=True, timeout=180)
        after = version()
        if after and after != before:
            logging.info(f"yt-dlp {before} → {after}, 봇 재시작")
            subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{BOT_LAUNCHD_LABEL}"],
                           capture_output=True, timeout=30)
    except Exception as e:
        logging.warning(f"yt-dlp 업데이트 실패: {e}")


def main():
    config_path = Path(__file__).parent / "config.yaml"
    config = yaml.safe_load(config_path.read_text())

    digest = config["digest"]
    today = datetime.now().strftime("%Y-%m-%d")

    logging.info("Daily digest 시작")
    update_yt_dlp()

    kept, dropped = archive_past_quarters()
    if kept or dropped:
        logging.info(f"분기 롤오버: Archives {kept}개, 삭제 {dropped}개")

    videos = fetch_youtube(
        channels=config["youtube_channels"],
        lookback_hours=digest["lookback_hours"],
        transcript_languages=digest["transcript_languages"],
        whisper_model=digest.get("whisper_model", "medium"),
    )
    logging.info(f"유튜브 영상 {len(videos)}개 수집")

    github_items = fetch_github_trending() if config["sources"]["github_trending"] else []
    hn_items = fetch_hacker_news(config["sources"]["hn_limit"]) if config["sources"]["hacker_news"] else []

    if not videos and not github_items and not hn_items:
        logging.info("수집된 콘텐츠 없음, 생략")
        return

    saved = []
    results = []

    for v in videos:
        try:
            summary = summarize_video(v["transcript"])
            r = process(title=v["title"], summary=summary, url=v["url"])
            results.append(r)
            if r["note"]:
                saved.append(r["note"])
            logging.info(f"분류: {v['title']} → 흡수 {len(r['items'])}, 노트 {r['note']}, 폐기 {bool(r['dropped'])}")
        except Exception as e:
            logging.error(f"영상 처리 실패 '{v['title']}': {e}")

    absorbed = absorb([i for r in results for i in r["items"]])

    if github_items:
        summary = summarize_github(github_items)
        path = save_note(title=f"GitHub Trending {today}", summary=summary)
        saved.append(path)

    if hn_items:
        summary = summarize_hn(hn_items)
        path = save_note(title=f"Hacker News {today}", summary=summary)
        saved.append(path)

    dropped = sum(1 for r in results if r["dropped"])
    lines = [
        f"*Slata Daily Digest — {datetime.now().strftime('%Y.%m.%d')}*",
        f"영상 {len(results)}개 · Claude 흡수 {absorbed}건 · 옵시디언 {len(saved)}개 · 폐기 {dropped}개",
        *[f"• `{p}`" for p in saved],
    ]
    send("\n".join(lines))
    logging.info("전송 완료")


if __name__ == "__main__":
    main()
