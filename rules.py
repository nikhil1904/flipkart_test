from dataclasses import dataclass

from models import Request, RateLimitResult
from strategies import Strategy
from constants import Scopes


@dataclass
class Rule:
    name: str
    strategy: Strategy
    scope: Scopes = Scopes.PER_KEY

    def evaluate(self, request: Request) -> RateLimitResult:
        allowed, remaining_quota, retry_after_ms = self.strategy.evaluate_request(request, self.scope)

        if allowed:
            return RateLimitResult.allowed(remaining_quota)
        else:
            return RateLimitResult.throttled(self.name, remaining_quota, retry_after_ms)

