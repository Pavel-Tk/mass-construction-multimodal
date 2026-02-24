"""Mapillary street-level imagery enricher (Free Google Street View alternative)."""

from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
import time

import pandas as pd
import requests
from PIL import Image
from io import BytesIO

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class MapillaryEnricher(BaseEnricher):
    """
    Enricher that downloads street-level imagery from Mapillary.

    Mapillary is a free, crowdsourced alternative to Google Street View.
    Requires a free API key from https://www.mapillary.com/developer

    Coverage: 2+ billion images worldwide, particularly good in urban areas.
    """

    def __init__(
        self,
        storage: StorageManager,
        access_token: str,
        image_size: int = 2048,  # 256, 1024, or 2048
        radius: int = 300,  # Search radius in meters (increased from 100m default)
        rate_limit_delay: float = 0.2
    ):
        super().__init__(
            enricher_name="mapillary",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.access_token = access_token
        self.image_size = image_size
        self.radius = radius
        self.api_base = "https://graph.mapillary.com"

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with Mapillary street-level images.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - mapillary_image: path to downloaded image
            - has_mapillary: boolean indicating success
            - mapillary_image_id: Mapillary image ID
            - mapillary_captured_at: When image was captured
        """
        df = df.copy()

        # Initialize new columns
        df["mapillary_image"] = ""
        df["has_mapillary"] = False
        df["mapillary_image_id"] = ""
        df["mapillary_captured_at"] = pd.NA

        # Create output directory
        output_dir = Path(self.storage.base_dir) / "enriched" / "images" / "mapillary"
        output_dir.mkdir(parents=True, exist_ok=True)

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    self.logger.debug(f"No coordinates for project {row.get('project_id', idx)}")
                    continue

                project_id = row.get("project_id", f"project_{idx}")

                # Find nearest image to location
                image_info = self._find_nearest_image(lat, lon)

                if not image_info:
                    self.logger.debug(f"No Mapillary imagery found near {project_id}")
                    continue

                # Download the image
                image_path = self._download_image(
                    image_info["id"],
                    project_id,
                    output_dir
                )

                if image_path:
                    df.at[idx, "mapillary_image"] = str(image_path)
                    df.at[idx, "has_mapillary"] = True
                    df.at[idx, "mapillary_image_id"] = image_info["id"]
                    df.at[idx, "mapillary_captured_at"] = image_info.get("captured_at", pd.NA)
                    enriched_count += 1
                    self.logger.info(f"Downloaded Mapillary image for {project_id}")

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with Mapillary images")

        # Save metadata
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "images_downloaded": enriched_count,
                "image_size": self.image_size,
                "search_radius_m": self.radius
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _find_nearest_image(
        self,
        lat: float,
        lon: float
    ) -> Optional[dict]:
        """
        Find the nearest Mapillary image to a location.

        Args:
            lat: Latitude
            lon: Longitude

        Returns:
            Dict with image info or None
        """
        # Search for images near location
        url = f"{self.api_base}/images"

        params = {
            "access_token": self.access_token,
            "fields": "id,captured_at,compass_angle,geometry",
            "bbox": self._create_bbox(lat, lon, self.radius),
            "limit": 1,  # Get closest image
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

                if data.get("data") and len(data["data"]) > 0:
                    image = data["data"][0]
                    return {
                        "id": image["id"],
                        "captured_at": image.get("captured_at", None),
                        "compass_angle": image.get("compass_angle", 0)
                    }

        except Exception as e:
            self.logger.debug(f"Mapillary search failed: {e}")

        return None

    def _download_image(
        self,
        image_id: str,
        project_id: str,
        output_dir: Path
    ) -> Optional[Path]:
        """
        Download Mapillary image by ID.

        Args:
            image_id: Mapillary image ID
            project_id: Project identifier
            output_dir: Directory to save image

        Returns:
            Path to saved image or None
        """
        # Get image thumbnail URL
        url = f"{self.api_base}/{image_id}"

        params = {
            "access_token": self.access_token,
            "fields": f"thumb_{self.image_size}_url"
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
                image_url = data.get(f"thumb_{self.image_size}_url")

                if image_url:
                    # Download the actual image
                    img_response = requests.get(image_url, timeout=self.timeout)

                    if img_response.status_code == 200:
                        img = Image.open(BytesIO(img_response.content))

                        # Save image
                        image_filename = f"{project_id}.jpg"
                        image_path = output_dir / image_filename
                        img.save(image_path, "JPEG", quality=90)

                        return image_path

        except Exception as e:
            self.logger.debug(f"Failed to download Mapillary image {image_id}: {e}")

        return None

    def _create_bbox(self, lat: float, lon: float, radius_m: int) -> str:
        """
        Create a bounding box around a point.

        Args:
            lat: Latitude
            lon: Longitude
            radius_m: Radius in meters

        Returns:
            Bbox string in format: min_lon,min_lat,max_lon,max_lat
        """
        # Approximate degrees per meter at this latitude
        import math
        lat_rad = math.radians(lat)

        # 1 degree latitude ≈ 111,320 meters
        # 1 degree longitude ≈ 111,320 * cos(latitude) meters
        lat_delta = radius_m / 111320
        lon_delta = radius_m / (111320 * math.cos(lat_rad))

        min_lon = lon - lon_delta
        min_lat = lat - lat_delta
        max_lon = lon + lon_delta
        max_lat = lat + lat_delta

        return f"{min_lon},{min_lat},{max_lon},{max_lat}"

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "mapillary_image",
            "has_mapillary",
            "mapillary_image_id",
            "mapillary_captured_at"
        ]
