"""Error classification engine for categorizing and triaging exceptions."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional, Type

from pydantic import BaseModel


class ErrorCategory(str, Enum):
    NETWORK = "network"
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    VALIDATION = "validation"
    TIMEOUT = "timeout"
    RESOURCE = "resource"
    PERMISSION = "permission"
    FATAL = "fatal"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    category: ErrorCategory
    retryable: bool
    fatal: bool
    confidence: float
    suggestion: str


# Default mapping of exception types to categories
_DEFAULT_RULES: Dict[Type[Exception], ErrorCategory] = {
    ConnectionError: ErrorCategory.NETWORK,
    ConnectionRefusedError: ErrorCategory.NETWORK,
    ConnectionResetError: ErrorCategory.NETWORK,
    BrokenPipeError: ErrorCategory.NETWORK,
    TimeoutError: ErrorCategory.TIMEOUT,
    PermissionError: ErrorCategory.PERMISSION,
    FileNotFoundError: ErrorCategory.RESOURCE,
    MemoryError: ErrorCategory.FATAL,
    SystemExit: ErrorCategory.FATAL,
    KeyboardInterrupt: ErrorCategory.FATAL,
    ValueError: ErrorCategory.VALIDATION,
    TypeError: ErrorCategory.VALIDATION,
    KeyError: ErrorCategory.VALIDATION,
    IndexError: ErrorCategory.VALIDATION,
}

# Keyword patterns matched against the error message string
_KEYWORD_PATTERNS: Dict[str, ErrorCategory] = {
    "timeout": ErrorCategory.TIMEOUT,
    "timed out": ErrorCategory.TIMEOUT,
    "rate limit": ErrorCategory.RATE_LIMIT,
    "too many requests": ErrorCategory.RATE_LIMIT,
    "429": ErrorCategory.RATE_LIMIT,
    "throttl": ErrorCategory.RATE_LIMIT,
    "unauthorized": ErrorCategory.AUTH,
    "forbidden": ErrorCategory.AUTH,
    "401": ErrorCategory.AUTH,
    "403": ErrorCategory.AUTH,
    "authentication": ErrorCategory.AUTH,
    "token expired": ErrorCategory.AUTH,
    "connection refused": ErrorCategory.NETWORK,
    "dns": ErrorCategory.NETWORK,
    "network": ErrorCategory.NETWORK,
    "ssl": ErrorCategory.NETWORK,
    "eof": ErrorCategory.NETWORK,
}

_RETRYABLE_CATEGORIES = {
    ErrorCategory.NETWORK,
    ErrorCategory.TIMEOUT,
    ErrorCategory.RATE_LIMIT,
}

_FATAL_CATEGORIES = {
    ErrorCategory.FATAL,
}

_SUGGESTIONS: Dict[ErrorCategory, str] = {
    ErrorCategory.NETWORK: "Check connectivity and retry with backoff.",
    ErrorCategory.AUTH: "Refresh credentials or API keys.",
    ErrorCategory.RATE_LIMIT: "Back off and retry after the rate-limit window.",
    ErrorCategory.VALIDATION: "Fix the input data before retrying.",
    ErrorCategory.TIMEOUT: "Increase timeout or retry with exponential backoff.",
    ErrorCategory.RESOURCE: "Verify the resource exists and path is correct.",
    ErrorCategory.PERMISSION: "Check file/resource permissions.",
    ErrorCategory.FATAL: "This error is unrecoverable. Alert an operator.",
    ErrorCategory.UNKNOWN: "Inspect the error manually; no automatic strategy available.",
}


class ErrorClassifier:
    """Classifies exceptions into actionable categories."""

    def __init__(
        self,
        custom_rules: Optional[Dict[Type[Exception], ErrorCategory]] = None,
        custom_keywords: Optional[Dict[str, ErrorCategory]] = None,
    ) -> None:
        self._rules: Dict[Type[Exception], ErrorCategory] = {**_DEFAULT_RULES}
        self._keywords: Dict[str, ErrorCategory] = {**_KEYWORD_PATTERNS}
        if custom_rules:
            self._rules.update(custom_rules)
        if custom_keywords:
            self._keywords.update(custom_keywords)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def classify(self, error: BaseException) -> ClassificationResult:
        """Return a full classification result for *error*."""
        category, confidence = self._resolve_category(error)
        return ClassificationResult(
            category=category,
            retryable=category in _RETRYABLE_CATEGORIES,
            fatal=category in _FATAL_CATEGORIES,
            confidence=confidence,
            suggestion=_SUGGESTIONS.get(category, _SUGGESTIONS[ErrorCategory.UNKNOWN]),
        )

    def is_retryable(self, error: BaseException) -> bool:
        """Return ``True`` if the error is safe to retry."""
        return self.classify(error).retryable

    def is_fatal(self, error: BaseException) -> bool:
        """Return ``True`` if the error is unrecoverable."""
        return self.classify(error).fatal

    def get_category(self, error: BaseException) -> ErrorCategory:
        """Return just the :class:`ErrorCategory`."""
        return self.classify(error).category

    def add_rule(self, exc_type: Type[Exception], category: ErrorCategory) -> None:
        """Register a custom exception-type rule."""
        self._rules[exc_type] = category

    def add_keyword(self, keyword: str, category: ErrorCategory) -> None:
        """Register a custom keyword pattern."""
        self._keywords[keyword.lower()] = category

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve_category(self, error: BaseException) -> tuple[ErrorCategory, float]:
        # 1. Direct type match (highest confidence)
        for exc_type, cat in self._rules.items():
            if isinstance(error, exc_type):
                return cat, 1.0

        # 2. Keyword match on message string
        msg = str(error).lower()
        for keyword, cat in self._keywords.items():
            if keyword in msg:
                return cat, 0.8

        # 3. Check MRO for broader matches
        for cls in type(error).__mro__:
            if cls in self._rules:
                return self._rules[cls], 0.6

        return ErrorCategory.UNKNOWN, 0.3
