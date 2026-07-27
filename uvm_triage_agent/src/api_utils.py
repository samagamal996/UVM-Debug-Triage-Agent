"""
Shared helper for calling client.interactions.create() with automatic
retry on free-tier rate-limit errors (HTTP 429), used by both src/agent.py
and src/qa.py so the retry/backoff logic lives in exactly one place.
"""

import re
import time

MAX_RATE_LIMIT_RETRIES = 3
_RETRY_DELAY_PATTERN = re.compile(r"retry in ([\d.]+)s", re.IGNORECASE)


def _is_rate_limit_error(exc: Exception) -> bool:
    text = str(exc)
    return (
        "429" in text
        or "500" in text
        or "quota" in text.lower()
        or "rate limit" in text.lower()
        or "high demand" in text.lower()
        or "unavailable" in text.lower()
    )

def create_interaction_with_retry(client, verbose: bool = True, **kwargs):
    """
    Wrapper around client.interactions.create() that automatically retries
    on free-tier rate-limit errors, honoring the delay the API itself
    suggests ("Please retry in 8.8s") when present, falling back to
    exponential backoff otherwise. Any other error is re-raised immediately
    - this only exists to smooth over quota hiccups, not to hide real bugs.
    """
    last_exc = None
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            return client.interactions.create(**kwargs)
        except Exception as e:
            if not _is_rate_limit_error(e):
                raise
            last_exc = e
            if attempt == MAX_RATE_LIMIT_RETRIES:
                break

            match = _RETRY_DELAY_PATTERN.search(str(e))
            delay = float(match.group(1)) + 1.0 if match else (2 ** attempt) * 5

            if verbose:
                print(
                    f"[API] Rate limited (attempt {attempt + 1}/"
                    f"{MAX_RATE_LIMIT_RETRIES}) - waiting {delay:.1f}s before retry...\n"
                )
            time.sleep(delay)

    raise RuntimeError(
        f"Gave up after {MAX_RATE_LIMIT_RETRIES} retries due to persistent "
        f"rate limiting. Original error: {last_exc}"
    ) from last_exc
