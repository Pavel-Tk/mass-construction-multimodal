"""MassGIS orthoimagery (aerial imagery) enricher."""

from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
from PIL import Image
from io import BytesIO

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class OrthoimageryEnricher(BaseEnricher):
    """
    Enricher that downloads aerial imagery from MassGIS WMS service.

    Provides:
    - Aerial/orthoimagery photos of project locations
    """

    # MassGIS Orthoimagery WMS service
    WMS_URL = "https://tiles.arcgis.com/tiles/hGdibHYSPO59RG1h/arcgis/rest/services/MassGIS_Orthos_2019/MapServer/export"

    def __init__(
        self,
        storage: StorageManager,
        image_size: tuple[int, int] = (600, 600),
        zoom_buffer: float = 0.002,  # Degrees (~200m at this latitude)
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="orthoimagery",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.image_size = image_size
        self.zoom_buffer = zoom_buffer

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with aerial imagery.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - aerial_image: path to downloaded aerial image
            - has_aerial: boolean indicating success
        """
        df = df.copy()

        # Initialize new columns
        df["aerial_image"] = ""
        df["has_aerial"] = False

        # Create output directory
        output_dir = Path(self.storage.base_dir) / "enriched" / "images" / "aerial"
        output_dir.mkdir(parents=True, exist_ok=True)

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    self.logger.debug(f"No coordinates for project {row.get('project_id', idx)}")
                    continue

                # Download aerial image
                image_path = self._download_aerial_image(
                    lat=lat,
                    lon=lon,
                    project_id=row.get("project_id", f"project_{idx}"),
                    output_dir=output_dir
                )

                if image_path:
                    df.at[idx, "aerial_image"] = str(image_path)
                    df.at[idx, "has_aerial"] = True
                    enriched_count += 1
                    self.logger.info(f"Downloaded aerial image for {row.get('project_id', idx)}")

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with aerial imagery")

        # Save metadata
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "images_downloaded": enriched_count,
                "image_size": f"{self.image_size[0]}x{self.image_size[1]}"
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _download_aerial_image(
        self,
        lat: float,
        lon: float,
        project_id: str,
        output_dir: Path
    ) -> Optional[Path]:
        """
        Download aerial image for a location from MassGIS WMS.

        Args:
            lat: Latitude
            lon: Longitude
            project_id: Unique project identifier
            output_dir: Directory to save image

        Returns:
            Path to saved image or None if failed
        """
        # Calculate bounding box around the point
        min_lon = lon - self.zoom_buffer
        max_lon = lon + self.zoom_buffer
        min_lat = lat - self.zoom_buffer
        max_lat = lat + self.zoom_buffer

        # WGS84 bounding box
        bbox = f"{min_lon},{min_lat},{max_lon},{max_lat}"

        params = {
            "bbox": bbox,
            "bboxSR": 4326,  # WGS84
            "size": f"{self.image_size[0]},{self.image_size[1]}",
            "imageSR": 4326,
            "format": "png",
            "transparent": "false",
            "f": "image"
        }

        try:
            response = self._retry_request(
                requests.get,
                self.WMS_URL,
                params=params,
                timeout=self.timeout
            )

            if response and response.status_code == 200:
                # Verify we got an image
                img = Image.open(BytesIO(response.content))

                # Save image
                image_filename = f"{project_id}.png"
                image_path = output_dir / image_filename
                img.save(image_path, "PNG")

                return image_path

        except Exception as e:
            self.logger.debug(f"Failed to download aerial image for {project_id}: {e}")

        return None

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        return [
            "aerial_image",
            "has_aerial"
        ]
