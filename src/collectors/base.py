"""Abstract base collector class."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from ..utils.logging import get_logger
from ..utils.storage import StorageManager


@dataclass
class CollectionResult:
    """Result of a data collection operation."""
    success: bool
    records_collected: int
    source: str
    timestamp: datetime
    error_message: Optional[str] = None
    metadata: Optional[dict] = None


class BaseCollector(ABC):
    """Abstract base class for all data collectors."""

    def __init__(
        self,
        source_name: str,
        storage: StorageManager,
        rate_limit_delay: float = 1.5,
        max_retries: int = 3,
        timeout: int = 30
    ):
        self.source_name = source_name
        self.storage = storage
        self.rate_limit_delay = rate_limit_delay
        self.max_retries = max_retries
        self.timeout = timeout
        self.logger = get_logger(f"collectors.{source_name}")

    @abstractmethod
    def collect(self, **kwargs) -> CollectionResult:
        """Collect data from the source."""
        pass

    @abstractmethod
    def get_project_data(self, raw_record: dict) -> dict:
        """Transform a raw record into standardized project data."""
        pass

    def _handle_rate_limit(self):
        """Pause to respect rate limits."""
        import time
        time.sleep(self.rate_limit_delay)

    def _retry_request(self, request_func, *args, **kwargs) -> Optional[Any]:
        """Execute a request with retry logic."""
        import time

        last_exception = None
        for attempt in range(self.max_retries):
            try:
                return request_func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                wait_time = self.rate_limit_delay * (2 ** attempt)
                self.logger.warning(
                    f"Request failed (attempt {attempt + 1}/{self.max_retries}): {e}. "
                    f"Retrying in {wait_time}s..."
                )
                time.sleep(wait_time)

        self.logger.error(f"All retries exhausted: {last_exception}")
        return None

    def save_raw_data(self, data: list[dict], name: str) -> None:
        """Save raw collected data."""
        self.storage.save_jsonl(data, f"{self.source_name}_{name}", directory="raw")
