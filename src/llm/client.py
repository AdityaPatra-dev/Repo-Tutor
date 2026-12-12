"""
RepoTutor LLM Client
--------------------
Provider-agnostic LLM/VLM wrapper using litellm with:
- Configurable via .env (LLM_MODEL, LLM_API_KEY, LLM_BASE_URL, VLM_MODEL, etc.)
- Built-in exponential backoff + retry on 429/rate-limit and 5xx errors
- Configurable concurrency semaphore (default 2) to avoid overwhelming free APIs
- Smoke test command for quick verification
"""

import asyncio
import json
import os
import random
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Optional

from dotenv import load_dotenv
from litellm import acompletion

load_dotenv()


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class LLMConfig:
    """Configuration for LLM client, loaded from environment variables."""
    model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    api_key: Optional[str] = os.getenv("LLM_API_KEY")
    base_url: Optional[str] = os.getenv("LLM_BASE_URL")
    extra_headers: Optional[dict] = None

    # VLM (vision-language model) — optional, falls back to LLM settings
    vlm_model: Optional[str] = os.getenv("VLM_MODEL")
    vlm_api_key: Optional[str] = os.getenv("VLM_API_KEY")
    vlm_base_url: Optional[str] = os.getenv("VLM_BASE_URL")

    # Concurrency & Retry
    concurrency: int = int(os.getenv("LLM_CONCURRENCY", "2"))
    max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "3"))
    retry_base_delay: float = float(os.getenv("LLM_RETRY_BASE_DELAY", "1.0"))
    retry_max_delay: float = float(os.getenv("LLM_RETRY_MAX_DELAY", "60.0"))

    # Timeout
    timeout: float = float(os.getenv("LLM_TIMEOUT", "120.0"))

    # Fallback chain (comma-separated models tried in order if primary fails)
    fallback_models: list[str] = None  # type: ignore[assignment]

    def __post_init__(self):
        extra_headers_str = os.getenv("LLM_EXTRA_HEADERS")
        if extra_headers_str:
            self.extra_headers = json.loads(extra_headers_str)
        raw_fallbacks = os.getenv("LLM_FALLBACK_MODELS", "")
        self.fallback_models = [
            m.strip() for m in raw_fallbacks.split(",") if m.strip()
        ]


_config: Optional[LLMConfig] = None
_semaphore: Optional[asyncio.Semaphore] = None


def get_config() -> LLMConfig:
    """Get or create the global LLM configuration."""
    global _config
    if _config is None:
        _config = LLMConfig()
    return _config


def get_semaphore() -> asyncio.Semaphore:
    """Get or create the global concurrency semaphore."""
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(get_config().concurrency)
    return _semaphore


# =============================================================================
# Retry Logic with Exponential Backoff
# =============================================================================

def is_retryable_error(error: Exception) -> bool:
    """Check if an error is retryable (rate limit, server error, timeout)."""
    error_str = str(error).lower()
    if "rate limit" in error_str or "429" in error_str:
        return True
    if any(code in error_str for code in ["500", "502", "503", "504"]):
        return True
    if "timeout" in error_str or "timed out" in error_str:
        return True
    if "connection" in error_str or "connect" in error_str:
        return True
    status = getattr(error, "status_code", None)
    if isinstance(status, int) and (status == 429 or 500 <= status < 600):
        return True
    return False


