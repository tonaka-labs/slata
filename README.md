# Slata

개인 AI 에이전트. 텔레그램으로 유튜브 링크를 보내면 영상을 분석·요약해 Obsidian 노트로 저장합니다.

## 기능

- 유튜브 링크 → 자막 추출 또는 Whisper 음성 분석 → Obsidian 노트 자동 저장
- 노트 제목 자동 생성 (영상 제목 그대로 아닌 내용 기반)
- 폴더 자동 분류 (기존 Obsidian 폴더 구조 참고)
- 매일 아침 GitHub Trending / Hacker News 요약 전송

## 요구사항

- Python 3.9+
- [Ollama](https://ollama.com) (로컬 LLM)
- Telegram Bot Token
- Obsidian vault

## 설치

```bash
git clone https://github.com/team-tonaka/slata.git
cd slata
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# .env 편집 후 토큰 입력
```

## 설정

`.env` 파일:

```env
TELEGRAM_BOT_TOKEN=your_token
TELEGRAM_CHAT_ID=your_chat_id
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=gemma4:26b
OBSIDIAN_VAULT_PATH=/path/to/obsidian/vault/프로그래밍
```

`config.yaml`에서 구독할 유튜브 채널, 요약 모델, Whisper 모델 등 설정 가능.

## 실행

```bash
# 텔레그램 봇 (상시 실행)
python bot.py

# 일일 다이제스트 (수동 실행 또는 cron)
python main.py
```

## launchd 등록 (macOS)

```bash
bash scripts/install.sh
```
