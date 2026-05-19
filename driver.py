from typing import Dict, List, Any
import time
import sys
import os
from collections import deque

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models import Request
from service import RateLimiterBuilder


class RateLimiterDriver:
    def __init__(self):
        self.results: List[Dict[str, Any]] = []
        self.limiter = None
        self.window_seconds = None
        self.max_requests = None

    def build_sliding_window_limiter(self, name: str, max_requests: int, window_seconds: int):
        builder = RateLimiterBuilder(name)
        builder.add_sliding_window_rule(
            name=f"{name}-sliding-window",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )
        self.limiter = builder.build()
        self.window_seconds = window_seconds
        self.max_requests = max_requests
        return self.limiter

    def run_requests(self, keys: List[str], num_requests_per_key: int, cost: int = 1, interval_ms: int = 0, use_acquire: bool = False):
        if self.limiter is None:
            raise RuntimeError("Limiter is not built. Call build_sliding_window_limiter first.")

        self.results.clear()
        for i in range(num_requests_per_key):
            for key in keys:
                req = Request(key=key, cost=cost)
                result = self.limiter.acquire(req) if use_acquire else self.limiter.is_allowed(req)
                self.results.append({
                    "key": key,
                    "cost": cost,
                    "iteration": i,
                    "status": result.status.value,
                    "remaining_quota": result.remaining_quota,
                    "retry_after_ms": result.retry_after_ms,
                    "throttled_by_rule": result.throttled_by_rule,
                    "evaluated_at": result.evaluated_at,
                })
                if interval_ms > 0:
                    time.sleep(interval_ms / 1000.0)
        return self.results

    def run_sliding_window_log_scenario(self):
        if self.limiter is None:
            self.build_sliding_window_limiter(name="scenario", max_requests=5, window_seconds=10)
        # Shadow log to illustrate the sliding window content we expect, per key
        shadow_log = deque()
        t0 = time.time()

        def rel_time(ts: float) -> float:
            return round(ts - t0, 1)

        def sleep_until(offset_s: float):
            # Busy-wait with small sleeps to land close to the offset
            while True:
                dt = offset_s - (time.time() - t0)
                if dt <= 0:
                    break
                time.sleep(min(0.01, dt))

        def evict_shadow():
            cutoff_abs = time.time() - self.window_seconds
            evicted = []
            while shadow_log and shadow_log[0] <= cutoff_abs:
                evicted.append(rel_time(shadow_log.popleft()))
            return evicted

        def print_window_header(offset_s: float):
            # Use the scheduled offset to avoid drift in the header
            start = round(offset_s - self.window_seconds, 1)
            end = round(offset_s, 1)
            print(f"Time {offset_s}s:  window check [{start}s, {end}s]")

        def print_eviction_box(evicted: List[float], current_log_rel: List[float]):
            if not evicted:
                return
            print(f"   Evict: {', '.join(map(str, evicted))} (older than {round(current_log_rel[0]-0.0 if current_log_rel else round(time.time()-t0-self.window_seconds,1), 1)}s)      │")
            print(f"   log after eviction: {current_log_rel}    ")
            print(f"   count = {len(current_log_rel)}/{self.max_requests}                             │")

        def attempt(print_retry_formula: bool = False, now_offset: float = 0.0):
            evicted = evict_shadow()
            req = Request(key="userA", cost=1)
            res = self.limiter.is_allowed(req)
            allowed = res.status.value == 'ALLOWED'
            if allowed:
                shadow_log.append(time.time())
            rel_log = [rel_time(ts) for ts in list(shadow_log)]
            status_text = "ALLOWED" if allowed else "THROTTLED"
            print(f"  Request → {status_text}   log: {rel_log}               count={len(rel_log)}/{self.max_requests}")
            if (not allowed) and print_retry_formula and rel_log:
                oldest = rel_log[0]
                retry_ms = int((oldest + self.window_seconds - now_offset) * 1000)
                print(f"                      retryAfter = oldest({oldest}) + {self.window_seconds} - now({now_offset}) = {retry_ms}ms")
            return res

        # Narrative header
        print("Config: maxRequests=5, windowSeconds=10\n")
        print("Log = [] (timestamps of requests within the rolling window)\n")

        # Time 0s: two requests
        sleep_until(0.0)
        print_window_header(0.0)
        attempt(now_offset=0.0)
        attempt(now_offset=0.0)
        print()

        # Time 3s: one request
        sleep_until(3.0)
        print_window_header(3.0)
        attempt(now_offset=3.0)
        print()

        # Time 6s: three requests (3rd should throttle)
        sleep_until(6.0)
        print_window_header(6.0)
        attempt(now_offset=6.0)
        attempt(now_offset=6.0)
        attempt(print_retry_formula=True, now_offset=6.0)

        # Time 10.1s: three requests (3rd should throttle)
        sleep_until(10.1)
        print_window_header(10.1)
        # Show eviction box based on actual eviction
        evicted_list = evict_shadow()
        # Rebuild current rel log for printing box
        current_rel_log = [rel_time(ts) for ts in list(shadow_log)]
        print_eviction_box(evicted_list, current_rel_log)
        # Now perform the three attempts
        attempt(now_offset=10.1)
        attempt(now_offset=10.1)
        # For this block, do not print formula line (to match provided text)
        attempt(now_offset=10.1)
        print()

        # Time 13.1s: one request (should allow)
        sleep_until(13.1)
        print_window_header(13.1)
        evicted_list = evict_shadow()
        current_rel_log = [rel_time(ts) for ts in list(shadow_log)]
        print_eviction_box(evicted_list, current_rel_log)
        attempt(now_offset=13.1)


if __name__ == "__main__":
    # Allow running either the generic demo or the specific scenario via CLI flag
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["sliding_log"], default="sliding_log", help="Run a specific scenario demo")
    args = parser.parse_args()

    driver = RateLimiterDriver()
    if args.scenario == "sliding_log":
        driver.build_sliding_window_limiter(name="demo", max_requests=5, window_seconds=10)
        driver.run_sliding_window_log_scenario()
    else:
        # Default demo: allow 5 requests per 10 seconds per key
        driver.build_sliding_window_limiter(name="demo", max_requests=5, window_seconds=10)
        out = driver.run_requests(keys=["userA", "userB"], num_requests_per_key=8, interval_ms=100)
        for row in out:
            print(row)
