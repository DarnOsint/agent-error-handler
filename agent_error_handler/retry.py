"""Retry logic with multiple backoff strategies."""

from __future__ import annotations

import asyncio
import functools
import logging
import random
import time
from typing import Any, Callable, Optional, Type, Tuple, Union

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class RetryConfig(BaseModel):
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    jitter: bool = True
    retryable_exceptions: Tuple[Type[BaseException], ...] = (Exception,)


class RetryManager:
    """Manages retry execution with configurable backoff strategies."""

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        jitter: bool = True,
        retryable_exceptions: Optional[Tuple[Type[BaseException], ...]] = None,
    ) -> None:
        self.config = RetryConfig(
            max_attempts=max_attempts,
            base_delay=base_delay,
            max_delay=max_delay,
            jitter=jitter,
            retryable_exceptions=retryable_exceptions or (Exception,),
        )
        self._on_retry_callbacks: list[Callable] = []

    # ------------------------------------------------------------------
    # Backoff calculators
    # ------------------------------------------------------------------

    @staticmethod
    def exponential(attempt: int, base_delay: float, max_delay: float) -> float:
        """Calculate exponential backoff delay."""
        delay = base_delay * (2 ** attempt)
        return min(delay, max_delay)

    @staticmethod
    def linear(attempt: int, base_delay: float, max_delay: float) -> float:
        """Calculate linear backoff delay."""
        delay = base_delay * (attempt + 1)
        return min(delay, max_delay)

    @staticmethod
    def jitter(delay: float) -> float:
        """Add random jitter to a delay value (full-jitter strategy)."""
        return random.uniform(0, delay)

    def max_attempts(self) -> int:
        """Return configured maximum attempts."""
        return self.config.max_attempts

    # ------------------------------------------------------------------
    # Core retry decorator
    # ------------------------------------------------------------------

    def retry_with_backoff(
        self,
        func: Optional[Callable] = None,
        *,
        strategy: str = "exponential",
    ) -> Callable:
        """Decorator that retries *func* on failure using the chosen strategy.

        Can be used with or without arguments::

            @retry.retry_with_backoff
            def my_func(): ...

            @retry.retry_with_backoff(strategy="linear")
            def my_func(): ...
        """

        def decorator(fn: Callable) -> Callable:
            if asyncio.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                    return await self._execute_async(fn, args, kwargs, strategy)
                return async_wrapper

            @functools.wraps(fn)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                return self._execute_sync(fn, args, kwargs, strategy)
            return sync_wrapper

        if func is not None:
            return decorator(func)
        return decorator

    # ------------------------------------------------------------------
    # Execution engines
    # ------------------------------------------------------------------

    def _get_delay(self, attempt: int, strategy: str) -> float:
        if strategy == "linear":
            delay = self.linear(attempt, self.config.base_delay, self.config.max_delay)
        else:
            delay = self.exponential(attempt, self.config.base_delay, self.config.max_delay)
        if self.config.jitter:
            delay = self.jitter(delay)
        return delay

    def _execute_sync(
        self,
        fn: Callable,
        args: tuple,
        kwargs: dict,
        strategy: str,
    ) -> Any:
        last_error: Optional[BaseException] = None
        for attempt in range(self.config.max_attempts):
            try:
                return fn(*args, **kwargs)
            except self.config.retryable_exceptions as exc:
                last_error = exc
                if attempt < self.config.max_attempts - 1:
                    delay = self._get_delay(attempt, strategy)
                    logger.warning(
                        "Attempt %d/%d failed (%s). Retrying in %.2fs ...",
                        attempt + 1,
                        self.config.max_attempts,
                        exc,
                        delay,
                    )
                    for cb in self._on_retry_callbacks:
                        cb(attempt, exc, delay)
                    time.sleep(delay)
        raise last_error  # type: ignore[misc]

    async def _execute_async(
        self,
        fn: Callable,
        args: tuple,
        kwargs: dict,
        strategy: str,
    ) -> Any:
        last_error: Optional[BaseException] = None
        for attempt in range(self.config.max_attempts):
            try:
                return await fn(*args, **kwargs)
            except self.config.retryable_exceptions as exc:
                last_error = exc
                if attempt < self.config.max_attempts - 1:
                    delay = self._get_delay(attempt, strategy)
                    logger.warning(
                        "Attempt %d/%d failed (%s). Retrying in %.2fs ...",
                        attempt + 1,
                        self.config.max_attempts,
                        exc,
                        delay,
                    )
                    for cb in self._on_retry_callbacks:
                        cb(attempt, exc, delay)
                    await asyncio.sleep(delay)
        raise last_error  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------

    def on_retry(self, callback: Callable) -> None:
        """Register a callback invoked before each retry sleep."""
        self._on_retry_callbacks.append(callback)
