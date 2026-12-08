"""ShipGate: a release readiness agent built on the OpenMinion SDK."""

from shipgate.agent import DEFAULT_MODEL, run_release_check
from shipgate.models import CheckResult, ReleaseVerdict

__all__ = [
    "DEFAULT_MODEL",
    "CheckResult",
    "ReleaseVerdict",
    "run_release_check",
]
