"""Geocoding enricher (standalone, without Street View images)."""

from datetime import datetime
from typing import Optional, Tuple

import pandas as pd
import requests

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class GeocodeEnricher(BaseEnricher):
    """
    Enricher that geocodes addresses to coordinates using Google Geocoding API.

    This is a standalone geocoding enricher that doesn't download images.
    Use this when you have Geocoding API enabled but not Street View API.
    """

    def __init__(
        self,
        storage: StorageManager,
        api_key: str,
        rate_limit_delay: float = 0.1
    ):
        super().__init__(
            enricher_name="geocode",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.api_key = api_key

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with geocoded coordinates.

        For projects with street addresses, uses Google Geocoding API.
        For projects with only city names (e.g., federal contracts), uses city centroid.

        Args:
            df: DataFrame with project data (must have location fields)

        Returns:
            DataFrame with added columns:
            - latitude: geocoded latitude
            - longitude: geocoded longitude
            - geocode_confidence: geocoding confidence score
            - geocode_type: type of geocoding (rooftop, city_centroid, etc.)
        """
        df = df.copy()

        # Initialize new columns
        if "latitude" not in df.columns:
            df["latitude"] = None
        if "longitude" not in df.columns:
            df["longitude"] = None
        if "geocode_confidence" not in df.columns:
            df["geocode_confidence"] = None
        if "geocode_type" not in df.columns:
            df["geocode_type"] = ""

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                # Skip if already has coordinates
                if pd.notna(row.get("latitude")) and pd.notna(row.get("longitude")):
                    enriched_count += 1
                    continue

                # Get location address
                location = self._get_address(row)

                if location:
                    # Geocode the full address
                    lat, lon, confidence = self._geocode_address(location)

                    if lat and lon:
                        df.at[idx, "latitude"] = lat
                        df.at[idx, "longitude"] = lon
                        df.at[idx, "geocode_confidence"] = confidence
                        df.at[idx, "geocode_type"] = "street_address"
                        enriched_count += 1
                        self.logger.info(f"Geocoded {row.get('project_id', idx)}: {location} -> {lat}, {lon}")

                # If no street address or geocoding failed, try city centroid
                if pd.isna(df.at[idx, "latitude"]) or pd.isna(df.at[idx, "longitude"]):
                    city = row.get("location_city", "")

                    if city and pd.notna(city):
                        centroid = self._get_city_centroid(str(city))

                        if centroid:
                            df.at[idx, "latitude"] = centroid["lat"]
                            df.at[idx, "longitude"] = centroid["lon"]
                            df.at[idx, "geocode_confidence"] = 0.3  # Lower confidence for centroid
                            df.at[idx, "geocode_type"] = "city_centroid"
                            enriched_count += 1
                            self.logger.info(f"Geocoded {row.get('project_id', idx)} to {city} centroid")

                # Rate limiting
                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to geocode {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Geocoded {enriched_count}/{len(df)} projects")

        # Save metadata
        geocode_types = df["geocode_type"].value_counts().to_dict()
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "geocoded_count": enriched_count,
                "geocode_types": geocode_types
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _get_address(self, row: pd.Series) -> Optional[str]:
        """Extract address from row."""
        address_parts = []

        for field in ["location_address", "location_city", "location_state", "location_zip"]:
            if pd.notna(row.get(field)) and str(row.get(field)).strip():
                address_parts.append(str(row[field]).strip())

        if address_parts:
            return ", ".join(address_parts)

        return None

    def _geocode_address(self, address: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
        """
        Geocode an address using Google Geocoding API.

        Returns:
            Tuple of (latitude, longitude, confidence) or (None, None, None)
        """
        geocode_url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {
            "address": address,
            "key": self.api_key
        }

        try:
            response = requests.get(geocode_url, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()

            if data["status"] == "OK" and len(data["results"]) > 0:
                result = data["results"][0]
                location = result["geometry"]["location"]
                lat = location["lat"]
                lon = location["lng"]

                # Determine confidence based on location_type
                location_type = result["geometry"].get("location_type", "APPROXIMATE")
                confidence_map = {
                    "ROOFTOP": 1.0,
                    "RANGE_INTERPOLATED": 0.8,
                    "GEOMETRIC_CENTER": 0.6,
                    "APPROXIMATE": 0.4
                }
                confidence = confidence_map.get(location_type, 0.5)

                return lat, lon, confidence

        except Exception as e:
            self.logger.warning(f"Geocoding failed for '{address}': {e}")

        return None, None, None

    def _get_city_centroid(self, city: str) -> Optional[dict]:
        """
        Get centroid coordinates for Massachusetts cities.

        Args:
            city: City name

        Returns:
            Dict with lat/lon or None
        """
        # Massachusetts city centroids (approximate)
        # These are rough city centers, useful for federal contracts
        # that only have city-level location data
        centroids = {
            "BOSTON": {"lat": 42.3601, "lon": -71.0589},
            "CAMBRIDGE": {"lat": 42.3736, "lon": -71.1097},
            "SOMERVILLE": {"lat": 42.3876, "lon": -71.0995},
            "WORCESTER": {"lat": 42.2626, "lon": -71.8023},
            "SPRINGFIELD": {"lat": 42.1015, "lon": -72.5898},
            "LOWELL": {"lat": 42.6334, "lon": -71.3162},
            "NEW BEDFORD": {"lat": 41.6362, "lon": -70.9342},
            "FALL RIVER": {"lat": 41.7015, "lon": -71.1550},
            "QUINCY": {"lat": 42.2529, "lon": -71.0023},
            "LYNN": {"lat": 42.4668, "lon": -70.9495},
            "NEWTON": {"lat": 42.3370, "lon": -71.2092},
            "LAWRENCE": {"lat": 42.7070, "lon": -71.1631},
            "BROCKTON": {"lat": 42.0834, "lon": -71.0184},
            "WALTHAM": {"lat": 42.3765, "lon": -71.2356},
            "TAUNTON": {"lat": 41.9001, "lon": -71.0898},
            "METHUEN": {"lat": 42.7262, "lon": -71.1901},
            "FRAMINGHAM": {"lat": 42.2793, "lon": -71.4162},
            "HAVERHILL": {"lat": 42.7762, "lon": -71.0743},
            "MALDEN": {"lat": 42.4251, "lon": -71.0662},
            "BROOKLINE": {"lat": 42.3318, "lon": -71.1212},
            "REVERE": {"lat": 42.4084, "lon": -71.0118},
            "PEABODY": {"lat": 42.5279, "lon": -70.9287},
            "MEDFORD": {"lat": 42.4184, "lon": -71.1062},
            "EVERETT": {"lat": 42.4076, "lon": -71.0540},
            "CHICOPEE": {"lat": 42.1487, "lon": -72.6079},
        }

        # Normalize city name
        city_upper = city.upper().strip()

        # Check if city is in our centroid database
        if city_upper in centroids:
            return centroids[city_upper]

        # Try partial match
        for city_name, coords in centroids.items():
            if city_name in city_upper or city_upper in city_name:
                return coords

        # Default to Boston if no match found
        self.logger.debug(f"No centroid found for {city}, using Boston")
        return centroids.get("BOSTON")

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "latitude",
            "longitude",
            "geocode_confidence",
            "geocode_type"
        ]
