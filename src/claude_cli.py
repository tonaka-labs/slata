import os
import shutil
import subprocess
import tempfile
import time
import logging

# launchd는 PATH가 짧아 ~/.local/bin의 claude를 못 찾는다
_CLAUDE_BIN = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")

_SYSTEM_PROMPT = "너는 요청받은 결과물만 출력하는 요약·분류기다. 인사·설명·메타 발언 없이 결과만 출력한다."


def generate(prompt: str, model: str = "sonnet", timeout: int = 600) -> str:
    """claude -p로 프롬프트 한 번을 처리한다. 구독 로그인(OAuth)을 쓰므로 --bare는 쓰지 않는다."""
    t0 = time.time()
    # 설정·훅·MCP·도구를 끄고, 프로젝트 CLAUDE.md를 안 읽도록 빈 임시 디렉터리에서 돌린다
    with tempfile.TemporaryDirectory() as workdir:
        res = subprocess.run(
            [
                _CLAUDE_BIN, "-p",
                "--model", model,
                "--setting-sources", "",
                "--tools", "",
                "--strict-mcp-config",
                "--no-session-persistence",
                "--system-prompt", _SYSTEM_PROMPT,
            ],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=workdir,
        )
    if res.returncode != 0:
        raise RuntimeError(f"claude 실패 (exit {res.returncode}): {(res.stderr or res.stdout).strip()[:500]}")
    logging.info(f"[LLM claude {model}] {time.time() - t0:.1f}s")
    return res.stdout.strip()