async def call_with_retry(
    func,
    *args,
    config: Optional[LLMConfig] = None,
    **kwargs,
) -> Any:
    """Call an async LLM function with exponential backoff retry logic."""
    if config is None:
        config = get_config()

    last_exception = None
    delay = config.retry_base_delay

    for attempt in range(config.max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            last_exception = e
            if attempt == config.max_retries or not is_retryable_error(e):
                raise
            jitter = random.uniform(0, delay * 0.1)
            sleep_time = min(delay + jitter, config.retry_max_delay)
            print(
                f"[Retry {attempt + 1}/{config.max_retries}] "
                f"{type(e).__name__}: {e}. Waiting {sleep_time:.2f}s..."
            )
            await asyncio.sleep(sleep_time)
            delay *= 2

    raise last_exception


# =============================================================================
# Core LLM Functions
# =============================================================================

@asynccontextmanager
async def concurrency_limit():
    """Context manager to limit concurrent LLM calls."""
    async with get_semaphore():
        yield


async def chat_completion(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: Optional[int] = None,
    stream: bool = False,
    **kwargs,
) -> Any:
    """Async chat completion with concurrency control and retry logic."""
    config = get_config()
    request_params: dict[str, Any] = {
        "model": model or config.model,
        "messages": messages,
        "temperature": temperature,
        "stream": stream,
        "timeout": config.timeout,
        **kwargs,
    }
    if max_tokens is not None:
        request_params["max_tokens"] = max_tokens
    if config.api_key:
        request_params["api_key"] = config.api_key
    if config.base_url:
        request_params["base_url"] = config.base_url
    if config.extra_headers:
        request_params["extra_headers"] = config.extra_headers

    models_to_try = [model or config.model] + [
        m for m in (config.fallback_models or []) if m != (model or config.model)
    ]
    last_err: Optional[Exception] = None
    for idx, candidate_model in enumerate(models_to_try):
        request_params["model"] = candidate_model
        try:
            async with concurrency_limit():
                return await call_with_retry(acompletion, **request_params, config=config)
        except Exception as e:
            last_err = e
            if idx < len(models_to_try) - 1:
                print(
                    f"[LLM Fallback] {candidate_model} failed ({type(e).__name__}: {e}); "
                    f"trying {models_to_try[idx + 1]}..."
                )
                continue
            raise
    raise last_err  # pragma: no cover


def chat_completion_sync(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: Optional[int] = None,
    **kwargs,
) -> Any:
    """Synchronous chat completion with retry logic."""
    import concurrent.futures

    def _call():
        return asyncio.run(
            chat_completion(
                messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_call).result()


async def vlm_completion(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: Optional[int] = None,
    **kwargs,
) -> Any:
    """VLM completion with concurrency control and retry logic."""
    config = get_config()
    vlm_model = model or config.vlm_model or config.model
    vlm_api_key = config.vlm_api_key or config.api_key
    vlm_base_url = config.vlm_base_url or config.base_url

    request_params: dict[str, Any] = {
        "model": vlm_model,
        "messages": messages,
        "temperature": temperature,
        "timeout": config.timeout,
        **kwargs,
    }
    if max_tokens is not None:
        request_params["max_tokens"] = max_tokens
    if vlm_api_key:
        request_params["api_key"] = vlm_api_key
    if vlm_base_url:
        request_params["base_url"] = vlm_base_url
    if config.extra_headers:
        request_params["extra_headers"] = config.extra_headers

    models_to_try = [model or config.model] + [
        m for m in (config.fallback_models or []) if m != (model or config.model)
    ]
    last_err: Optional[Exception] = None
    for idx, candidate_model in enumerate(models_to_try):
        request_params["model"] = candidate_model
        try:
            async with concurrency_limit():
                return await call_with_retry(acompletion, **request_params, config=config)
        except Exception as e:
            last_err = e
            if idx < len(models_to_try) - 1:
                print(
                    f"[LLM Fallback] {candidate_model} failed ({type(e).__name__}: {e}); "
                    f"trying {models_to_try[idx + 1]}..."
                )
                continue
            raise
    raise last_err  # pragma: no cover


# =============================================================================
# Convenience Functions
# =============================================================================

async def simple_prompt(
    prompt: str,
    system: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs,
) -> str:
    """Simple one-shot prompt -> response."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = await chat_completion(messages, model=model, **kwargs)
    return response.choices[0].message.content or ""


async def simple_prompt_stream(
    prompt: str,
    system: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs,
):
    """Streaming simple prompt -> async generator of response chunks."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    stream = await chat_completion(messages, model=model, stream=True, **kwargs)
    async for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta


# =============================================================================
# Smoke Test
# =============================================================================

async def smoke_test() -> dict:
    """Run a quick smoke test: send a 1-sentence prompt and measure latency."""
    prompt = "Say 'RepoTutor smoke test successful' and nothing else."
    system = "You are a helpful assistant. Respond exactly as instructed."

    start_time = time.perf_counter()
    try:
        response = await simple_prompt(prompt, system=system)
        latency_ms = (time.perf_counter() - start_time) * 1000
        return {
            "success": True,
            "response": response.strip(),
            "latency_ms": round(latency_ms, 2),
            "model": get_config().model,
            "base_url": get_config().base_url,
        }
    except Exception as e:
        latency_ms = (time.perf_counter() - start_time) * 1000
        return {
            "success": False,
            "error": str(e),
            "latency_ms": round(latency_ms, 2),
            "model": get_config().model,
            "base_url": get_config().base_url,
        }


def smoke_test_sync() -> dict:
    """Synchronous wrapper for smoke_test."""
    return asyncio.run(smoke_test())


if __name__ == "__main__":
    print("=" * 60)
    print("RepoTutor LLM Client — Smoke Test")
    print("=" * 60)

    cfg = get_config()
    print(f"Model:       {cfg.model}")
    print(f"Base URL:    {cfg.base_url or 'default'}")
    print(f"Concurrency: {cfg.concurrency}")
    print(f"Max Retries: {cfg.max_retries}")
    print(f"Timeout:     {cfg.timeout}s")
    print("-" * 60)

    result = smoke_test_sync()
    print(f"Success:     {result['success']}")
    print(f"Latency:     {result['latency_ms']} ms")
    if result["success"]:
        print(f"Response:    {result['response']}")
    else:
        print(f"Error:       {result['error']}")
    print("=" * 60)
    raise SystemExit(0 if result["success"] else 1)
