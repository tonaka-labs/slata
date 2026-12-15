import feedparser
import requests
import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from bs4 import BeautifulSoup
from youtube_transcript_api import YouTubeTranscriptApi


CACHE_DIR = Path(__file__).parent.parent / "data" / "cache"
CACHE_FILE = CACHE_DIR / "seen_videos.json"


def _load_cache() -> set:
    if CACHE_FILE.exists():
        return set(json.loads(CACHE_FILE.read_text()))
    return set()


def _save_cache(seen: set):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(list(seen)))


def fetch_youtube(channels: list, lookback_hours: int, transcript_languages: list, whisper_model: str = "medium") -> list:
    seen = _load_cache()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    results = []

    for ch in channels:
        if not ch.get("id"):
            continue
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['id']}"
        try:
            feed = feedparser.parse(url)
        except Exception:
            continue

        for entry in feed.entries:
            video_id = entry.get("yt_videoid", "")
            if not video_id or video_id in seen:
                continue

            published = entry.get("published_parsed")
            if published:
                pub_dt = datetime(*published[:6], tzinfo=timezone.utc)
                if pub_dt < cutoff:
                    continue

            transcript_text = _get_transcript(video_id, transcript_languages, whisper_model)
            if not transcript_text:
                continue

            seen.add(video_id)
            results.append({
                "type": "youtube",
                "channel": ch["name"],
                "folder": ch.get("folder", ""),
                "title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "transcript": transcript_text,
            })

    _save_cache(seen)
    return results


def _get_transcript(video_id: str, languages: list, whisper_model: str = "medium") -> str:
    try:
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id, languages=languages)
        return " ".join(t.text for t in transcript)
    except Exception:
        pass
    try:
        return _transcribe_audio(video_id, whisper_model)
    except Exception:
        return ""


def _transcribe_audio(video_id: str, whisper_model: str) -> str:
    import yt_dlp

    url = f"https://www.youtube.com/watch?v={video_id}"

    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception:
            return ""
        if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
            return ""

    return transcribe_url(url, whisper_model)[0]


def transcribe_url(url: str, whisper_model: str) -> tuple[str, dict]:
    """yt-dlp 가 받을 수 있는 영상 URL(유튜브·인스타 릴스 등)의 음성을 받아 받아쓴다.

    (받아쓴 텍스트, yt-dlp 메타데이터)를 돌려준다. 인스타는 요청을 자주 막으니
    메타데이터(캡션 등)도 이 한 번의 요청에서 같이 얻는다.
    """
    import yt_dlp
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as tmpdir:
        opts = {
            "format": "bestaudio/best",
            "outtmpl": f"{tmpdir}/audio.%(ext)s",
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
            "quiet": True,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)

        audio_path = next(Path(tmpdir).glob("audio.*"), None)
        if not audio_path:
            raise RuntimeError("오디오 다운로드 실패")

        model = WhisperModel(whisper_model, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(audio_path))
        return " ".join(seg.text for seg in segments), info


def fetch_github_trending() -> list:
    try:
        res = requests.get("https://github.com/trending", timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        results = []
        for repo in soup.select("article.Box-row")[:5]:
            name_el = repo.select_one("h2 a")
            desc_el = repo.select_one("p")
            if not name_el:
                continue
            name = name_el.get_text(strip=True).replace("\n", "").replace(" ", "")
            results.append({
                "type": "github",
                "name": name,
                "description": desc_el.get_text(strip=True) if desc_el else "",
                "url": f"https://github.com{name_el['href']}",
            })
        return results
    except Exception:
        return []


def _fetch_article_text(url: str, max_chars: int = 4000) -> str:
    try:
        res = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()
        return " ".join(soup.get_text(separator=" ").split())[:max_chars]
    except Exception:
        return ""


def fetch_hacker_news(limit: int = 5) -> list:
    try:
        res = requests.get(
            f"https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage={limit}",
            timeout=10,
        )
        results = []
        for h in res.json().get("hits", []):
            url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
            results.append({
                "type": "hn",
                "title": h.get("title", ""),
                "url": url,
                "points": h.get("points", 0),
                "content": _fetch_article_text(url),
            })
        return results
    except Exception:
        return []
