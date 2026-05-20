"""Background workers for the engine.

Workers are opt-in — production deployments run them as separate processes
or threads alongside the engine MCP server. The demo doesn't auto-start
any workers; production-style scheduling is the operator's call.

Shipped today:

- :mod:`closegate_engine.workers.outbox` — drain queued outbox events with
  exponential backoff + dead-letter handling.
- :mod:`closegate_engine.workers.aged_exception` — escalate exceptions
  sitting in ``EXCEPTION`` state past the configured business-day threshold
  from ``policy.yaml``.
- :mod:`closegate_engine.workers.recovery_sweeper` — at startup, release
  stale advisory locks left behind by crashed workflow runs and write a
  ``WORKFLOW_RECOVERED`` audit row for each.
"""

from closegate_engine.workers.aged_exception import AgedExceptionSweeper
from closegate_engine.workers.outbox import OutboxWorker
from closegate_engine.workers.recovery_sweeper import RecoverySweeper

__all__ = [
    "AgedExceptionSweeper",
    "OutboxWorker",
    "RecoverySweeper",
]
