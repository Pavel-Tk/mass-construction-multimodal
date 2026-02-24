"""FEMA flood zone enricher."""

from datetime import datetime
from typing import Optional

import pandas as pd
import requests

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class FEMAEnricher(BaseEnricher):
    """
    Enricher that queries FEMA National Flood Hazard Layer (NFHL) API.

    Provides:
    - Flood zone classification (e.g., A, AE, VE, X)
    - Flood risk level (High, Medium, Low, None)
    """

    # FEMA Map Service Center REST API
    FEMA_BASE_URL = "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer"

    # Flood zones (28 = Special Flood Hazard Areas)
    FLOOD_ZONES_LAYER = "28"

    def __init__(
        self,
        storage: StorageManager,
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="fema",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with FEMA flood zone data.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - flood_zone: FEMA flood zone classification
            - flood_risk_level: Risk level (High/Medium/Low/None)
        """
        df = df.copy()

        # Initialize new columns
        df["flood_zone"] = ""
        df["flood_risk_level"] = ""

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    self.logger.debug(f"No coordinates for project {row.get('project_id', idx)}")
                    continue

                # Query flood zone
                flood_data = self._query_flood_zone(lat, lon)

                if flood_data:
                    df.at[idx, "flood_zone"] = flood_data.get("zone", "")
                    df.at[idx, "flood_risk_level"] = flood_data.get("risk_level", "")
                    enriched_count += 1
                else:
                    # If no flood zone found, assume minimal risk (Zone X or outside SFHA)
                    df.at[idx, "flood_zone"] = "X"
                    df.at[idx, "flood_risk_level"] = "Minimal"

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with FEMA flood data")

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

    def _query_flood_zone(self, lat: float, lon: float) -> Optional[dict]:
        """
        Query FEMA flood zone for a location.

        Args:
            lat: Latitude
            lon: Longitude

        Returns:
            Dict with zone and risk_level, or None
        """
        # FEMA uses Web Mercator projection (WKID 3857)
        # Convert lat/lon to Web Mercator
        lon_merc, lat_merc = self._to_web_mercator(lon, lat)

        # Query FEMA flood zones layer
        url = f"{self.FEMA_BASE_URL}/{self.FLOOD_ZONES_LAYER}/query"

        params = {
            "geometry": f"{lon_merc},{lat_merc}",
            "geometryType": "esriGeometryPoint",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "FLD_ZONE,ZONE_SUBTY",
            "returnGeometry": "false",
            "f": "json"
        }

        try:
            response = self._retry_request(
                requests.get,
                url,
                params=params,
                timeout=self.timeout
            )

            if response and response.status_code == 200:
                data = response.json()

                if data.get("features") and len(data["features"]) > 0:
                    attributes = data["features"][0]["attributes"]
                    zone = attributes.get("FLD_ZONE", "")
                    zone_subtype = attributes.get("ZONE_SUBTY", "")

                    risk_level = self._classify_risk(zone, zone_subtype)

                    return {
                        "zone": zone,
                        "risk_level": risk_level
                    }

        except Exception as e:
            self.logger.debug(f"FEMA flood query failed for ({lat}, {lon}): {e}")

        return None

    def _to_web_mercator(self, lon: float, lat: float) -> tuple[float, float]:
        """
        Convert WGS84 lat/lon to Web Mercator (EPSG:3857).

        Args:
            lon: Longitude
            lat: Latitude

        Returns:
            Tuple of (x, y) in Web Mercator
        """
        from math import radians, log, tan, pi

        # Constants
        R = 6378137.0  # Earth radius in meters

        # Convert to radians
        lon_rad = radians(lon)
        lat_rad = radians(lat)

        # Web Mercator formulas
        x = R * lon_rad
        y = R * log(tan(pi / 4 + lat_rad / 2))

        return x, y

    def _classify_risk(self, zone: str, zone_subtype: str = "") -> str:
        """
        Classify flood risk level based on FEMA zone.

        High Risk Zones:
        - A, AE, AH, AO, AR: 1% annual chance flood (100-year flood)
        - V, VE: Coastal high-hazard area with wave action

        Moderate Risk Zones:
        - B, X (shaded): 0.2% annual chance flood (500-year flood)

        Low/Minimal Risk Zones:
        - C, X (unshaded): Outside 500-year floodplain
        - D: Undetermined risk

        Args:
            zone: FEMA flood zone code
            zone_subtype: Zone subtype if available

        Returns:
            Risk level string
        """
        zone_upper = zone.upper()

        # High risk zones
        high_risk = ["A", "AE", "AH", "AO", "AR", "A99", "V", "VE"]
        if zone_upper in high_risk:
            return "High"

        # Moderate risk zones
        moderate_risk = ["B", "X"]
        if zone_upper in moderate_risk:
            # Need to check if shaded (moderate) or unshaded (minimal)
            # If zone_subtype indicates 500-year flood, it's moderate
            if "0.2" in zone_subtype or "500" in zone_subtype:
                return "Moderate"
            return "Minimal"

        # Undetermined
        if zone_upper == "D":
            return "Undetermined"

        # Default to minimal
        return "Minimal"

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "flood_zone",
            "flood_risk_level"
        ]
