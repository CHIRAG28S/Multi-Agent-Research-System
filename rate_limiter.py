import math
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)


def _status_code(error: Exception) -> int | None:
    for attr in ("status_code", "status"):
        value = getattr(error, attr, None)
        if isinstance(value, int):
            return value

    response = getattr(error, "response", None)
    if response is not None:
        value = getattr(response, "status_code", None)
        if isinstance(value, int):
            return value

    body = getattr(error, "body", None)
    if isinstance(body, dict):
        for key in ("status", "status_code"):
            value = body.get(key)
            if isinstance(value, int):
                return value
    return None


def _parse_retry_after(value) -> float | None:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try:
            retry_at = parsedate_to_datetime(str(value))
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None

    return max(seconds, 0) if math.isfinite(seconds) else None


def retry_after_seconds(error: Exception) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if headers is not None:
        for key in ("retry-after", "Retry-After"):
            value = headers.get(key)
            if value:
                parsed = _parse_retry_after(value)
                if parsed is not None:
                    return parsed

    for attr in ("retry_after", "retry_after_ms"):
        value = getattr(error, attr, None)
        if value is not None:
            try:
                milliseconds = 1000 if attr.endswith("_ms") else 1
                parsed = _parse_retry_after(float(value) / milliseconds)
                if parsed is not None:
                    return parsed
            except (TypeError, ValueError):
                pass

    match = re.search(r"retry.{0,20}(?:after|in).{0,20}(\d+(?:\.\d+)?)", str(error), re.I)
    if match:
        return _parse_retry_after(match.group(1))
    return None


def is_transient_error(error: Exception) -> bool:
    status = _status_code(error)
    if status in (408, 429, 500, 502, 503, 504):
        return True

    name = type(error).__name__.lower()
    message = str(error).lower()
    transient_names = (
        "timeout",
        "timedout",
        "connection",
        "remoteprotocol",
        "ratelimit",
        "serviceunavailable",
        "internalserver",
    )
    return any(token in name for token in transient_names) or any(
        token in message for token in ("429", "rate limit", "too many requests", "timeout", "temporarily unavailable")
    )


def is_rate_limit_error(error: Exception) -> bool:
    return _status_code(error) == 429 or "429" in str(error) or "rate limit" in str(error).lower() or "too many requests" in str(error).lower()


def should_retry_error(error: Exception) -> bool:
    return is_transient_error(error) and not is_rate_limit_error(error)


def wait_for_retry(retry_state):
    error = retry_state.outcome.exception() if retry_state.outcome else None
    if error is not None:
        retry_after = retry_after_seconds(error)
        if retry_after is not None:
            return retry_after
    return wait_exponential(multiplier=2, min=2, max=30)(retry_state)


def run_with_retry(operation, operation_name: str = "operation", max_attempts: int = 2):
    @retry(
        retry=retry_if_exception(should_retry_error),
        wait=wait_for_retry,
        stop=stop_after_attempt(max_attempts),
        reraise=True,
    )
    def invoke():
        return operation()


    return invoke()
