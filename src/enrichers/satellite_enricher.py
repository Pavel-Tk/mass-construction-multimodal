"""Satellite/aerial imagery enricher with multiple source support."""

from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
import math

import pandas as pd
import requests
from PIL import Image
from io import BytesIO

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class SatelliteEnricher(BaseEnricher):
    """
    Enricher that downloads satellite/aerial imagery from multiple sources.

    Priority order:
    1. Google Maps Static API (satellite) - Best quality, requires API key
    2. OpenStreetMap tiles - Free, lower quality but always available
    """

    def __init__(
        self,
        storage: StorageManager,
        api_key: Optional[str] = None,
        image_size: Tuple[int, int] = (600, 600),
        zoom_levels: list[int] = [13, 15, 17],  # Multiple zoom levels for multi-scale analysis
        rate_limit_delay: float = 0.5
    ):
        super().__init__(
            enricher_name="satellite",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.api_key = api_key
        self.image_size = image_size
        self.zoom_levels = zoom_levels

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with satellite imagery at multiple zoom levels.

        Args:
            df: DataFrame with project data (must have latitude/longitude)

        Returns:
            DataFrame with added columns:
            - satellite_z{zoom}: path to downloaded image for each zoom level
            - has_satellite_z{zoom}: boolean indicating success for each zoom level
            - satellite_source: which source was used
        """
        df = df.copy()

        # Initialize new columns for each zoom level
        for zoom in self.zoom_levels:
            df[f"satellite_z{zoom}"] = ""
            df[f"has_satellite_z{zoom}"] = False

        df["satellite_source"] = ""

        # Create output directories for each zoom level
        base_output_dir = Path(self.storage.base_dir) / "enriched" / "images" / "satellite"
        for zoom in self.zoom_levels:
            zoom_dir = base_output_dir / f"z{zoom}"
            zoom_dir.mkdir(parents=True, exist_ok=True)

        enriched_count = 0
        source_counts = {"google": 0, "osm": 0}

        for idx, row in df.iterrows():
            try:
                lat = row.get("latitude")
                lon = row.get("longitude")

                if pd.isna(lat) or pd.isna(lon):
                    self.logger.debug(f"No coordinates for project {row.get('project_id', idx)}")
                    continue

                project_id = row.get("project_id", f"project_{idx}")
                project_has_any_image = False
                project_source = ""

                # Download imagery for each zoom level
                for zoom in self.zoom_levels:
                    output_dir = base_output_dir / f"z{zoom}"

                    # Try Google Maps Static API first (best quality)
                    if self.api_key:
                        image_path, source = self._download_google_satellite(
                            lat, lon, project_id, output_dir, zoom
                        )
                        if image_path:
                            df.at[idx, f"satellite_z{zoom}"] = str(image_path)
                            df.at[idx, f"has_satellite_z{zoom}"] = True
                            project_has_any_image = True
                            if not project_source:
                                project_source = source
                                source_counts["google"] += 1
                            self._handle_rate_limit()
                            continue

                    # Fallback to OpenStreetMap tiles (always available)
                    image_path, source = self._download_osm_tiles(
                        lat, lon, project_id, output_dir, zoom
                    )
                    if image_path:
                        df.at[idx, f"satellite_z{zoom}"] = str(image_path)
                        df.at[idx, f"has_satellite_z{zoom}"] = True
                        project_has_any_image = True
                        if not project_source:
                            project_source = source
                            source_counts["osm"] += 1

                    self._handle_rate_limit()

                if project_has_any_image:
                    enriched_count += 1
                    df.at[idx, "satellite_source"] = project_source
                    zooms_downloaded = [z for z in self.zoom_levels if df.at[idx, f"has_satellite_z{z}"]]
                    self.logger.info(f"Downloaded satellite for {project_id} at zoom levels {zooms_downloaded}")

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(
            f"Enriched {enriched_count}/{len(df)} projects "
            f"(Google: {source_counts['google']}, OSM: {source_counts['osm']})"
        )

        # Save metadata
        total_images = sum([df[f"has_satellite_z{z}"].sum() for z in self.zoom_levels])
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "projects_with_imagery": enriched_count,
                "total_images_downloaded": int(total_images),
                "zoom_levels": self.zoom_levels,
                "google_count": source_counts["google"],
                "osm_count": source_counts["osm"],
                "image_size": f"{self.image_size[0]}x{self.image_size[1]}"
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _download_google_satellite(
        self,
        lat: float,
        lon: float,
        project_id: str,
        output_dir: Path,
        zoom: int
    ) -> Tuple[Optional[Path], str]:
        """
        Download satellite image from Google Maps Static API.

        Args:
            lat: Latitude
            lon: Longitude
            project_id: Project identifier
            output_dir: Directory to save image
            zoom: Zoom level for this image

        Returns:
            Tuple of (image_path, source_name) or (None, "")
        """
        if not self.api_key:
            return None, ""

        url = "https://maps.googleapis.com/maps/api/staticmap"
        params = {
            "center": f"{lat},{lon}",
            "zoom": zoom,
            "size": f"{self.image_size[0]}x{self.image_size[1]}",
            "maptype": "satellite",
            "key": self.api_key
        }

        try:
            response = self._retry_request(
                requests.get,
                url,
                params=params,
                timeout=self.timeout
            )

            if response and response.status_code == 200:
                content_type = response.headers.get("Content-Type", "")
                if "image" in content_type:
                    img = Image.open(BytesIO(response.content))
                    image_filename = f"{project_id}.jpg"
                    image_path = output_dir / image_filename
                    img.save(image_path, "JPEG", quality=90)
                    return image_path, "google_satellite"

        except Exception as e:
            self.logger.debug(f"Google satellite failed for {project_id} at zoom {zoom}: {e}")

        return None, ""

    def _download_osm_tiles(
        self,
        lat: float,
        lon: float,
        project_id: str,
        output_dir: Path,
        zoom: int
    ) -> Tuple[Optional[Path], str]:
        """
        Download and stitch OpenStreetMap tiles for the location.

        Args:
            lat: Latitude
            lon: Longitude
            project_id: Project identifier
            output_dir: Directory to save image
            zoom: Zoom level for this image

        Returns:
            Tuple of (image_path, source_name) or (None, "")
        """
        try:
            # Convert lat/lon to tile coordinates
            x, y = self._lat_lon_to_tile(lat, lon, zoom)

            # Download center tile and 8 surrounding tiles (3x3 grid)
            tiles = []
            for dy in [-1, 0, 1]:
                row = []
                for dx in [-1, 0, 1]:
                    tile_x = x + dx
                    tile_y = y + dy
                    tile_img = self._download_osm_tile(tile_x, tile_y, zoom)
                    if tile_img:
                        row.append(tile_img)
                    else:
                        return None, ""
                tiles.append(row)

            # Stitch tiles into single image
            tile_size = 256  # OSM tiles are 256x256
            stitched = Image.new('RGB', (tile_size * 3, tile_size * 3))

            for i, row in enumerate(tiles):
                for j, tile in enumerate(row):
                    stitched.paste(tile, (j * tile_size, i * tile_size))

            # Crop to center and resize to desired size
            # Crop to center 600x600 from 768x768
            left = (tile_size * 3 - 600) // 2
            top = (tile_size * 3 - 600) // 2
            cropped = stitched.crop((left, top, left + 600, top + 600))

            # Resize if needed
            if cropped.size != self.image_size:
                cropped = cropped.resize(self.image_size, Image.LANCZOS)

            # Save
            image_filename = f"{project_id}.jpg"
            image_path = output_dir / image_filename
            cropped.save(image_path, "JPEG", quality=85)

            return image_path, "osm_tiles"

        except Exception as e:
            self.logger.debug(f"OSM tiles failed for {project_id} at zoom {zoom}: {e}")
            return None, ""

    def _download_osm_tile(self, x: int, y: int, zoom: int) -> Optional[Image.Image]:
        """Download a single OSM tile."""
        url = f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png"

        # OSM requires a user agent
        headers = {
            "User-Agent": "Mozilla/5.0 (Research Project)"
        }

        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                return Image.open(BytesIO(response.content))
        except Exception as e:
            self.logger.debug(f"Failed to download OSM tile {x},{y},{zoom}: {e}")

        return None

    def _lat_lon_to_tile(self, lat: float, lon: float, zoom: int) -> Tuple[int, int]:
        """Convert lat/lon to tile coordinates at given zoom level."""
        lat_rad = math.radians(lat)
        n = 2.0 ** zoom
        x = int((lon + 180.0) / 360.0 * n)
        y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
        return x, y

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        columns = ["satellite_source"]
        for zoom in self.zoom_levels:
            columns.extend([f"satellite_z{zoom}", f"has_satellite_z{zoom}"])
        return columns
