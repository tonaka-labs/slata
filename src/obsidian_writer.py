import os
import re
from pathlib import Path
from src.claude_cli import generate

VAULT_PROGRAMMING = Path(os.getenv(
    "OBSIDIAN_VAULT_PATH",
    str(Path.home() / "Documents" / "Obsidian" / "프로그래밍"),
))


def _detect_topic(title: str, summary: str, folders: list) -> str:
    """폴더 분류. haiku — 짧은 분류 작업."""
    folder_list = ", ".join(folders)
    prompt = f"""다음 콘텐츠가 아래 폴더 중 어디에 해당하는지 폴더명만 답해줘.
없으면 적절한 새 폴더명(영문 또는 한글)을 짧게 제안해줘. 폴더명 외에 다른 말은 하지 마.

기존 폴더: {folder_list}
제목: {title}
내용 요약: {summary[:500]}

폴더명:"""

    try:
        topic = generate(prompt, model="haiku", timeout=120).strip("*").strip()
        return re.split(r"[\n,]", topic)[0].strip()
    except Exception:
        return "미분류"


def _safe_filename(title: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", title)[:100].strip()


def save_note(title: str, summary: str, url: str = "", folder: str = "") -> str:
    if folder:
        topic = folder
    else:
        folders = [p.name for p in VAULT_PROGRAMMING.iterdir() if p.is_dir()]
        topic = _detect_topic(title, summary, folders)

    target_dir = VAULT_PROGRAMMING / topic
    target_dir.mkdir(parents=True, exist_ok=True)

    frontmatter = f'---\nsource: "{url}"\n---\n\n' if url else ""
    filepath = target_dir / (_safe_filename(title) + ".md")
    filepath.write_text(frontmatter + summary + "\n", encoding="utf-8")

    return f"{topic}/{_safe_filename(title)}.md"
