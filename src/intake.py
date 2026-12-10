"""요약 노트를 Claude 흡수 / 옵시디언 / 폐기로 나눈다.

옵시디언에 쌓기만 하면 읽히지 않고 낡는다. 그래서 요약마다 바로 분류해
Claude Code 가 쓸 정보는 메모리의 기술 레이더로, 사용자가 꼭 알아야 할 것만 옵시디언으로 보낸다.
분류 기준이 되는 사용자 프로필은 개인 정보라 레포 밖(INTAKE_PROFILE_PATH)에 둔다.
"""
import fcntl
import json
import logging
import os
import re
import shutil
from datetime import date, datetime
from pathlib import Path

from src.claude_cli import generate
from src.obsidian_writer import save_note, _safe_filename

_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = Path(os.getenv("INTAKE_PROFILE_PATH", _ROOT / "profile.md"))
RADAR_PATH = Path(os.getenv(
    "CLAUDE_RADAR_PATH",
    Path.home() / ".claude/projects/-Users-tonakacoder/memory/tech-radar.md",
))
DROP_DIR = _ROOT / "data" / "intake"
RADAR_BACKUP_DIR = _ROOT / "data" / "radar-backup"

_TRIAGE_PROMPT = """너는 한 개발자의 AI 비서(Claude Code)를 위한 정보 분류기다.
아래 요약을 읽고 두 가지를 판단해 JSON 한 줄로만 답해.

1. items: 비서가 이 사용자의 프로젝트나 자동화 작업에 **실제로 써먹을 구체 정보**.
   뽑을 것: 사용자 스택에 쓸 도구·라이브러리·기법·설정·함정, Claude Code/에이전트 활용법, 성능·보안 주의점.
   버릴 것: 모델 출시·벤치마크 소식, 기업·인물 가십, 업계 드라마, 일반론, 스택과 무관한 내용.
   skill 은 반복 가능한 구체 절차라서 스킬로 만들 만할 때만 true.
2. user: 사용자가 **직접 판단하거나 행동해야 하는** 정보인가. 예: 사용자가 쓰는 도구·서비스의 보안 사고나 긴급 업데이트,
   요금·정책 변경, 기한이 있는 일. 단순히 흥미로운 기술 소식은 false. 거의 항상 false 다.

대부분은 items 가 비고 user 가 false 인 게 정상이다.

형식: {{"items": [{{"topic": "짧은 분류", "fact": "한두 문장. 무엇을, 어디에 쓰는지"}}], "skill": false, "user": false, "reason": "판단 근거 한 줄"}}

## 사용자 프로필
{profile}

## 요약
제목: {title}
{body}
"""

_MERGE_PROMPT = """아래는 AI 비서(Claude Code)가 참고하는 기술 레이더 메모다. 새 항목을 합쳐 갱신된 본문 전체를 출력해.

규칙:
- 주제별 `## 소제목` 아래 `- **이름**: 한두 문장 (YYYY-MM-DD, [출처](URL))` 형식. 출처가 없으면 날짜만.
- 같은 내용은 하나로 합치고, 새 정보가 옛 정보를 대체하면 옛 것을 지운다.
- 항목은 최대 {limit}개. 넘으면 프로필 스택과 관련이 약하거나 오래된 것부터 뺀다.
- 맨 아래 `## 스킬 후보` 섹션에는 스킬로 만들 만한 절차만 둔다(최대 10개). 비어 있으면 섹션을 생략한다.
- 프론트매터·제목(#)·설명 문장 없이 `## ` 로 시작하는 본문만 출력한다.

## 사용자 프로필
{profile}

## 현재 본문
{current}

## 새 항목
{new}
"""

