import time
import logging
from enum import Enum
from typing import Dict

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpenError(Exception):
    """Raised when the circuit breaker is open and requests are rejected."""

    def __init__(self, provider: str, retry_after: float):
        self.provider = provider
        self.retry_after = retry_after
        super().__init__(
            f"Circuit breaker open for provider '{provider}'. "
            f"Retry after {retry_after:.1f}s"
        )


class CircuitBreaker:
    """Per-provider circuit breaker with three states: CLOSED, OPEN, HALF_OPEN."""

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: float = 0.0

    def allow_request(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            elapsed = time.time() - self.last_failure_time
            if elapsed >= self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                logger.info("Circuit breaker transitioning to HALF_OPEN")
                return True
            return False

        # HALF_OPEN: allow one probe request
        return True

    def record_success(self) -> None:
        if self.state == CircuitState.HALF_OPEN:
            logger.info("Circuit breaker probe succeeded, transitioning to CLOSED")
        self.state = CircuitState.CLOSED
        self.failure_count = 0

    def record_failure(self) -> None:
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            logger.warning("Circuit breaker probe failed, transitioning back to OPEN")
            return

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.warning(
                f"Circuit breaker tripped after {self.failure_count} consecutive failures"
            )

    @property
    def retry_after(self) -> float:
        if self.state != CircuitState.OPEN:
            return 0.0
        elapsed = time.time() - self.last_failure_time
        return max(0.0, self.recovery_timeout - elapsed)


class CircuitBreakerRegistry:
    """Manages per-provider circuit breakers with Prometheus gauge updates."""

    _STATE_VALUES = {"closed": 1.0, "half_open": 0.5, "open": 0.0}

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._breakers: Dict[str, CircuitBreaker] = {}

    def get(self, provider_name: str) -> CircuitBreaker:
        if provider_name not in self._breakers:
            self._breakers[provider_name] = CircuitBreaker(
                failure_threshold=self.failure_threshold,
                recovery_timeout=self.recovery_timeout,
            )
        return self._breakers[provider_name]

    def _update_gauge(self, provider_name: str) -> None:
        from src.utils.metrics import CIRCUIT_BREAKER_STATE

        breaker = self.get(provider_name)
        value = self._STATE_VALUES.get(breaker.state.value, 0.0)
        CIRCUIT_BREAKER_STATE.labels(provider=provider_name).set(value)

    def allow_request(self, provider_name: str) -> bool:
        result = self.get(provider_name).allow_request()
        self._update_gauge(provider_name)
        return result

    def record_success(self, provider_name: str) -> None:
        self.get(provider_name).record_success()
        self._update_gauge(provider_name)

    def record_failure(self, provider_name: str) -> None:
        self.get(provider_name).record_failure()
        self._update_gauge(provider_name)
