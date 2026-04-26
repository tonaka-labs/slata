import os
import re
from pathlib import Path
from src.summarizer import _client, _model

_default_vault = Path.home() / "Documents" / "Obsidian" / "프로그래밍"
VAULT_PROGRAMMING = Path(os.getenv("OBSIDIAN_VAULT_PATH", str(_default_vault)))


def _existing_folders() -> list[str]:
    return [p.name for p in VAULT_PROGRAMMING.iterdir() if p.is_dir()]


def _detect_topic(title: str, summary: str, folders: list[str]) -> str:
    folder_list = ", ".join(folders)
    prompt = f"""다음 콘텐츠가 아래 폴더 중 어디에 해당하는지 폴더명만 답해줘.
없으면 적절한 새 폴더명(영문 또는 한글)을 짧게 제안해줘. 폴더명 외에 다른 말은 하지 마.

기존 폴더: {folder_list}

제목: {title}
내용 요약: {summary[:500]}

폴더명:"""
    try:
        res = _client().generate(model=_model(), prompt=prompt)
        topic = res["response"].strip().strip("*").strip()
        topic = re.split(r"[\n,]", topic)[0].strip()
        return topic
    except Exception:
        return "미분류"


def _safe_filename(title: str) -> str:
    title = re.sub(r'[\\/*?:"<>|]', "", title)
    return title[:100].strip()


def save_note(title: str, summary: str, url: str = "") -> str:
    folders = _existing_folders()
    topic = _detect_topic(title, summary, folders)

    target_dir = VAULT_PROGRAMMING / topic
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = _safe_filename(title) + ".md"
    filepath = target_dir / filename

    filepath.write_text(summary + "\n", encoding="utf-8")
    return f"{topic}/{filename}"
