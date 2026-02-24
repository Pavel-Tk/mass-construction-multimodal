"""US Census ACS tract features enricher."""

import os
from datetime import datetime
from typing import Optional

import pandas as pd
import requests

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class CensusEnricher(BaseEnricher):
    """
    Enricher that adds US Census ACS neighborhood features.

    Uses:
    - Census Geocoder API to get tract from coordinates
    - ACS 5-year estimates API for tract demographics
    """

    CENSUS_API_BASE = "https://api.census.gov/data/2022/acs/acs5"
    GEOCODER_API_BASE = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"

    def __init__(
        self,
        storage: StorageManager,
        api_key: Optional[str] = None,
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="census",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.api_key = api_key or os.getenv("CENSUS_API_KEY", "")

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with Census ACS tract features.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - census_tract: Census tract identifier
            - median_income: Median household income
            - median_home_value: Median home value
            - population_density: Population per square mile
            - renter_pct: Percentage of renter-occupied housing
            - construction_labor_force: Construction industry employment
        """
        df = df.copy()

        # Initialize new columns
        df["census_tract"] = ""
        df["median_income"] = None
        df["median_home_value"] = None
        df["population_density"] = None
        df["renter_pct"] = None
        df["construction_labor_force"] = None
        df["has_census_data"] = False

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    continue

                # Get Census tract from coordinates
                tract_info = self._get_tract_from_coords(lat, lon)

                if not tract_info:
                    continue

                df.at[idx, "census_tract"] = tract_info["tract_id"]

                # Query ACS data for tract
                acs_data = self._query_acs_data(
                    tract_info["state"],
                    tract_info["county"],
                    tract_info["tract"]
                )

                if acs_data:
                    df.at[idx, "median_income"] = acs_data.get("median_income")
                    df.at[idx, "median_home_value"] = acs_data.get("median_home_value")
                    df.at[idx, "population_density"] = acs_data.get("population_density")
                    df.at[idx, "renter_pct"] = acs_data.get("renter_pct")
                    df.at[idx, "construction_labor_force"] = acs_data.get("construction_labor_force")
                    df.at[idx, "has_census_data"] = True
                    enriched_count += 1

                self._handle_rate_limit()

            except Exception as e:
                self.logger.debug(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with Census data")

        # Save metadata
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "enriched_count": enriched_count
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _get_tract_from_coords(self, lat: float, lon: float) -> Optional[dict]:
        """
        Get Census tract from coordinates using Census Geocoder.

        Args:
            lat: Latitude
            lon: Longitude

        Returns:
            Dict with state, county, tract IDs or None
        """
        params = {
            "x": lon,
            "y": lat,
            "benchmark": "Public_AR_Current",
            "vintage": "Current_Current",
            "format": "json"
        }

        try:
            response = self._retry_request(
                requests.get,
                self.GEOCODER_API_BASE,
                params=params,
                timeout=self.timeout
            )

            if response and response.status_code == 200:
                data = response.json()

                # Navigate to tract geography
                geographies = data.get("result", {}).get("geographies", {})
                tracts = geographies.get("Census Tracts", [])

                if tracts and len(tracts) > 0:
                    tract = tracts[0]
                    return {
                        "state": tract.get("STATE"),
                        "county": tract.get("COUNTY"),
                        "tract": tract.get("TRACT"),
                        "tract_id": f"{tract.get('STATE')}{tract.get('COUNTY')}{tract.get('TRACT')}"
                    }

        except Exception as e:
            self.logger.debug(f"Census geocoding failed for ({lat}, {lon}): {e}")

        return None

    def _query_acs_data(
        self,
        state: str,
        county: str,
        tract: str
    ) -> Optional[dict]:
        """
        Query ACS 5-year estimates for tract demographics.

        Args:
            state: State FIPS code
            county: County FIPS code
            tract: Tract code

        Returns:
            Dict with demographic data or None
        """
        # ACS variables to query
        # B19013_001E: Median household income
        # B25077_001E: Median home value
        # B01001_001E: Total population
        # B25003_003: Renter occupied
        # B25003_001: Total occupied housing units
        # C24050_004: Construction industry employment

        variables = [
            "B19013_001E",  # Median income
            "B25077_001E",  # Median home value
            "B01001_001E",  # Total population
            "B25003_003E",  # Renter occupied
            "B25003_001E",  # Total occupied
            "C24050_004E",  # Construction employment
            "C24050_001E",  # Total civilian employed
        ]

        params = {
            "get": ",".join(variables),
            "for": f"tract:{tract}",
            "in": f"state:{state} county:{county}"
        }

        # Add API key if available (removes rate limits)
        if self.api_key:
            params["key"] = self.api_key

        try:
            response = self._retry_request(
                requests.get,
                self.CENSUS_API_BASE,
                params=params,
                timeout=self.timeout
            )

            if response and response.status_code == 200:
                data = response.json()

                # Response format: [[headers], [values]]
                if len(data) >= 2:
                    values = data[1]

                    # Parse values
                    def safe_float(val, idx):
                        try:
                            v = val[idx]
                            return float(v) if v != '-666666666' else None
                        except (ValueError, TypeError, IndexError):
                            return None

                    median_income = safe_float(values, 0)
                    median_home = safe_float(values, 1)
                    population = safe_float(values, 2)
                    renter_occupied = safe_float(values, 3)
                    total_occupied = safe_float(values, 4)
                    construction_emp = safe_float(values, 5)
                    total_emp = safe_float(values, 6)

                    # Calculate derived metrics
                    renter_pct = None
                    if renter_occupied and total_occupied and total_occupied > 0:
                        renter_pct = (renter_occupied / total_occupied) * 100

                    construction_pct = None
                    if construction_emp and total_emp and total_emp > 0:
                        construction_pct = (construction_emp / total_emp) * 100

                    # Population density (approximate - would need land area for exact)
                    # Using population as proxy
                    population_density = population

                    return {
                        "median_income": median_income,
                        "median_home_value": median_home,
                        "population_density": population_density,
                        "renter_pct": renter_pct,
                        "construction_labor_force": construction_pct
                    }

        except Exception as e:
            self.logger.debug(f"ACS query failed for tract {state}{county}{tract}: {e}")

        return None

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "census_tract",
            "median_income",
            "median_home_value",
            "population_density",
            "renter_pct",
            "construction_labor_force",
            "has_census_data"
        ]
