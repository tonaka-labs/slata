# Slata — Technical Specification

## 목차

1. [시스템 개요](#1-시스템-개요)
2. [아키텍처](#2-아키텍처)
3. [컴포넌트 상세](#3-컴포넌트-상세)
4. [데이터 흐름](#4-데이터-흐름)
5. [설정 레퍼런스](#5-설정-레퍼런스)
6. [배포](#6-배포)
7. [로깅 및 모니터링](#7-로깅-및-모니터링)
8. [제약 및 알려진 이슈](#8-제약-및-알려진-이슈)

---

## 1. 시스템 개요

Slata는 Mac Mini에서 상시 실행되는 개인 AI 에이전트다.  
텔레그램을 인터페이스로 사용하며, 유튜브 영상을 분석·요약해 Obsidian 노트로 저장하고 매일 아침 정보 요약을 전송한다.

**핵심 원칙**
- 모든 LLM 추론은 로컬(Ollama)에서 실행 — 외부 AI API 미사용
- 텔레그램은 인터페이스, 저장은 Obsidian — 데이터 소유권 유지
- launchd로 관리 — 시스템 재시작 후 자동 복구

---

## 2. 아키텍처

```
[텔레그램]
    │
    │  HTTP long-polling (30s timeout)
    ▼
[bot.py] ─────────────────────────────── launchd (KeepAlive=true)
    │
    ├─ 유튜브 링크 감지
    │       │
    │       ▼
    │  [bot_handler.py]
    │       │
    │       ├─ [fetcher.py] ──── YouTubeTranscriptApi
    │       │                └── yt-dlp + Whisper (자막 없을 때)
    │       │
    │       ├─ [summarizer.py]
    │       │       │
    │       │       ├─ 1단계: 개념 추출 (Ollama)
    │       │       ├─ 2단계: 노트 작성 (Ollama)
    │       │       └─ 제목 생성 (Ollama)
    │       │
    │       └─ [obsidian_writer.py]
    │               │
    │               ├─ 폴더 분류 (Ollama)
    │               └─ .md 파일 저장 → iCloud 동기화
    │
    └─ 텔레그램 완료 알림

[main.py] ───────────────────────────── launchd (StartCalendarInterval 08:00)
    │
    ├─ [fetcher.py]
    │       ├─ YouTube RSS 수집 (구독 채널)
    │       ├─ GitHub Trending 스크래핑
    │       └─ Hacker News API
    │
    ├─ [summarizer.py] — 각 콘텐츠 요약
    ├─ [obsidian_writer.py] — 노트 저장
    └─ [notifier.py] — 텔레그램 요약 전송
```

---

## 3. 컴포넌트 상세

### bot.py
텔레그램 long-polling 루프. 메시지 수신 시 `handle_message()` 호출.

- 재시도: 오류 시 5초 대기 후 재폴링
- 로그: `data/logs/bot.log`
- 환경: launchd `KeepAlive=true` — 크래시 시 자동 재시작

### main.py
일일 다이제스트 수집·요약·전송. launchd가 매일 08:00에 1회 실행.

### src/bot_handler.py

**유튜브 링크 감지 패턴:**
```
(?:https?://)?(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)[a-zA-Z0-9_-]{11}
```

**처리 흐름:**
1. 링크에서 video_id 추출
2. `YouTubeTranscriptApi`로 자막 요청 (언어 우선순위: `config.digest.transcript_languages`)
3. 자막 없으면 `yt-dlp`로 오디오 다운로드 → Whisper 변환
4. `summarize_video()` → `generate_note_title()` → `save_note()`
5. 저장 경로 텔레그램 전송

### src/fetcher.py

| 함수 | 설명 |
|---|---|
| `fetch_youtube()` | 채널별 YouTube RSS 파싱, `lookback_hours` 내 영상 필터 |
| `_get_transcript()` | YouTubeTranscriptApi 호출 |
| `_transcribe_audio()` | yt-dlp + faster-whisper |
| `fetch_github_trending()` | GitHub Trending 페이지 스크래핑 |
| `fetch_hacker_news()` | HN Algolia API |

### src/summarizer.py

**요약 파이프라인 (2단계):**

```
1단계 — 개념 추출
  입력: transcript[:40000]
  출력: 개념·사실·수치 목록 (자유 형식)
  목적: 모델이 압축 없이 모든 정보를 나열하게 함

2단계 — 노트 작성
  입력: 추출된 개념 목록 + few-shot 예시
  출력: Obsidian 마크다운 노트
  섹션: 개요 / 배경 / 핵심 개념 설명 / 코드(선택) / 요약 / 시사점
```

**제목 생성:**
```
입력: 요약 본문[:2000]
출력: 20자 이내 한국어 파일명 (특수문자 제외)
규칙: 어그로성 표현·영상 제목 재사용 금지, 핵심 개념 반영
```

**폴더 분류:**
```
입력: 기존 Obsidian 폴더 목록 + 제목 + 요약 일부
출력: 폴더명 1개 (기존 폴더 매칭 또는 신규 제안)
```

**Ollama 설정:**
- Host: `OLLAMA_HOST` (기본: `http://localhost:11434`)
- Model: `OLLAMA_MODEL` 또는 `config.digest.ollama_model` (기본: `gemma4:26b`)

### src/obsidian_writer.py

- Vault 경로: `OBSIDIAN_VAULT_PATH` 환경변수
- 파일명 sanitize: `[\\/*?:"<>|]` 제거, 100자 제한
- 폴더 없으면 자동 생성

### src/notifier.py

텔레그램 `sendMessage` API 호출. `parse_mode=Markdown`.

---

## 4. 데이터 흐름

### 유튜브 요약 (실시간)

```
유저 → 텔레그램 링크 전송
  → bot.py 수신
  → video_id 추출
  → 자막 시도 (ko → en 순)
    → 실패 시 오디오 → Whisper
  → summarizer: 1단계 추출
  → summarizer: 2단계 노트 작성
  → summarizer: 제목 생성
  → obsidian_writer: 폴더 분류
  → obsidian_writer: .md 저장
  → iCloud 자동 동기화
  → 텔레그램 완료 알림 (저장 경로 포함)
```

### 일일 다이제스트 (08:00)

```
launchd → main.py 실행
  → YouTube RSS 수집 (구독 채널, 24시간 내)
  → GitHub Trending 스크래핑
  → HN API 호출
  → 각 항목 요약
  → Obsidian 저장
  → 텔레그램 전송 (저장된 노트 목록)
```

---

## 5. 설정 레퍼런스

### .env

| 변수 | 필수 | 설명 |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | BotFather에서 발급 |
| `TELEGRAM_CHAT_ID` | ✅ | 수신할 채팅 ID |
| `OLLAMA_HOST` | | Ollama 서버 주소 (기본: `http://localhost:11434`) |
| `OLLAMA_MODEL` | | 모델 오버라이드 (config보다 우선) |
| `OBSIDIAN_VAULT_PATH` | | 노트 저장 경로 (프로그래밍 폴더까지) |

### config.yaml

```yaml
youtube_channels:
  - name: "채널명"
    id: "UCxxxxxxxx"      # 채널 ID (페이지 소스에서 channel_id 검색)
    category: "분류"

sources:
  github_trending: true
  hacker_news: true
  hn_limit: 5              # HN 수집 개수

digest:
  lookback_hours: 24       # 유튜브 수집 범위
  transcript_languages:
    - "ko"
    - "en"
  whisper_model: "medium"  # tiny / base / small / medium / large-v3
  ollama_model: "gemma4:26b"
```

---

## 6. 배포

### 요구사항

- macOS 13+
- Python 3.9+
- [Ollama](https://ollama.com) + 모델 설치 (`ollama pull gemma4:26b`)
- ffmpeg (Whisper 오디오 처리용)

### launchd 서비스

| 서비스 | 파일 | 실행 방식 |
|---|---|---|
| Slata Bot | `com.tonaka.slata-bot.plist` | KeepAlive (상시) |
| Daily Digest | `com.tonaka.daily-digest.plist` | StartCalendarInterval 08:00 |

**plist 주의사항:**
- `Program` 경로에 심볼릭 링크 사용 금지 (launchd EX_CONFIG 오류)
- `StandardOutPath` / `StandardErrorPath`를 외장 드라이브에 설정 금지
- 로그 권장 경로: `~/Library/Logs/com.tonaka/`

**설치:**
```bash
bash scripts/install.sh
```

### 수동 재시작

```bash
launchctl bootout gui/$(id -u)/com.tonaka.slata-bot
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.tonaka.slata-bot.plist
```

---

## 7. 로깅 및 모니터링

| 로그 | 경로 |
|---|---|
| 봇 실행 로그 | `data/logs/bot.log` |
| 다이제스트 로그 | `data/logs/daily-digest.log` |
| 봇 stderr | `~/Library/Logs/com.tonaka/slata-bot-stderr.log` |
| 봇 stdout | `~/Library/Logs/com.tonaka/slata-bot-stdout.log` |

**tc-servers** 메뉴바 앱으로 Slata Bot 실행 상태 실시간 확인 가능.  
GitHub: [team-tonaka/tc-servers](https://github.com/team-tonaka/tc-servers)

---

## 8. 제약 및 알려진 이슈

| 항목 | 내용 |
|---|---|
| 자막 없는 영상 | Whisper 변환 시 수 분 소요 (모델 크기에 따라 다름) |
| 트랜스크립트 길이 | 40,000자 초과분 truncate |
| TCC (Full Disk Access) | launchd 실행 시 python 바이너리에 FDA 필요 |
| 외장 드라이브 로그 | launchd가 마운트 전 실행 시 EX_CONFIG(78) 발생 — 로컬 경로 사용 |
| 심볼릭 링크 plist | launchd bootstrap 시 EIO 오류 — 실제 경로 사용 필요 |
| Ollama 콜드 스타트 | 첫 요청 시 모델 로딩 수십 초 소요 |
