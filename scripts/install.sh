#!/bin/bash
set -e

PROJECT_DIR="/Volumes/mini_boost/Automations/daily-digest"
PLIST_SRC="$HOME/dotfiles/launchd/com.tonaka.daily-digest.plist"
PLIST_DST="$HOME/Library/LaunchAgents/com.tonaka.daily-digest.plist"

echo "1. venv 생성 및 패키지 설치..."
cd "$PROJECT_DIR"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip
./venv/bin/pip install -q -r requirements.txt

echo "2. launchd 등록..."
BOT_PLIST_SRC="$HOME/dotfiles/launchd/com.tonaka.slata-bot.plist"
BOT_PLIST_DST="$HOME/Library/LaunchAgents/com.tonaka.slata-bot.plist"

ln -sf "$PLIST_SRC" "$PLIST_DST"
launchctl unload "$PLIST_DST" 2>/dev/null || true
launchctl load "$PLIST_DST"

ln -sf "$BOT_PLIST_SRC" "$BOT_PLIST_DST"
launchctl unload "$BOT_PLIST_DST" 2>/dev/null || true
launchctl load "$BOT_PLIST_DST"

echo "완료."
echo "  - 매일 오전 8시: 데일리 다이제스트 전송"
echo "  - 상시 실행: 유튜브 링크 요약 봇"
echo "테스트 (다이제스트): $PROJECT_DIR/venv/bin/python3 $PROJECT_DIR/main.py"
echo "테스트 (봇): $PROJECT_DIR/venv/bin/python3 $PROJECT_DIR/bot.py"
