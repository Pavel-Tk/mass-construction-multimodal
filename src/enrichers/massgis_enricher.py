"""MassGIS spatial data enricher."""

import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager

try:
    from geopy.distance import geodesic
    HAS_GEOPY = True
except ImportError:
    HAS_GEOPY = False


class MassGISEnricher(BaseEnricher):
    """
    Enricher that queries MassGIS REST API for spatial features.

    Provides:
    - Zoning information
    - Flood zones
    - Transit proximity (MBTA stops)
    """

    # MassGIS ArcGIS REST Service URLs
    MASSGIS_BASE = "https://giswebservices.massgis.state.ma.us/geoserver/wfs"

    # Alternative: MassGIS ArcGIS Server (more stable)
    ARCGIS_BASE = "https://gis.massgis.state.ma.us/arcgis/rest/services"

    def __init__(
        self,
        storage: StorageManager,
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="massgis",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )

        # Load GTFS stops data for transit proximity
        self.gtfs_stops = self._load_gtfs_stops()

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with MassGIS spatial features.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - zoning_code: Zoning classification code
            - zoning_description: Zoning type description
            - transit_distance_m: Distance to nearest MBTA stop (meters)
            - nearest_t_stop: Name of nearest T station
        """
        df = df.copy()

        # Initialize new columns
        df["zoning_code"] = ""
        df["zoning_description"] = ""
        df["transit_distance_m"] = None
        df["nearest_t_stop"] = ""

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    self.logger.debug(f"No coordinates for project {row.get('project_id', idx)}")
                    continue

                # Query zoning
                zoning = self._query_zoning(lat, lon)
                if zoning:
                    df.at[idx, "zoning_code"] = zoning.get("zone_code", "")
                    df.at[idx, "zoning_description"] = zoning.get("zone_desc", "")

                # Query nearest transit
                transit = self._query_nearest_transit(lat, lon)
                if transit:
                    df.at[idx, "transit_distance_m"] = transit.get("distance_m")
                    df.at[idx, "nearest_t_stop"] = transit.get("stop_name", "")

                enriched_count += 1
                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with MassGIS data")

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

    def _query_zoning(self, lat: float, lon: float) -> Optional[dict]:
        """
        Query zoning information for a location.

        Note: This is a simplified implementation. MassGIS provides town-level
        zoning data, but comprehensive statewide zoning requires town-specific lookups.
        For Boston specifically, we would use Boston's zoning API.

        Args:
            lat: Latitude
            lon: Longitude

        Returns:
            Dict with zone_code and zone_desc, or None
        """
        # For now, return placeholder indicating we need town-specific zoning lookup
        # In production, this would query the appropriate town's GIS service
        try:
            # Boston-specific zoning (if within Boston)
            if self._is_in_boston(lat, lon):
                return self._query_boston_zoning(lat, lon)
        except Exception as e:
            self.logger.debug(f"Zoning query failed for ({lat}, {lon}): {e}")

        return None

    def _is_in_boston(self, lat: float, lon: float) -> bool:
        """Check if coordinates are within Boston city limits (approximate)."""
        # Boston bounding box (approximate)
        return (42.22 <= lat <= 42.40) and (-71.19 <= lon <= -70.99)

    def _query_boston_zoning(self, lat: float, lon: float) -> Optional[dict]:
        """
        Query Boston-specific zoning data.

        Uses Boston's ArcGIS REST service.
        """
        # Boston's zoning map service
        url = "https://services.arcgis.com/sFnw0xNflSi8J0uh/arcgis/rest/services/Zoning_Subdistricts/FeatureServer/0/query"

        params = {
            "geometry": f"{lon},{lat}",
            "geometryType": "esriGeometryPoint",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "ZONE_LABEL,ZONE_TYPE",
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
                    return {
                        "zone_code": attributes.get("ZONE_LABEL", ""),
                        "zone_desc": attributes.get("ZONE_TYPE", "")
                    }

        except Exception as e:
            self.logger.debug(f"Boston zoning query failed: {e}")

        return None

    def _query_nearest_transit(self, lat: float, lon: float) -> Optional[dict]:
        """
        Find nearest MBTA stop using GTFS data (no API call).

        Args:
            lat: Latitude
            lon: Longitude

        Returns:
            Dict with distance_m and stop_name, or None
        """
        if self.gtfs_stops is None or len(self.gtfs_stops) == 0:
            self.logger.debug("GTFS stops not loaded")
            return None

        try:
            # Filter to stops with valid coordinates (location_type 0 or 1 = stop or station)
            transit_stops = self.gtfs_stops[
                self.gtfs_stops['location_type'].isin([0, 1])
            ].copy()

            if len(transit_stops) == 0:
                return None

            min_distance = float('inf')
            nearest_stop = None

            # Calculate distance to all stops
            for _, stop in transit_stops.iterrows():
                stop_lat = stop.get('stop_lat')
                stop_lon = stop.get('stop_lon')

                if pd.isna(stop_lat) or pd.isna(stop_lon):
                    continue

                if HAS_GEOPY:
                    # Use geopy for accurate distance
                    distance = geodesic(
                        (lat, lon),
                        (stop_lat, stop_lon)
                    ).meters
                else:
                    # Fallback to haversine
                    distance = self._haversine_distance(lat, lon, stop_lat, stop_lon)

                if distance < min_distance:
                    min_distance = distance
                    nearest_stop = stop.get('stop_name', '')

            if nearest_stop and min_distance < float('inf'):
                return {
                    "distance_m": round(min_distance),
                    "stop_name": nearest_stop
                }

        except Exception as e:
            self.logger.debug(f"GTFS transit query failed: {e}")

        return None

    def _load_gtfs_stops(self) -> Optional[pd.DataFrame]:
        """
        Load MBTA stops from GTFS static feed.

        Downloads and caches the GTFS zip file, then loads stops.txt.

        Returns:
            DataFrame with stop data or None if failed
        """
        gtfs_dir = Path(self.storage.base_dir) / "enriched" / "gtfs"
        gtfs_path = gtfs_dir / "MBTA_GTFS.zip"

        # Check if we already have cached GTFS data
        if gtfs_path.exists():
            # Check if file is less than 30 days old
            import os
            file_age_days = (datetime.now().timestamp() - os.path.getmtime(gtfs_path)) / 86400

            if file_age_days < 30:
                self.logger.info(f"Using cached GTFS data ({file_age_days:.1f} days old)")
            else:
                self.logger.info(f"GTFS data is {file_age_days:.1f} days old, re-downloading")
                gtfs_path = self._download_gtfs(gtfs_dir)
        else:
            # Download GTFS
            gtfs_path = self._download_gtfs(gtfs_dir)

        if not gtfs_path or not gtfs_path.exists():
            self.logger.warning("Failed to load GTFS data")
            return None

        # Load stops.txt from zip
        try:
            with zipfile.ZipFile(gtfs_path, 'r') as zf:
                # Check if stops.txt exists
                if 'stops.txt' not in zf.namelist():
                    self.logger.error("stops.txt not found in GTFS zip")
                    return None

                # Load stops into DataFrame
                stops_df = pd.read_csv(zf.open('stops.txt'))

                self.logger.info(f"Loaded {len(stops_df)} MBTA stops from GTFS")
                return stops_df

        except Exception as e:
            self.logger.error(f"Failed to parse GTFS zip: {e}")
            return None

    def _download_gtfs(self, gtfs_dir: Path) -> Optional[Path]:
        """
        Download MBTA GTFS zip file.

        Args:
            gtfs_dir: Directory to save GTFS data

        Returns:
            Path to downloaded file or None
        """
        gtfs_dir.mkdir(parents=True, exist_ok=True)
        gtfs_path = gtfs_dir / "MBTA_GTFS.zip"

        # MBTA GTFS feed URL
        gtfs_url = "https://cdn.mbtace.com/archive/MBTA_GTFS.zip"

        try:
            self.logger.info(f"Downloading MBTA GTFS data from {gtfs_url}")
            response = requests.get(gtfs_url, timeout=60)
            response.raise_for_status()

            # Save to file
            gtfs_path.write_bytes(response.content)
            self.logger.info(f"Saved GTFS data to {gtfs_path}")

            return gtfs_path

        except Exception as e:
            self.logger.error(f"Failed to download GTFS: {e}")
            return None

    def _haversine_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate distance between two points using Haversine formula.

        Returns:
            Distance in meters
        """
        from math import radians, sin, cos, sqrt, atan2

        R = 6371000  # Earth radius in meters

        lat1_rad = radians(lat1)
        lat2_rad = radians(lat2)
        delta_lat = radians(lat2 - lat1)
        delta_lon = radians(lon2 - lon1)

        a = sin(delta_lat / 2) ** 2 + cos(lat1_rad) * cos(lat2_rad) * sin(delta_lon / 2) ** 2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))

        return R * c

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "zoning_code",
            "zoning_description",
            "transit_distance_m",
            "nearest_t_stop"
        ]
