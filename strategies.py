import threading
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict

from constants import Scopes, StrategyType
from models import Request


class Strategy(ABC):
    def __init__(self, name: str, **params):
        self.name = name
        self.params = params
        self._lock = threading.RLock()
        self._per_key_state: Dict[str, Any] = {}
        self._global_state: Any = None
        self._initialize_state()

    @abstractmethod
    def _initialize_state(self):
        pass

    def _evaluate_request(self, state: Any, request: Request):
        pass

    def evaluate_request(self, request: Request, scope: Scopes):
        with self._lock:
            if scope == Scopes.GLOBAL:
                if self._global_state is None:
                    self._global_state = self._create_new_state()
                return self._evaluate_request(self._global_state, request)
            else:
                if request.key not in self._per_key_state:
                    self._per_key_state[request.key] = self._create_new_state()
                return self._evaluate_request(self._per_key_state[request.key], request)

    @abstractmethod
    def _create_new_state(self):
        pass

    def cleanup(self, max_age_seconds: int = 3600):
        current_time = time.time()
        with self._lock:
            stale_keys = []
            self._global_state = None
            for key, state in self._per_key_state.items():
                if hasattr(state, 'last_access') and (current_time - state.last_access) > max_age_seconds:
                    stale_keys.append(key)
            for key in stale_keys:
                del self._per_key_state[key]
                print(f"Removed stale state for key: {key}")

@dataclass
class SlidingWindowState:
    state_log: deque = field(default_factory=deque)
    last_access: float = field(default_factory=time.time)


class SlidingWindowStrategy(Strategy):
    def _initialize_state(self):
        self.max_requests = self.params["max_requests"]
        self.window_seconds = self.params["window_seconds"]

    def _create_new_state(self):
        current_time = time.time()
        return SlidingWindowState(state_log=deque(), last_access=current_time)

    def _evaluate_request(self, state: SlidingWindowState, request: Request):
        current_time = time.time()
        state.last_access = current_time
        window_start = current_time - self.window_seconds
        while state.state_log and state.state_log[0] <= window_start:
            state.state_log.popleft()
        current_count = len(state.state_log)
        if current_count + request.cost <= self.max_requests:
            for _ in range(request.cost):
                state.state_log.append(current_time)
            remaining = self.max_requests - (current_count + request.cost)
            return True, remaining, 0
        else:
            if state.state_log:
                oldest_entry = state.state_log[0]
                retry_after_ms = int((oldest_entry + self.window_seconds) * 1000 - current_time * 1000)
                retry_after_ms = max(retry_after_ms, 0)
            else:
                retry_after_ms = 0

            remaining = max(0, self.max_requests - current_count)
            return False, remaining, retry_after_ms

class FixedWindowStrategy(Strategy):
    #TODO
    pass

class TokenBucketStrategy(Strategy):
    #TODO
    pass


def create_strategy(strategy_type: StrategyType, name:str,  **params):
    strategies = {
        StrategyType.SLIDING_WINDOW: SlidingWindowStrategy,
    }
    if strategy_type not in strategies:
        raise ValueError(f"Unsupported strategy type: {strategy_type}")
    return strategies[strategy_type](name, **params)

