"""Self-healing recovery with checkpoint and rollback support."""

from __future__ import annotations

import copy
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class Checkpoint(BaseModel):
    label: str
    state: Any
    created_at: str

    class Config:
        arbitrary_types_allowed = True


class RecoveryManager:
    """Manages state checkpoints, rollback, and automatic recovery."""

    def __init__(self) -> None:
        self._checkpoints: Dict[str, Checkpoint] = {}
        self._recovery_handlers: Dict[str, Callable[..., Any]] = {}
        self._history: List[dict] = []

    # ------------------------------------------------------------------
    # Checkpoint & rollback
    # ------------------------------------------------------------------

    def checkpoint(self, label: str, state: Any) -> None:
        """Save a deep copy of *state* under *label*."""
        cp = Checkpoint(
            label=label,
            state=copy.deepcopy(state),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._checkpoints[label] = cp
        self._history.append({"action": "checkpoint", "label": label, "at": cp.created_at})
        logger.info("Checkpoint '%s' saved.", label)

    def rollback(self, label: str) -> Any:
        """Restore and return the state stored at *label*.

        Raises ``KeyError`` if the checkpoint does not exist.
        """
        if label not in self._checkpoints:
            raise KeyError(f"No checkpoint named '{label}'")
        state = copy.deepcopy(self._checkpoints[label].state)
        self._history.append({
            "action": "rollback",
            "label": label,
            "at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info("Rolled back to checkpoint '%s'.", label)
        return state

    def get_state(self, label: Optional[str] = None) -> Any:
        """Return the stored state for *label*, or the most recent checkpoint."""
        if label is not None:
            if label not in self._checkpoints:
                raise KeyError(f"No checkpoint named '{label}'")
            return copy.deepcopy(self._checkpoints[label].state)
        if not self._checkpoints:
            return None
        latest = max(self._checkpoints.values(), key=lambda c: c.created_at)
        return copy.deepcopy(latest.state)

    # ------------------------------------------------------------------
    # Auto-recovery
    # ------------------------------------------------------------------

    def register_recovery(self, error_type: str, handler: Callable[..., Any]) -> None:
        """Register a recovery handler for a given error type string."""
        self._recovery_handlers[error_type] = handler

    def auto_recover(
        self,
        error: BaseException,
        *,
        error_type: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Attempt automatic recovery for *error*.

        Looks up a registered handler by *error_type* (or the exception
        class name) and invokes it.  Returns the handler's result, or
        re-raises if no handler matches.
        """
        etype = error_type or type(error).__name__
        handler = self._recovery_handlers.get(etype)
        if handler is None:
            logger.error("No recovery handler for '%s'.", etype)
            raise error

        logger.info("Auto-recovering from '%s' ...", etype)
        self._history.append({
            "action": "auto_recover",
            "error_type": etype,
            "at": datetime.now(timezone.utc).isoformat(),
        })
        return handler(error, **(context or {}))

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def checkpoints(self) -> List[str]:
        return list(self._checkpoints.keys())

    @property
    def history(self) -> List[dict]:
        return list(self._history)
