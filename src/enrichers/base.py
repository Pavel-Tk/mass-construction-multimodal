"""Abstract base enricher class."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import pandas as pd

from ..utils.logging import get_logger
from ..utils.storage import StorageManager


@dataclass
class EnrichmentResult:
    """Result of a data enrichment operation."""
    success: bool
    records_enriched: int
    enricher_name: str
    timestamp: datetime
    error_message: Optional[str] = None
    metadata: Optional[dict] = None


class BaseEnricher(ABC):
    """Abstract base class for all data enrichers."""

    def __init__(
        self,
        enricher_name: str,
        storage: StorageManager,
        rate_limit_delay: float = 1.0,
        max_retries: int = 3,
        timeout: int = 30
    ):
        self.enricher_name = enricher_name
        self.storage = storage
        self.rate_limit_delay = rate_limit_delay
        self.max_retries = max_retries
        self.timeout = timeout
        self.logger = get_logger(f"enrichers.{enricher_name}")

    @abstractmethod
    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich the provided DataFrame with additional features.

        Args:
            df: Input DataFrame with project data
            **kwargs: Additional enricher-specific parameters

        Returns:
            DataFrame with additional enrichment columns
        """
        pass

    @abstractmethod
    def get_feature_columns(self) -> list[str]:
        """
        Get the list of feature columns added by this enricher.

        Returns:
            List of column names added to the DataFrame
        """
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

    def save_enrichment_metadata(self, result: EnrichmentResult) -> None:
        """Save enrichment metadata to track what was enriched."""
        import json
        from pathlib import Path

        metadata_dir = Path(self.storage.base_dir) / "enriched" / "metadata"
        metadata_dir.mkdir(parents=True, exist_ok=True)

        metadata_file = metadata_dir / f"{self.enricher_name}_metadata.json"

        metadata = {
            "enricher_name": result.enricher_name,
            "success": result.success,
            "records_enriched": result.records_enriched,
            "timestamp": result.timestamp.isoformat(),
            "error_message": result.error_message,
            "additional_metadata": result.metadata or {}
        }

        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        self.logger.info(f"Saved enrichment metadata to {metadata_file}")
