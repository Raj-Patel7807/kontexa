"""Asynchronous retry logic with exponential backoff and jitter for transient provider failures."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from kontexa.ai.exceptions import AIProviderError

logger = logging.getLogger(__name__)


async def execute_with_retry[T](
    operation: Callable[[], Awaitable[T]],
    max_retries: int = 3,
    backoff_factor: float = 1.5,
    initial_delay: float = 0.5,
    max_delay: float = 10.0,
    operation_name: str = "ai_operation",
) -> T:
    """Execute an asynchronous operation with exponential backoff and jitter for transient errors.

    Args:
        operation: Async zero-argument callable to invoke.
        max_retries: Maximum number of retry attempts before propagating the error.
        backoff_factor: Multiplier applied to delay after each retry.
        initial_delay: Initial sleep duration in seconds for the first retry.
        max_delay: Maximum sleep duration in seconds between retries.
        operation_name: Diagnostic identifier for structured logging.

    Returns:
        T: Successful result from the operation callable.

    Raises:
        AIProviderError: Re-raises immediately on non-retryable errors or once
            max_retries are exhausted.
    """
    attempt = 0
    while True:
        try:
            return await operation()
        except AIProviderError as exc:
            if not exc.retryable or attempt >= max_retries:
                logger.error(
                    "AI operation '%s' failed permanently (attempt %d/%d, retryable=%s): %s",
                    operation_name,
                    attempt + 1,
                    max_retries + 1,
                    exc.retryable,
                    exc.internal_message,
                )
                raise exc

            attempt += 1
            # Respect retry-after if provided by rate limiter
            retry_after = getattr(exc, "retry_after_seconds", None)
            if retry_after is not None and 0 < retry_after <= max_delay:
                delay = float(retry_after)
            else:
                calculated_delay = initial_delay * (backoff_factor ** (attempt - 1))
                jitter = random.uniform(0.0, 0.25 * calculated_delay)  # noqa: S311
                delay = min(max_delay, calculated_delay + jitter)

            logger.warning(
                "Transient AI error during '%s' (attempt %d/%d). Retrying in %.2fs: %s",
                operation_name,
                attempt,
                max_retries,
                delay,
                exc.internal_message,
            )
            await asyncio.sleep(delay)
        except Exception as exc:
            # If an unmapped timeout or network error occurred, treat as retryable once
            if attempt < max_retries and (
                "timeout" in str(exc).lower() or "connect" in str(exc).lower()
            ):
                attempt += 1
                delay = min(max_delay, initial_delay * (backoff_factor ** (attempt - 1)))
                logger.warning(
                    "Unmapped network error during '%s' (attempt %d/%d). Retrying in %.2fs: %s",
                    operation_name,
                    attempt,
                    max_retries,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)
            else:
                raise exc
