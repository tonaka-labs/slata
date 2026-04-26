import re
import requests
import os
from src.fetcher import _get_transcript, _transcribe_audio
from src.summarizer import summarize_video, generate_note_title
from src.obsidian_writer import save_note

YOUTUBE_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([a-zA-Z0-9_-]{11})"
)


def extract_video_id(text: str):
    match = YOUTUBE_PATTERN.search(text)
    return match.group(1) if match else None


def fetch_video_title(video_id: str) -> str:
    try:
        res = requests.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=5,
        )
        return res.json().get("title", video_id)
    except Exception:
        return video_id


def reply(chat_id: str, text: str):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        timeout=10,
    )


def handle_message(message: dict, config: dict):
    chat_id = message["chat"]["id"]
    text = message.get("text", "")

    video_id = extract_video_id(text)
    if not video_id:
        return

    reply(chat_id, "링크 수신")

    languages = config["digest"]["transcript_languages"]
    whisper_model = config["digest"].get("whisper_model", "medium")
    ollama_model = config["digest"].get("ollama_model", "gemma4:26b")

    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=languages)
        transcript = " ".join(t.text for t in fetched)
    except Exception:
        reply(chat_id, "자막 없음, 오디오 분석 중...")
        try:
            transcript = _transcribe_audio(video_id, whisper_model)
        except Exception as e:
            reply(chat_id, f"오디오 분석 실패: `{e}`")
            return

    if not transcript:
        reply(chat_id, "내용을 가져올 수 없는 영상입니다.")
        return

    reply(chat_id, "분석/요약 중...")

    url = f"https://youtu.be/{video_id}"
    title = fetch_video_title(video_id)
    summary = summarize_video(title=title, channel="", transcript=transcript, model=ollama_model)
    note_title = generate_note_title(summary, model=ollama_model)
    saved_path = save_note(title=note_title, summary=summary, url=url)
    reply(chat_id, f"요약 완료: `{saved_path}`")
