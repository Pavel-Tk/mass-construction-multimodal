"""Tabular data processing and normalization."""

import re
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np

from ..utils.logging import get_logger
from ..utils.storage import StorageManager


# Standard schema for project data
PROJECT_SCHEMA = {
    "project_id": "string",
    "source": "string",
    "project_name": "string",
    "description": "string",
    "project_type": "string",
    "location_address": "string",
    "location_city": "string",
    "location_state": "string",
    "location_zip": "string",
    "engineer_estimate": "float64",
    "bid_opening_date": "datetime64[ns]",
    "award_date": "datetime64[ns]",
    "award_amount": "float64",
    "winning_bidder": "string",
    "status": "string",
}

# Document-related fields (added for Sprint 2)
DOCUMENT_FIELDS = {
    "document_text": "string",
    "document_page_count": "int64",
    "drawing_images": "string",  # Pipe-separated list of paths
    "has_documents": "bool",
    "document_ids": "string",  # Pipe-separated list of document IDs
}


class TabularProcessor:
    """Process and normalize tabular project data."""

    def __init__(self, storage: StorageManager):
        self.storage = storage
        self.logger = get_logger("processors.tabular")

    def normalize_projects(self, df: pd.DataFrame, source: str) -> pd.DataFrame:
        """
        Normalize a DataFrame to the standard project schema.

        Args:
            df: Raw DataFrame from a collector
            source: Source name for logging

        Returns:
            Normalized DataFrame with standard columns
        """
        self.logger.info(f"Normalizing {len(df)} records from {source}")

        # Create normalized DataFrame
        normalized = pd.DataFrame()

        # Map project_id
        normalized["project_id"] = self._ensure_column(df, "project_id", "")

        # Map source
        normalized["source"] = source

        # Map project_name
        normalized["project_name"] = self._map_project_name(df)

        # Map description
        normalized["description"] = self._map_description(df)

        # Map project_type
        normalized["project_type"] = self._map_project_type(df)

        # Map location fields
        normalized["location_address"] = self._ensure_column(df, "location_address", "")
        normalized["location_city"] = self._ensure_column(df, "location_city", "")
        normalized["location_state"] = self._ensure_column(df, "location_state", "MA")
        normalized["location_zip"] = self._ensure_column(df, "location_zip", "")

        # Map numeric fields
        normalized["engineer_estimate"] = self._parse_amount(df.get("engineer_estimate"))
        normalized["award_amount"] = self._parse_amount(df.get("award_amount", df.get("permit_value")))

        # Map date fields
        normalized["bid_opening_date"] = self._parse_date(df.get("bid_opening_date", df.get("bid_date")))
        normalized["award_date"] = self._parse_date(df.get("award_date", df.get("permit_date")))

        # Map bidder
        normalized["winning_bidder"] = self._ensure_column(
            df, "winning_bidder", df.get("contractor", pd.Series([""] * len(df)))
        )

        # Map status
        normalized["status"] = self._map_status(df)

        return normalized

    def _ensure_column(self, df: pd.DataFrame, col_name: str, default) -> pd.Series:
        """Ensure a column exists, creating with default if not."""
        if col_name in df.columns:
            return df[col_name].fillna("")
        if isinstance(default, pd.Series):
            return default.fillna("")
        return pd.Series([default] * len(df))

    def _map_project_name(self, df: pd.DataFrame) -> pd.Series:
        """Map project name from various possible columns."""
        for col in ["project_name", "title", "name", "description"]:
            if col in df.columns:
                return df[col].fillna("")
        return pd.Series([""] * len(df))

    def _map_description(self, df: pd.DataFrame) -> pd.Series:
        """Map description from various possible columns."""
        for col in ["description", "project_description", "scope", "details"]:
            if col in df.columns:
                return df[col].fillna("")
        return pd.Series([""] * len(df))

    def _map_project_type(self, df: pd.DataFrame) -> pd.Series:
        """Map project type, inferring if necessary."""
        if "project_type" in df.columns:
            return df["project_type"].fillna("unknown")

        # Try to infer from NAICS code
        if "naics_code" in df.columns:
            return df["naics_code"].apply(self._infer_type_from_naics)

        return pd.Series(["unknown"] * len(df))

    def _infer_type_from_naics(self, naics_code) -> str:
        """Infer project type from NAICS code."""
        if pd.isna(naics_code):
            return "unknown"

        code = str(naics_code)
        if code.startswith("236"):
            return "building"
        elif code.startswith("237"):
            return "heavy_civil"
        elif code.startswith("238"):
            return "specialty_trade"
        else:
            return "construction"

    def _parse_amount(self, series: Optional[pd.Series]) -> pd.Series:
        """Parse monetary amounts to float."""
        if series is None:
            return pd.Series([np.nan] * len(series) if series is not None else [])

        def clean_amount(val):
            if pd.isna(val):
                return np.nan
            try:
                # Remove currency symbols and commas
                cleaned = re.sub(r"[^\d.-]", "", str(val))
                return float(cleaned) if cleaned else np.nan
            except (ValueError, TypeError):
                return np.nan

        return series.apply(clean_amount)

    def _parse_date(self, series: Optional[pd.Series]) -> pd.Series:
        """Parse dates to datetime."""
        if series is None:
            return pd.Series([pd.NaT] * len(series) if series is not None else [])

        def parse_single_date(val):
            if pd.isna(val):
                return pd.NaT

            val_str = str(val)

            # Try common formats
            formats = [
                "%Y-%m-%d",
                "%m/%d/%Y",
                "%d/%m/%Y",
                "%Y/%m/%d",
                "%B %d, %Y",
                "%b %d, %Y",
            ]

            for fmt in formats:
                try:
                    return pd.to_datetime(val_str, format=fmt)
                except:
                    continue

            # Fall back to pandas parser
            try:
                return pd.to_datetime(val_str)
            except:
                return pd.NaT

        return series.apply(parse_single_date)

    def _map_status(self, df: pd.DataFrame) -> pd.Series:
        """Normalize status values."""
        if "status" not in df.columns:
            return pd.Series(["unknown"] * len(df))

        status_map = {
            "open": "open",
            "bidding": "open",
            "active": "open",
            "closed": "closed",
            "awarded": "awarded",
            "award": "awarded",
            "complete": "completed",
            "completed": "completed",
            "cancelled": "cancelled",
            "canceled": "cancelled",
            "withdrawn": "cancelled",
        }

        def normalize_status(val):
            if pd.isna(val):
                return "unknown"
            return status_map.get(str(val).lower(), "unknown")

        return df["status"].apply(normalize_status)

    def merge_sources(
        self,
        dataframes: dict[str, pd.DataFrame],
        output_path: Optional[Path] = None
    ) -> pd.DataFrame:
        """
        Merge data from multiple sources into unified dataset.

        Args:
            dataframes: Dict mapping source names to their DataFrames
            output_path: Optional path to save merged data

        Returns:
            Merged DataFrame
        """
        all_projects = []

        for source, df in dataframes.items():
            normalized = self.normalize_projects(df, source)
            all_projects.append(normalized)

        merged = pd.concat(all_projects, ignore_index=True)

        # Remove duplicates (same project from multiple sources)
        merged = merged.drop_duplicates(subset=["project_id"], keep="first")

        self.logger.info(f"Merged {len(merged)} unique projects from {len(dataframes)} sources")

        if output_path:
            merged.to_parquet(output_path, index=False)

        return merged

    def create_bidders_table(
        self,
        projects_df: pd.DataFrame,
        raw_bidder_data: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Create bidders table from project and raw bidder data.

        Args:
            projects_df: Projects DataFrame with winning bidder info
            raw_bidder_data: Optional DataFrame with all bidders per project

        Returns:
            DataFrame with bidder information
        """
        # If we have detailed bidder data, use it
        if raw_bidder_data is not None and len(raw_bidder_data) > 0:
            bidders = raw_bidder_data.copy()
            bidders["bid_id"] = bidders.apply(
                lambda r: f"BID_{r['project_id']}_{hash(r.get('bidder_name', '')) % 10000}",
                axis=1
            )
            return bidders

        # Otherwise, create from winning bidders only
        bidders = pd.DataFrame({
            "bid_id": projects_df["project_id"].apply(lambda x: f"BID_{x}_winner"),
            "project_id": projects_df["project_id"],
            "bidder_name": projects_df["winning_bidder"],
            "bid_amount": projects_df["award_amount"],
            "is_winner": True,
        })

        # Remove rows without bidder info
        bidders = bidders[bidders["bidder_name"].notna() & (bidders["bidder_name"] != "")]

        return bidders

    def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Engineer additional features for regression prediction.

        Target: Predict dollar amount (award_amount or permit_value)

        Args:
            df: Normalized projects DataFrame

        Returns:
            DataFrame with additional engineered features
        """
        df = df.copy()

        # Create unified target field for regression
        # Use award_amount first, fall back to permit_value
        df["target_amount"] = df["award_amount"].fillna(df.get("permit_value", np.nan))

        # Text length features
        df["description_length"] = df["description"].str.len()
        df["name_length"] = df["project_name"].str.len()

        # Date features
        if "award_date" in df.columns and pd.api.types.is_datetime64_any_dtype(df["award_date"]):
            df["award_year"] = df["award_date"].dt.year
            df["award_month"] = df["award_date"].dt.month
            df["award_quarter"] = df["award_date"].dt.quarter

        # Location features
        df["has_location"] = (
            (df["location_address"] != "") |
            (df["location_city"] != "")
        ).astype(int)

        # Amount features (for log-transformed target)
        df["log_target_amount"] = np.log1p(df["target_amount"])

        # Project type encoding
        df["project_type_code"] = df["project_type"].astype("category").cat.codes

        return df

    def validate_project(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Mark projects as valid/invalid for regression.

        Adds a 'data_validity' column with values:
        - 'valid': Project has valid target amount for regression
        - 'placeholder_value': Project has $0 or $1 placeholder value
        - 'not_real_project': Project is a navigation link (e.g., Boston Bids)

        Args:
            df: DataFrame with project data

        Returns:
            DataFrame with data_validity column added
        """
        df = df.copy()

        # Ensure target_amount exists
        if "target_amount" not in df.columns:
            df["target_amount"] = df["award_amount"].fillna(df.get("permit_value", np.nan))

        # Default to valid
        df["data_validity"] = "valid"

        # Flag $0 or $1 values as placeholders
        low_value = (df["target_amount"].notna()) & (df["target_amount"] <= 1)
        df.loc[low_value, "data_validity"] = "placeholder_value"

        # Flag Boston Bids as not real projects (navigation links only)
        if "source" in df.columns:
            df.loc[df["source"] == "boston_bids", "data_validity"] = "not_real_project"

        # Log summary
        validity_counts = df["data_validity"].value_counts()
        self.logger.info(f"Data validity summary: {validity_counts.to_dict()}")

        return df

    def filter_for_prediction(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Filter DataFrame to only include rows suitable for prediction.

        Returns only rows where target_amount is not null and data_validity is 'valid'.
        """
        df = df.copy()

        # Ensure validation has been run
        if "data_validity" not in df.columns:
            df = self.validate_project(df)

        # Filter to valid projects only
        filtered = df[df["data_validity"] == "valid"].copy()

        self.logger.info(f"Filtered to {len(filtered)} valid rows (from {len(df)} total)")
        return filtered

    def ensure_document_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Ensure all document-related fields exist in DataFrame.

        Adds columns from DOCUMENT_FIELDS if missing with appropriate defaults.

        Args:
            df: DataFrame to check/update

        Returns:
            DataFrame with all document fields present
        """
        df = df.copy()

        # Add missing document fields with defaults
        if "document_text" not in df.columns:
            df["document_text"] = ""

        if "document_page_count" not in df.columns:
            df["document_page_count"] = 0

        if "drawing_images" not in df.columns:
            df["drawing_images"] = ""

        if "has_documents" not in df.columns:
            df["has_documents"] = False

        if "document_ids" not in df.columns:
            df["document_ids"] = ""

        return df

    def get_final_schema(self) -> dict:
        """
        Get the complete schema including base fields and document fields.

        Returns:
            Dict mapping field names to their types
        """
        schema = PROJECT_SCHEMA.copy()
        schema.update(DOCUMENT_FIELDS)
        return schema
