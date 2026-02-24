"""Storage utilities for saving collected data."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


class StorageManager:
    """Manages storage of collected data in various formats."""

    def __init__(self, base_dir: str = "data"):
        self.base_dir = Path(base_dir)
        self.raw_dir = self.base_dir / "raw"
        self.processed_dir = self.base_dir / "processed"
        self.metadata_dir = self.base_dir / "metadata"

        # Create directories
        for directory in [self.raw_dir, self.processed_dir, self.metadata_dir]:
            directory.mkdir(parents=True, exist_ok=True)

    def save_tabular(
        self,
        df: pd.DataFrame,
        name: str,
        source: str,
        processed: bool = False
    ) -> Path:
        """Save tabular data as Parquet."""
        base = self.processed_dir if processed else self.raw_dir / "tabular"
        base.mkdir(parents=True, exist_ok=True)

        filename = f"{source}_{name}_{datetime.now().strftime('%Y%m%d')}.parquet"
        filepath = base / filename

        df.to_parquet(filepath, index=False)
        return filepath

    def save_text(
        self,
        text: str,
        name: str,
        source: str,
        metadata: Optional[dict] = None
    ) -> Path:
        """Save text data with optional metadata."""
        text_dir = self.raw_dir / "text"
        text_dir.mkdir(parents=True, exist_ok=True)

        source_dir = text_dir / source
        source_dir.mkdir(parents=True, exist_ok=True)

        filepath = source_dir / f"{name}.txt"
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(text)

        if metadata:
            meta_filepath = source_dir / f"{name}_metadata.json"
            with open(meta_filepath, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2, default=str)

        return filepath

    def save_jsonl(
        self,
        records: list[dict],
        name: str,
        directory: str = "processed"
    ) -> Path:
        """Save records as JSONL file."""
        target_dir = self.processed_dir if directory == "processed" else self.raw_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        filepath = target_dir / f"{name}.jsonl"
        with open(filepath, "w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, default=str) + "\n")

        return filepath

    def load_jsonl(self, filepath: Path) -> list[dict]:
        """Load records from JSONL file."""
        records = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    records.append(json.loads(line))
        return records

    def save_image(
        self,
        image_data: bytes,
        name: str,
        source: str,
        project_id: str,
        image_type: str = "drawing"
    ) -> Path:
        """Save image data to appropriate directory."""
        image_dir = self.raw_dir / "images" / source / project_id
        image_dir.mkdir(parents=True, exist_ok=True)

        # Determine extension from name or default to png
        ext = Path(name).suffix or ".png"
        filepath = image_dir / f"{image_type}_{name}"

        with open(filepath, "wb") as f:
            f.write(image_data)

        return filepath

    def save_metadata(
        self,
        metadata: dict,
        name: str
    ) -> Path:
        """Save metadata dictionary."""
        filepath = self.metadata_dir / f"{name}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, default=str)
        return filepath

    def get_existing_projects(self, source: str) -> set[str]:
        """Get set of existing project IDs for incremental updates."""
        # Check processed data first
        projects_file = self.processed_dir / "projects.parquet"
        if projects_file.exists():
            df = pd.read_parquet(projects_file)
            if "source" in df.columns and "project_id" in df.columns:
                return set(df[df["source"] == source]["project_id"].tolist())
        return set()