_RADAR_HEADER = """---
name: tech-radar
description: 다이제스트·Slata 링크 요약에서 자동 흡수한, 사용자 스택에 쓸 도구·기법·함정. 관련 작업 전에 해당 주제를 확인한다.
metadata:
  type: reference
---

# 기술 레이더

Slata(유튜브 다이제스트·Telegram 링크 요약)가 요약할 때마다 자동으로 갱신한다. 손으로 고쳐도 된다.
`스킬 후보`는 대화 중 사용자에게 스킬로 만들지 제안한다(자동 생성 금지).
마지막 갱신: {updated}

"""


def _profile() -> str:
    return PROFILE_PATH.read_text(encoding="utf-8") if PROFILE_PATH.exists() else "(프로필 없음)"


def triage(title: str, summary: str) -> dict:
    """요약 하나를 판정한다. 판정이 실패하면 잃지 않도록 옵시디언으로 보낸다."""
    try:
        out = generate(
            _TRIAGE_PROMPT.format(profile=_profile(), title=title, body=summary[:8000]),
            model="sonnet", timeout=300,
        )
        result = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
        result.setdefault("items", [])
        return result
    except Exception as e:
        logging.error(f"분류 실패 '{title}': {e}")
        return {"items": [], "skill": False, "user": True, "reason": f"분류 실패: {e}"}


def _drop(title: str, summary: str, url: str, reason: str) -> str:
    target = DROP_DIR / date.today().isoformat()
    target.mkdir(parents=True, exist_ok=True)
    path = target / (_safe_filename(title) + ".md")
    path.write_text(f"source: {url}\nreason: {reason}\n\n{summary}\n", encoding="utf-8")
    return str(path)


def process(title: str, summary: str, url: str = "") -> dict:
    """요약 하나를 분류해 옵시디언 저장·폐기 로그까지 처리한다. 레이더 흡수는 absorb() 로 모아서 한다."""
    if summary.startswith("요약 실패"):
        return {"title": title, "items": [], "note": None, "dropped": _drop(title, summary, url, "요약 실패")}
    t = triage(title, summary)
    items = [
        {**i, "source": url, "date": date.today().isoformat(), "skill": bool(t.get("skill"))}
        for i in t["items"] if i.get("fact")
    ]
    note = save_note(title=title, summary=summary, url=url) if t.get("user") else None
    dropped = None if (items or note) else _drop(title, summary, url, t.get("reason", ""))
    return {"title": title, "items": items, "note": note, "dropped": dropped}


def absorb(items: list[dict]) -> int:
    """새 항목을 기술 레이더에 합친다. 봇과 다이제스트가 동시에 쓰지 않도록 잠근다."""
    if not items:
        return 0
    RADAR_PATH.parent.mkdir(parents=True, exist_ok=True)
    lock = (_ROOT / "data" / "radar.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        current = ""
        if RADAR_PATH.exists():
            text = RADAR_PATH.read_text(encoding="utf-8")
            m = re.search(r"^## ", text, re.M)
            current = text[m.start():] if m else ""
            RADAR_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy(RADAR_PATH, RADAR_BACKUP_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.md")
        new = "\n".join(
            f"- [{i.get('topic', '')}] {i['fact']} ({i['date']}{', ' + i['source'] if i.get('source') else ''})"
            f"{' [스킬 후보]' if i.get('skill') else ''}"
            for i in items
        )
        try:
            body = generate(
                _MERGE_PROMPT.format(limit=80, profile=_profile(), current=current or "(비어 있음)", new=new),
                model="sonnet", timeout=600,
            ).strip()
            if not body.startswith("## "):
                raise ValueError("본문 형식이 아님")
        except Exception as e:
            # 합치기에 실패해도 정보는 잃지 않게 끝에 덧붙인다
            logging.error(f"레이더 합치기 실패: {e}")
            body = (current.rstrip() + "\n\n## 미정리\n" + new).strip()
        RADAR_PATH.write_text(
            _RADAR_HEADER.format(updated=datetime.now().strftime("%Y-%m-%d %H:%M")) + body + "\n",
            encoding="utf-8",
        )
    return len(items)
