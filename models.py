import time
from dataclasses import dataclass, field
from typing import Optional

from constants import Status


@dataclass
class Request:
    key: str
    cost: int

@dataclass
class RateLimitResult:
    status: Status
    evaluated_at: float | time
    throttled_by_rule: Optional[str] = None
    remaining_quota: int = 0
    retry_after_ms: int = 0

    @classmethod
    def allowed(cls, remaining_quota: int) -> 'RateLimitResult':
        return cls(Status.ALLOWED, time.time(), remaining_quota=remaining_quota)


    @classmethod
    def throttled(cls, rule: str, remaining_quota: int, retry_after_ms: int):
        return cls(Status.THROTTLED, time.time(), rule, remaining_quota, retry_after_ms)

