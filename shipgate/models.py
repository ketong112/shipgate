"""ShipGate models: typed release verdicts."""

from typing import Literal

from pydantic import BaseModel, Field


class CheckResult(BaseModel):
    """One readiness check and its outcome."""

    name: str
    status: Literal["pass", "fail"]
    detail: str


class ReleaseVerdict(BaseModel):
    """Typed verdict for one project release check."""

    verdict: Literal["SHIP", "NO_SHIP"]
    version: str
    checks: list[CheckResult] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    summary: str
