import threading
import time
from typing import List

from constants import Mode, Status
from models import Request, RateLimitResult
from rules import Rule
from strategies import SlidingWindowStrategy


class RateLimiter:
    def __init__(self, name: str, mode: Mode= Mode.NON_BLOCKING, max_wait_time_ms: int = 10000):
        self.name = name
        self.mode = mode
        self.max_wait_time_ms = max_wait_time_ms
        self.rules: List[Rule] = []
        self._lock = threading.RLock()

    def add_rule(self, rule: Rule):
        with self._lock:
            self.rules.append(rule)
        return self

    def is_allowed(self, request:Request):
        return self._evaluate_request(request, blocking=False)

    def acquire(self, request:Request):
        blocking = self.mode == Mode.BLOCKING
        return self._evaluate_request(request, blocking=blocking)

    def _evaluate_request(self, request: Request, blocking: bool) -> RateLimitResult:
        if blocking:
            return self._blocking_evaluate(request)
        else:
            return self._non_blocking_evaluate(request)

    def _non_blocking_evaluate(self, request: Request) -> RateLimitResult:
        with self._lock:
            min_remaining_quota = float('inf')
            max_retry_after = 0
            failing_rule = None
            for rule in self.rules:
                result = rule.evaluate(request)
                if result.status == Status.THROTTLED:
                    if failing_rule is None:
                        failing_rule = rule.name
                        max_retry_after = result.retry_after_ms
                    min_remaining_quota = min(min_remaining_quota, result.remaining_quota)
                    max_retry_after = max(max_retry_after, result.retry_after_ms)
            if failing_rule is None:
                if min_remaining_quota == float('inf'):
                    final_result = RateLimitResult.allowed(0)
                else:
                    final_result = RateLimitResult.allowed(int(min_remaining_quota))
            else:
                final_result = RateLimitResult.throttled(failing_rule, int(min_remaining_quota) if min_remaining_quota != float('inf') else 0, max_retry_after)
        return final_result

    def _blocking_evaluate(self, request: Request) -> RateLimitResult:
        start_time = time.time()
        timeout = self.max_wait_time_ms / 1000
        while True:
            result = self._non_blocking_evaluate(request)
            if result.status == Status.ALLOWED:
                return result
            elapsed_time = time.time() - start_time
            if elapsed_time > timeout:
                return result
            remaining_time = int((timeout - elapsed_time)*1000)
            wait_time = min(remaining_time, result.retry_after_ms)
            if wait_time <= 0:
                return result

            time.sleep(wait_time / 1000.0)

    def cleanup_stale_state(self, max_age_seconds: int = 3600):
        with self._lock:
            for rule in self.rules:
                rule.strategy.cleanup(max_age_seconds=max_age_seconds)


class RateLimiterBuilder:
    def __init__(self, name: str):
        self.name = name
        self.mode = Mode.NON_BLOCKING
        self.max_wait_time_ms = 5000
        self.rules: List[Rule] = []

    def with_mode(self, mode: Mode):
        self.mode = mode
        return self

    def with_max_wait_time_ms(self, max_wait_time_ms: int):
        self.max_wait_time_ms = max_wait_time_ms

    def add_sliding_window_rule(self, name: str, max_requests: int, window_seconds: int):
        strategy = SlidingWindowStrategy(name, max_requests=max_requests, window_seconds=window_seconds)
        rule = Rule(name, strategy)
        self.rules.append(rule)
        return self

    def build(self):
        limiter = RateLimiter(self.name, self.mode, self.max_wait_time_ms)
        for rule in self.rules:
            limiter.add_rule(rule)
        return limiter
