"""Fallback chain execution — try ordered alternatives until one succeeds."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class _FallbackEntry:
    name: str
    fn: Callable[..., Any]
    kwargs: Dict[str, Any] = field(default_factory=dict)


class FallbackChainExhaustedError(Exception):
    """Raised when every fallback in the chain has failed."""

    def __init__(self, errors: List[tuple[str, Exception]]) -> None:
        self.errors = errors
        names = ", ".join(name for name, _ in errors)
        super().__init__(f"All fallbacks failed: [{names}]")


class FallbackChain:
    """An ordered chain of callable fallbacks.

    Fallbacks are tried in insertion order.  The first one to succeed
    provides the return value.  If every fallback fails, the
    ``on_all_failed`` hook fires (if set) and
    :class:`FallbackChainExhaustedError` is raised.
    """

    def __init__(self) -> None:
        self._chain: List[_FallbackEntry] = []
        self._on_all_failed_hook: Optional[Callable[[List[tuple[str, Exception]]], Any]] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_fallback(
        self,
        name: str,
        fn: Callable[..., Any],
        **kwargs: Any,
    ) -> "FallbackChain":
        """Append a named fallback to the chain. Returns *self* for chaining."""
        self._chain.append(_FallbackEntry(name=name, fn=fn, kwargs=kwargs))
        return self

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        """Run through the chain and return the first successful result.

        Extra positional/keyword arguments are forwarded to each fallback
        callable.
        """
        errors: List[tuple[str, Exception]] = []

        for entry in self._chain:
            merged_kwargs = {**entry.kwargs, **kwargs}
            try:
                result = entry.fn(*args, **merged_kwargs)
                logger.info("Fallback '%s' succeeded.", entry.name)
                return result
            except Exception as exc:
                logger.warning("Fallback '%s' failed: %s", entry.name, exc)
                errors.append((entry.name, exc))

        # Every fallback failed
        if self._on_all_failed_hook is not None:
            try:
                return self._on_all_failed_hook(errors)
            except Exception:
                pass  # hook itself failed — fall through to raise

        raise FallbackChainExhaustedError(errors)

    def on_all_failed(self, hook: Callable[[List[tuple[str, Exception]]], Any]) -> None:
        """Register a callback invoked when every fallback has failed.

        The hook receives the list of ``(name, exception)`` pairs.  If it
        returns a value without raising, that value is used as the result
        of :meth:`execute`.
        """
        self._on_all_failed_hook = hook

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self._chain)

    def __repr__(self) -> str:
        names = [e.name for e in self._chain]
        return f"FallbackChain({names!r})"
