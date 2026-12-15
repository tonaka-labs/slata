from src.claude_cli import generate

# role → Claude 모델 별칭
_ROLE_MODELS = {"main": "sonnet", "fast": "haiku"}

_NOTE_EXAMPLE = """### 1. 개요

국내 특정 **통신사**가 망 사용료 수익 감소를 막으려고 자사 고객 컴퓨터에 **악성 코드**를 직접 유포한 사건. 웹하드 업체의 **P2P 그리드 프로그램**이 트래픽을 분산시켜 통신사 망 사용료 수입을 줄이자, 통신사가 그리드 프로그램 설치 요청을 중간에 가로채 악성 버전으로 바꿔치기한 것으로 추정된다.

### 2. 배경 및 맥락

웹하드·스트리밍 서비스의 고화질 영상은 트래픽 비용이 막대하다. 1080p 기준 1시간 시청 시 약 3GB, 동시 시청자 1,000명이면 3,000GB가 필요하고 AWS 기준 월 20~30만 원이 발생한다.

이를 줄이기 위해 콘텐츠 기업들은 **그리드(P2P)** 방식을 도입했는데, 아프리카TV는 연간 망 사용료를 900억 → 100억대로 낮추는 데 성공했다. 통신사 입장에서는 핵심 수입원이 사라지는 구조였다.

### 3. 핵심 개념 설명

#### P2P 그리드 프로그램
서버 1곳이 1,000명에게 영상을 보내는 대신, 서버는 일부 시청자에게만 전송하고 **시청자들끼리 데이터를 주고받게** 만드는 구조. 토렌트와 동일한 원리.

#### 망 사용료 (Network Usage Fee)
콘텐츠 기업이 ISP에 내는 트래픽 비용. 한국은 다른 나라 대비 10배 이상 비싸다는 주장이 있다. 트위치는 이를 이유로 한국 사업을 철수했고, 넷플릭스는 SK와 협의, 구글은 현재도 거부 중이다.

### 5. 핵심 요약

- 통신사가 망 사용료 수입 보호를 위해 고객에게 직접 악성 코드 유포 (불법)
- 그리드 프로그램이 망 사용료를 900억 → 100억으로 줄인 게 직접적 원인
- 공격 방식은 DNS 위조 또는 패킷 변조로 추정

### 6. 활용 및 시사점

통신사 DNS 장난질을 막으려면 DNS를 외부 서버로 교체하면 된다."""

_NOTE_RULES = """## 작성 규칙
- 각 개념을 #### 소제목으로 나눠 동작 원리까지 직접 서술
- 자막에 등장한 개념·수치·사례를 빠짐없이 담을 것
- 핵심 키워드 **볼드** 처리
- 섹션 순서: ### 1. 개요 → ### 2. 배경 및 맥락 → ### 3. 핵심 개념 설명 → ### 4. 코드 예제(없으면 생략) → ### 5. 핵심 요약 → ### 6. 활용 및 시사점
- 절대 금지: "이 영상은 ~를 다룬다", "~에 대해 설명한다" 같은 메타 표현. 내용 자체를 직접 서술
- 절대 금지: "안녕하세요", "이번 노트에서는" 같은 군더더기. ### 1. 개요 바로 시작
- 각 사실은 "X는 Y다", "A가 B를 하면 C가 된다" 형식으로 직접 기술. "~라고 한다" 남발 금지"""


def _generate(prompt: str, role: str = "main") -> str:
    return generate(prompt, model=_ROLE_MODELS[role])


def summarize_video(transcript: str, chapters: list = None, caption: str = None) -> str:
    """영상 자막 → 옵시디언 노트. main role (sonnet).

    caption: 인스타 릴스처럼 정보가 게시글 본문에 몰린 영상의 본문. 있으면 자막과 함께 넣는다.
    """
    if chapters:
        content = "\n\n".join(
            f"[{ch['title']}]\n{ch['transcript']}"
            for ch in chapters if ch["transcript"].strip()
        )[:35000]
    else:
        content = transcript[:40000]

    caption_block = f"\n## 게시글 본문\n{caption[:5000]}\n" if caption else ""

    prompt = f"""다음 영상 자막을 읽고 한국어 옵시디언 노트를 작성해줘. 제목은 쓰지 마. ### 1. 개요 부터 시작해.

## 자막
{content}
{caption_block}
## 참고: 잘 작성된 노트 예시
{_NOTE_EXAMPLE}

{_NOTE_RULES}"""

    try:
        return _generate(prompt, role="main")
    except Exception as e:
        return f"요약 실패: {e}"


def summarize_hn(stories: list) -> str:
    """Hacker News 요약. main role (sonnet)."""
    if not stories:
        return ""

    items = "\n\n".join(
        f"### {s['title']} ({s['points']}pts)\n"
        + (s.get("content", "").strip()[:2000] or "(본문 없음)")
        for s in stories
    )

    prompt = f"""아래는 오늘 Hacker News 인기 글 목록이다. 각 글마다 핵심 사실을 2~3문장으로 한국어로 직접 서술해줘.

규칙:
- 각 글은 "**제목** (Xpts)" 헤더로 시작하고 바로 서술
- 금지: "이 글은 X를 다룬다", "X에 대해 분석한다" 같은 메타 표현
- 기사가 실제로 말하는 이유·수치·결론·메커니즘을 그대로 서술
- 본문 없음인 경우 제목 기반으로 핵심 개념을 직접 설명
- 나쁜 예: "일본 기업의 사업 다각화 이유를 분석한 글입니다."
- 좋은 예: "일본 기업이 사업을 다각화하는 이유는 전후 재벌 해체 후 형성된 은행 중심 자본 조달 구조 때문이다."

{items}

각 글 서술:"""

    try:
        return _generate(prompt, role="main")
    except Exception as e:
        return f"요약 실패: {e}"


def summarize_github(repos: list) -> str:
    """GitHub Trending 요약. fast role (haiku) — 간단한 목록 처리."""
    if not repos:
        return ""
    items = "\n".join(f"- {r['name']}: {r['description']}" for r in repos)
    prompt = f"""오늘 GitHub Trending 레포지토리입니다. 개발자가 주목할 만한 항목을 한국어로 간단히 설명해줘.

{items}

요약:"""
    try:
        return _generate(prompt, role="fast")
    except Exception as e:
        return f"요약 실패: {e}"
