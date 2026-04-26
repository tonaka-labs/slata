import ollama
import os


def _client():
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    return ollama.Client(host=host)


def _model():
    return os.getenv("OLLAMA_MODEL", "llama3.2")


_EXAMPLE_NOTE = """### 1. 개요

국내 특정 **통신사**가 망 사용료 수익 감소를 막으려고 자사 고객 컴퓨터에 **악성 코드**를 직접 유포한 사건. 웹하드 업체의 **P2P 그리드 프로그램**이 트래픽을 분산시켜 통신사 망 사용료 수입을 줄이자, 통신사가 그리드 프로그램 설치 요청을 중간에 가로채 악성 버전으로 바꿔치기한 것으로 추정된다.

### 2. 배경 및 맥락

웹하드·스트리밍 서비스의 고화질 영상은 트래픽 비용이 막대하다. 1080p 기준 1시간 시청 시 약 3GB, 동시 시청자 1,000명이면 3,000GB가 필요하고 AWS 기준 월 20~30만 원이 발생한다.

이를 줄이기 위해 콘텐츠 기업들은 **그리드(P2P)** 방식을 도입했는데, 아프리카TV는 연간 망 사용료를 900억 → 100억대로 낮추는 데 성공했다. 통신사 입장에서는 핵심 수입원이 사라지는 구조였다.

### 3. 핵심 개념 설명

#### P2P 그리드 프로그램
서버 1곳이 1,000명에게 영상을 보내는 대신, 서버는 일부 시청자에게만 전송하고 **시청자들끼리 데이터를 주고받게** 만드는 구조. 토렌트와 동일한 원리. 고화질 스트리밍 시 내 컴퓨터에서 외부 IP로 데이터가 수 초마다 급증하는 것으로 확인할 수 있다.

#### 망 사용료 (Network Usage Fee)
콘텐츠 기업이 ISP에 내는 트래픽 비용. 한국은 다른 나라 대비 10배 이상 비싸다는 주장이 있다. 트위치는 이를 이유로 한국 사업을 철수했고, 넷플릭스는 SK와 협의, 구글은 현재도 거부 중이다.

#### DNS 위조 (DNS Spoofing)
DNS는 도메인(예: `google.com`)을 실제 IP 주소로 변환해주는 시스템. 기본적으로 통신사 DNS 서버를 사용하는데, **통신사가 이 DNS 응답을 조작하면** 정상 서버 대신 원하는 주소로 유도할 수 있다. 이번 사건에서는 그리드 프로그램 다운로드 요청을 감지해 악성 버전으로 교체했을 가능성이 높다.

#### 패킷 변조 / 중간자 공격 (MITM)
DNS 위조 외에도 **패킷 자체를 분석·수정**하는 방법이 있다. 해당 통신사는 이미 1,000억 원대 패킷 분석 장비를 도입해 P2P 트래픽 자체를 차단한 전례가 있다.

### 5. 핵심 요약

- 통신사가 망 사용료 수입 보호를 위해 고객에게 직접 악성 코드 유포 (불법)
- 그리드 프로그램이 망 사용료를 900억 → 100억으로 줄인 게 직접적 원인
- 공격 방식은 DNS 위조 또는 패킷 변조로 추정, 정확한 방법은 미공개
- 과거에도 동일 통신사가 P2P 트래픽 자체를 차단한 전례 존재

### 6. 활용 및 시사점

통신사 DNS 장난질을 막으려면 DNS를 외부 서버로 교체하면 된다.

| 제공사 | DNS 주소 |
|---|---|
| Google | `8.8.8.8` / `8.8.4.4` |
| Cloudflare | `1.1.1.1` / `1.0.0.1` |

Windows: 제어판 → 네트워크 어댑터 설정 → IPv4 속성 → DNS 수동 입력"""


