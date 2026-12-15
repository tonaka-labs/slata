import re
import requests
import os
from youtube_transcript_api import YouTubeTranscriptApi
from src.fetcher import _get_transcript, _transcribe_audio, transcribe_url
from src.summarizer import summarize_video
from src.intake import process, absorb

YOUTUBE_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([a-zA-Z0-9_-]{11})"
)


INSTAGRAM_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?instagram\.com/(?:reel|reels|p)/([A-Za-z0-9_-]+)"
)


def extract_video_id(text: str):
    match = YOUTUBE_PATTERN.search(text)
    return match.group(1) if match else None


def _fetch_video_title(video_id: str) -> str:
    try:
        res = requests.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=5,
        )
        return res.json().get("title", video_id)
    except Exception:
        return video_id


def _fetch_chapters(video_id: str) -> list:
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
            info = ydl.extract_info(f"https://youtu.be/{video_id}", download=False)
            return info.get("chapters") or []
    except Exception:
        return []


def _split_by_chapters(segments, chapters: list) -> list:
    return [
        {
            "title": ch["title"],
            "transcript": " ".join(
                seg.text for seg in segments
                if ch["start_time"] <= seg.start < ch["end_time"]
            ),
        }
        for ch in chapters
    ]


def _reply(chat_id: str, text: str):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            timeout=10,
        )
    except Exception:
        pass


def handle_message(message: dict, config: dict):
    chat_id = message["chat"]["id"]
    text = message.get("text", "")

    video_id = extract_video_id(text)
    if not video_id:
        reel = INSTAGRAM_PATTERN.search(text)
        if reel:
            _handle_instagram(chat_id, reel.group(1), config)
        return

    _reply(chat_id, "링크 수신")

    languages = config["digest"]["transcript_languages"]
    whisper_model = config["digest"].get("whisper_model", "medium")

    segments = None
    try:
        api = YouTubeTranscriptApi()
        segments = list(api.fetch(video_id, languages=languages))
        transcript = " ".join(t.text for t in segments)
    except Exception:
        _reply(chat_id, "자막 없음, 오디오 분석 중...")
        try:
            transcript = _transcribe_audio(video_id, whisper_model)
        except Exception as e:
            _reply(chat_id, f"오디오 분석 실패: `{e}`")
            return

    if not transcript:
        _reply(chat_id, "내용을 가져올 수 없는 영상입니다.")
        return

    title = _fetch_video_title(video_id)
    url = f"https://youtu.be/{video_id}"

    chapters = _split_by_chapters(segments, _fetch_chapters(video_id)) if segments else []
    if chapters:
        _reply(chat_id, f"챕터 {len(chapters)}개 감지 — 분석 중...")
    else:
        _reply(chat_id, "분석/요약 중...")

    summary = summarize_video(transcript=transcript, chapters=chapters or None)
    _finish(chat_id, title, summary, url)


def _handle_instagram(chat_id: str, shortcode: str, config: dict):
    url = f"https://www.instagram.com/reel/{shortcode}/"
    _reply(chat_id, "릴스 수신, 오디오 분석 중...")

    try:
        transcript, info = transcribe_url(url, config["digest"].get("whisper_model", "medium"))
    except Exception as e:
        # 인스타가 막으면 yt-dlp 가 낡았을 가능성이 크다(이슈 #4).
        _reply(chat_id, f"릴스를 가져오지 못했습니다: `{str(e)[:300]}`")
        return

    caption = (info.get("description") or "").strip()
    if not transcript.strip() and not caption:
        _reply(chat_id, "내용을 가져올 수 없는 릴스입니다.")
        return

    first_line = next((line.strip() for line in caption.splitlines() if line.strip()), "")
    title = first_line[:60] or info.get("title") or shortcode

    _reply(chat_id, "분석/요약 중...")
    summary = summarize_video(transcript=transcript, caption=caption or None)
    _finish(chat_id, title, summary, url)


def _finish(chat_id: str, title: str, summary: str, url: str):
    r = process(title=title, summary=summary, url=url)
    absorb(r["items"])
    parts = []
    if r["items"]:
        parts.append(f"Claude 흡수 {len(r['items'])}건")
    if r["note"]:
        parts.append(f"옵시디언 `{r['note']}`")
    _reply(chat_id, "완료: " + (" · ".join(parts) if parts else "쓸 정보가 없어 폐기"))
