# Agent Error Handler

## 💖 Support This Project — Donations Keep It Free!

If you find this project useful, please consider supporting its development:

**BTC:** `bc1pzwa89e05x3ym25729tdduc0t77ktpe2xf24mwlw6ryamx3dz6v9q478eul`

**SOL:** `DScse4Skd1JpW3sc7RrdMeJdZVkUpXw6X98B28Uv9Gmp`

---

Intelligent error handling and recovery for AI agents — auto-retry, fallback chains, error classification, and self-healing.

## Features

- **Smart Retry Logic** — Exponential backoff, linear delay, jitter, and configurable max attempts
- **Error Classification** — Automatically classify errors as retryable, fatal, or by category (network, auth, rate-limit, validation, unknown)
- **Fallback Chains** — Define ordered fallback strategies that execute sequentially when primary actions fail
- **Self-Healing Recovery** — Checkpoint state, auto-recover from failures, and rollback when needed
- **Error Reporting** — Aggregate errors, track trends over time, and export to JSON

## Installation

```bash
pip install -r requirements.txt
```

## Quick Start

### Retry with Backoff

```python
from agent_error_handler import RetryManager

retry = RetryManager(max_attempts=3, base_delay=1.0)

@retry.retry_with_backoff
def call_api():
    # your unreliable API call here
    ...
```

### Fallback Chains

```python
from agent_error_handler import FallbackChain

chain = FallbackChain()
chain.add_fallback("primary", primary_action)
chain.add_fallback("secondary", secondary_action)
chain.add_fallback("cache", cache_lookup)

result = chain.execute()
```

### Error Classification

```python
from agent_error_handler import ErrorClassifier

classifier = ErrorClassifier()

error = ConnectionError("timeout")
print(classifier.classify(error))       # "network"
print(classifier.is_retryable(error))   # True
print(classifier.is_fatal(error))       # False
```

### Recovery & Checkpointing

```python
from agent_error_handler import RecoveryManager

recovery = RecoveryManager()
recovery.checkpoint("step_1", {"data": current_state})

try:
    risky_operation()
except Exception:
    state = recovery.rollback("step_1")
    recovery.auto_recover(state)
```

### Error Reporting

```python
from agent_error_handler import ErrorReporter

reporter = ErrorReporter()
reporter.report(error, context={"agent": "scraper-01"})

trends = reporter.get_trends()
print(reporter.to_json())
```

## Architecture

```
agent_error_handler/
├── __init__.py        # Public API exports
├── handler.py         # Central ErrorHandler orchestrator
├── retry.py           # RetryManager with backoff strategies
├── classifier.py      # ErrorClassifier for error categorization
├── fallback.py        # FallbackChain for ordered fallback execution
├── recovery.py        # RecoveryManager for checkpointing & rollback
└── reporter.py        # ErrorReporter for aggregation & trends
```

## License

MIT License — see [LICENSE](LICENSE) for details.
