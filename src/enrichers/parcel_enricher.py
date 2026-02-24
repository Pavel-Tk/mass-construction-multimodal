"""Boston parcel/assessor data enricher."""

from datetime import datetime
from typing import Optional

import pandas as pd
import requests

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class ParcelEnricher(BaseEnricher):
    """
    Enricher that adds Boston parcel/assessor data.

    Uses Boston's property assessment data from data.boston.gov.
    """

    # Boston assessing dataset (FY2024 property assessments)
    ASSESSING_DATASET_ID = "062fc6fa-b5ff-4270-86cf-202225e40858"

    def __init__(
        self,
        storage: StorageManager,
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="parcel",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )

        # Load Boston assessing data
        self.assessing_data = self._load_assessing_data()

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with parcel/assessor data.

        Args:
            df: DataFrame with project data (must have location_address)

        Returns:
            DataFrame with added columns:
            - assessed_land_value: Assessed land value
            - assessed_building_value: Assessed building value
            - lot_area_sqft: Lot size in square feet
            - year_built: Year building was constructed
            - num_floors: Number of floors
            - building_use_code: Property use code
        """
        df = df.copy()

        # Initialize new columns
        df["assessed_land_value"] = None
        df["assessed_building_value"] = None
        df["lot_area_sqft"] = None
        df["year_built"] = None
        df["num_floors"] = None
        df["building_use_code"] = ""
        df["has_parcel_data"] = False

        if self.assessing_data is None or len(self.assessing_data) == 0:
            self.logger.warning("Boston assessing data not loaded")
            return df

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                address = row.get("location_address", "")

                if not address or pd.isna(address):
                    continue

                # Match address to assessing data
                match = self._match_address(address)

                if match:
                    df.at[idx, "assessed_land_value"] = match.get("LAND_VALUE")
                    df.at[idx, "assessed_building_value"] = match.get("BLDG_VALUE")
                    df.at[idx, "lot_area_sqft"] = match.get("LOT_SIZE")
                    df.at[idx, "year_built"] = match.get("YR_BUILT")
                    df.at[idx, "num_floors"] = match.get("NUM_FLOORS")
                    df.at[idx, "building_use_code"] = match.get("LU", "")
                    df.at[idx, "has_parcel_data"] = True
                    enriched_count += 1

                self._handle_rate_limit()

            except Exception as e:
                self.logger.debug(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with parcel data")

        # Save metadata
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "enriched_count": enriched_count,
                "assessing_records": len(self.assessing_data) if self.assessing_data is not None else 0
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _load_assessing_data(self) -> Optional[pd.DataFrame]:
        """
        Load Boston assessing data from data.boston.gov.

        Returns:
            DataFrame with assessing records or None if failed
        """
        self.logger.info("Loading Boston assessing data...")

        url = f"https://data.boston.gov/api/3/action/datastore_search"
        params = {
            "resource_id": self.ASSESSING_DATASET_ID,
            "limit": 200000  # Load all records (Boston has ~170k properties)
        }

        try:
            response = requests.get(url, params=params, timeout=120)
            response.raise_for_status()

            data = response.json()

            if data.get("success"):
                records = data.get("result", {}).get("records", [])
                df = pd.DataFrame(records)

                self.logger.info(f"Loaded {len(df)} Boston property assessments")
                return df
            else:
                self.logger.error("Failed to load assessing data: API returned success=false")
                return None

        except Exception as e:
            self.logger.error(f"Failed to load Boston assessing data: {e}")
            return None

    def _match_address(self, project_address: str) -> Optional[dict]:
        """
        Match project address to assessing record.

        Args:
            project_address: Address from project data

        Returns:
            Matching assessing record or None
        """
        if self.assessing_data is None or len(self.assessing_data) == 0:
            return None

        # Normalize project address
        normalized_project = self._normalize_address(project_address)

        # Try exact match first
        for _, row in self.assessing_data.iterrows():
            assessing_address = row.get("MAIL_ADDRESS", "")
            if self._normalize_address(assessing_address) == normalized_project:
                return row.to_dict()

        # Try partial match (street number + street name)
        project_street_num = self._extract_street_number(normalized_project)
        project_street_name = self._extract_street_name(normalized_project)

        if project_street_num and project_street_name:
            for _, row in self.assessing_data.iterrows():
                assessing_address = row.get("MAIL_ADDRESS", "")
                assessing_normalized = self._normalize_address(assessing_address)

                assessing_num = self._extract_street_number(assessing_normalized)
                assessing_name = self._extract_street_name(assessing_normalized)

                if (project_street_num == assessing_num and
                    project_street_name == assessing_name):
                    return row.to_dict()

        return None

    def _normalize_address(self, address: str) -> str:
        """Normalize address for matching."""
        if not address or pd.isna(address):
            return ""

        # Convert to uppercase
        normalized = str(address).upper().strip()

        # Standardize common abbreviations
        replacements = {
            " STREET": " ST",
            " AVENUE": " AVE",
            " ROAD": " RD",
            " DRIVE": " DR",
            " BOULEVARD": " BLVD",
            " PLACE": " PL",
            " COURT": " CT",
            " LANE": " LN",
            " CIRCLE": " CIR",
            " SQUARE": " SQ",
            " PARKWAY": " PKWY",
            " HIGHWAY": " HWY",
        }

        for old, new in replacements.items():
            normalized = normalized.replace(old, new)

        # Remove extra spaces
        normalized = " ".join(normalized.split())

        return normalized

    def _extract_street_number(self, address: str) -> str:
        """Extract street number from address."""
        if not address:
            return ""

        # Get first part of address (before first space)
        parts = address.split()
        if parts and parts[0].isdigit():
            return parts[0]

        return ""

    def _extract_street_name(self, address: str) -> str:
        """Extract street name from address (without number)."""
        if not address:
            return ""

        # Remove street number
        parts = address.split()
        if parts and parts[0].isdigit():
            return " ".join(parts[1:])

        return address

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "assessed_land_value",
            "assessed_building_value",
            "lot_area_sqft",
            "year_built",
            "num_floors",
            "building_use_code",
            "has_parcel_data"
        ]
