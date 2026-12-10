import re
import requests
import os
from youtube_transcript_api import YouTubeTranscriptApi
from src.fetcher import _get_transcript, _transcribe_audio
from src.summarizer import summarize_video
from src.intake import process, absorb

YOUTUBE_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([a-zA-Z0-9_-]{11})"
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
    r = process(title=title, summary=summary, url=url)
    absorb(r["items"])
    parts = []
    if r["items"]:
        parts.append(f"Claude 흡수 {len(r['items'])}건")
    if r["note"]:
        parts.append(f"옵시디언 `{r['note']}`")
    _reply(chat_id, "완료: " + (" · ".join(parts) if parts else "쓸 정보가 없어 폐기"))