def summarize_video(title: str, channel: str, transcript: str, model: str = None) -> str:
    m = model or _model()
    client = _client()

    # 1단계: 자막에서 개념·사실·수치 추출
    extract_prompt = f"""다음 유튜브 자막에서 등장하는 모든 개념, 기술 용어, 사건 경위, 수치, 비유를 빠짐없이 목록으로 추출해줘.
설명은 하지 말고 목록만 뽑아줘. 빠뜨리지 않는 게 가장 중요해.

자막:
{transcript[:40000]}

추출 목록:"""

    try:
        res = client.generate(model=m, prompt=extract_prompt)
        concepts = res["response"].strip()
    except Exception as e:
        return f"요약 실패 (추출 단계): {e}"

    # 2단계: 추출된 개념을 바탕으로 노트 작성
    write_prompt = f"""아래는 유튜브 영상에서 추출한 개념·사실 목록이야.
이것을 바탕으로 한국어 옵시디언 노트를 작성해줘. 제목은 쓰지 마. ### 1. 개요 부터 시작해.

## 추출된 개념 목록
{concepts}

## 참고: 잘 작성된 노트 예시
{_EXAMPLE_NOTE}

## 작성 규칙
- 위 예시처럼 각 개념을 #### 소제목으로 나눠 동작 원리까지 풀어서 설명
- 개념 목록에 있는 항목은 하나도 빠뜨리지 말 것
- 핵심 키워드 **볼드** 처리
- 섹션 순서: ### 1. 개요 → ### 2. 배경 및 맥락 → ### 3. 핵심 개념 설명 → ### 4. 코드 예제(코드 없으면 생략) → ### 5. 핵심 요약 → ### 6. 활용 및 시사점"""

    try:
        res = client.generate(model=m, prompt=write_prompt)
        return res["response"].strip()
    except Exception as e:
        return f"요약 실패 (작성 단계): {e}"


def generate_note_title(summary: str, model: str = None) -> str:
    prompt = f"""아래 노트 요약을 읽고, 이 노트의 파일명으로 쓸 제목을 한 줄만 출력해줘.

규칙:
- 한국어로 작성
- 20자 이내
- 반드시 노트의 핵심 기술/개념/사건을 담을 것
- 유튜브 영상 제목, 채널명, 어그로성 표현 절대 사용 금지
- 특수문자(:, /, \\, ?, *, <, >, |, ") 사용 금지
- 제목 텍스트만 출력. 설명, 따옴표, "제목:" 같은 접두사 금지

나쁜 예: "따잇하는 젬마", "충격적인 AI 근황", "드디어 나왔다"
좋은 예: "Gemma3 멀티모달 구조와 성능", "통신사 DNS 위조 악성코드 유포"

요약:
{summary[:2000]}

제목:"""
    try:
        res = _client().generate(model=model or _model(), prompt=prompt)
        title = res["response"].strip().strip('"').strip("'").strip()
        title = title.splitlines()[0].strip()
        return title or "유튜브 요약"
    except Exception:
        return "유튜브 요약"


def summarize_github(repos: list) -> str:
    if not repos:
        return ""
    items = "\n".join(f"- {r['name']}: {r['description']}" for r in repos)
    prompt = f"""오늘 GitHub Trending 레포지토리입니다. 개발자가 주목할 만한 항목을 한국어로 간단히 설명해줘.

{items}

요약:"""
    try:
        res = _client().generate(model=_model(), prompt=prompt)
        return res["response"].strip()
    except Exception as e:
        return f"요약 실패: {e}"


def summarize_hn(stories: list) -> str:
    if not stories:
        return ""
    items = "\n".join(f"- {s['title']} ({s['points']}pts)" for s in stories)
    prompt = f"""오늘 Hacker News 인기 글입니다. IT/개발 관련 내용을 한국어로 간단히 설명해줘.

{items}

요약:"""
    try:
        res = _client().generate(model=_model(), prompt=prompt)
        return res["response"].strip()
    except Exception as e:
        return f"요약 실패: {e}"
