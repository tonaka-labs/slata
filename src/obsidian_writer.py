import os
import re
import shutil
from datetime import date
from pathlib import Path
from src.claude_cli import generate

VAULT_PROGRAMMING = Path(os.getenv(
    "OBSIDIAN_VAULT_PATH",
    str(Path.home() / "Documents" / "Obsidian" / "프로그래밍"),
))


def _safe_filename(title: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", title)[:100].strip()


def save_note(title: str, summary: str, url: str = "") -> str:
    """요약 노트는 주제 구분 없이 Daily/에 쌓고, 분기가 지나면 archive_past_quarters()가 Archives로 넘긴다."""
    target_dir = VAULT_PROGRAMMING / "Daily"
    target_dir.mkdir(parents=True, exist_ok=True)

    meta = f"date: {date.today().isoformat()}\n" + (f'source: "{url}"\n' if url else "")
    filepath = target_dir / (_safe_filename(title) + ".md")
    filepath.write_text(f"---\n{meta}---\n\n{summary}\n", encoding="utf-8")

    return f"Daily/{_safe_filename(title)}.md"


_QUARTERS = ["jan-mar", "apr-jun", "jul-sep", "oct-dec"]

_KEEP_PROMPT = """아래는 유튜브 개발 영상 요약 노트다. 보관 가치가 있으면 KEEP, 없으면 DROP 한 단어만 답해.

보관 기준: 게임 개발(웹/Three.js/iOS), Claude Code·에이전트·스킬·MCP 활용법, Cloudflare, React/TypeScript/Swift, 개발 워크플로·도구처럼 실제 프로젝트에 쓸 수 있는 내용.
버릴 기준: 모델 출시 소식·벤치마크 경쟁, 기업·인물 가십과 업계 드라마, 해킹·코인 사건 뉴스, AI 영상/음악 생성 리뷰, 근거 없는 의견 토로, 요약 실패.

제목: {title}
내용: {body}

답:"""


def _note_date(path: Path) -> date:
    m = re.search(r"^date:\s*(\d{4}-\d{2}-\d{2})", path.read_text(encoding="utf-8")[:300], re.M)
    return date.fromisoformat(m.group(1)) if m else date.fromtimestamp(path.stat().st_birthtime)


def archive_past_quarters() -> tuple[int, int]:
    """지난 분기의 Daily 노트를 Archives/<년>/<분기>로 옮기고, 가치 없는 노트는 볼트 .trash로 보낸다."""
    daily = VAULT_PROGRAMMING / "Daily"
    if not daily.exists():
        return 0, 0
    today = date.today()
    current = (today.year, (today.month - 1) // 3)
    trash = VAULT_PROGRAMMING.parent / ".trash" / f"{today.isoformat()} 스크랩 정리"
    kept, dropped = 0, []
    for note in sorted(daily.glob("*.md")):
        d = _note_date(note)
        q = (d.year, (d.month - 1) // 3)
        if q >= current:
            continue
        body = re.sub(r"^---.*?---\s*", "", note.read_text(encoding="utf-8"), flags=re.S)[:1500]
        try:
            verdict = generate(_KEEP_PROMPT.format(title=note.stem, body=body), model="haiku", timeout=120)
        except Exception:
            verdict = "KEEP"  # 판정 실패 시 지우지 않는다
        if "DROP" in verdict.upper():
            dest = trash
            dropped.append(f"{q[0]}/{_QUARTERS[q[1]]} · {note.stem}")
        else:
            dest = VAULT_PROGRAMMING / "Archives" / str(q[0]) / _QUARTERS[q[1]]
            kept += 1
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / note.name
        if target.exists():
            target = dest / f"{note.stem} ({d.isoformat()}).md"
        shutil.move(note, target)
    if kept or dropped:
        log = VAULT_PROGRAMMING / "Archives" / "_정리 로그.md"
        with log.open("a", encoding="utf-8") as f:
            f.write(f"\n## {today.isoformat()} 분기 롤오버\n\n- Archives: {kept}개\n- 삭제: {len(dropped)}개 → vault `.trash/{trash.name}/`\n")
            f.writelines(f"- {line}\n" for line in dropped)
    return kept, len(dropped)
