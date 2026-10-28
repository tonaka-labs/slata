import os
import time
import logging
import requests

_OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# role → 우선순위 순 패턴 (앞에서부터 매칭)
_ROLE_PATTERNS: dict[str, list[str]] = {
    "main":   ["gemma", "mistral"],      # 일상/요약: 품질 우선
    "fast":   ["llama", "gemma", "mistral"],  # 빠른 분류/응답
    "coding": ["codellama", "llama"],    # 코딩 보조
}

_cache: dict = {"models": [], "at": 0.0}
_TTL = 3600.0  # 1시간


def _fetch() -> list[str]:
    now = time.time()
    if _cache["models"] and now - _cache["at"] < _TTL:
        return _cache["models"]
    try:
        res = requests.get(f"{_OLLAMA_HOST}/api/tags", timeout=5)
        names = [m["name"] for m in res.json().get("models", [])]
        _cache.update(models=names, at=now)
        logging.info(f"[model_resolver] 사용 가능: {names}")
        return names
    except Exception as e:
        logging.warning(f"[model_resolver] 목록 조회 실패: {e}")
        return _cache["models"]


def invalidate():
    """404 등 모델 오류 발생 시 캐시 초기화."""
    _cache["at"] = 0.0


def resolve(role: str = "main") -> str:
    """role에 맞는 설치된 모델명 반환. 없으면 첫 번째 모델 반환."""
    models = _fetch()
    if not models:
        raise RuntimeError("Ollama에 사용 가능한 모델이 없습니다")
    for pattern in _ROLE_PATTERNS.get(role, _ROLE_PATTERNS["main"]):
        for m in models:
            base = m.split(":")[0].lower()  # "codellama:34b" → "codellama"
            if base.startswith(pattern):
                return m
    return models[0]
