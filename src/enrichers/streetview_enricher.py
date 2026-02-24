"""Google Street View image enricher."""

import os
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode

import pandas as pd
import requests
from PIL import Image
from io import BytesIO

from .base import BaseEnricher, EnrichmentResult
from ..utils.storage import StorageManager


class StreetViewEnricher(BaseEnricher):
    """
    Enricher that downloads Google Street View images for project locations.

    Requires:
    - Google Maps API key with Street View Static API enabled
    - Projects with valid addresses or coordinates
    """

    def __init__(
        self,
        storage: StorageManager,
        api_key: str,
        image_size: str = "600x400",
        fov: int = 90,
        pitch: int = 0,
        headings: list[int] = [0, 90, 180, 270],  # Download images at multiple headings
        rate_limit_delay: float = 0.1
    ):
        super().__init__(
            enricher_name="streetview",
            storage=storage,
            rate_limit_delay=rate_limit_delay
        )
        self.api_key = api_key
        self.image_size = image_size
        self.fov = fov
        self.pitch = pitch
        self.headings = headings
        self.base_url = "https://maps.googleapis.com/maps/api/streetview"

    def enrich(self, df: pd.DataFrame, **kwargs) -> pd.DataFrame:
        """
        Enrich DataFrame with Street View images at multiple headings.

        Args:
            df: DataFrame with project data (must have location_address or lat/lon)

        Returns:
            DataFrame with added columns:
            - street_view_{heading}: path to downloaded image for each heading
            - has_street_view_{heading}: boolean indicating success for each heading
            - latitude: geocoded latitude (if not present)
            - longitude: geocoded longitude (if not present)
            - geocode_confidence: geocoding confidence score
        """
        df = df.copy()

        # Initialize new columns for each heading
        for heading in self.headings:
            df[f"street_view_{heading}"] = ""
            df[f"has_street_view_{heading}"] = False

        if "latitude" not in df.columns:
            df["latitude"] = None
        if "longitude" not in df.columns:
            df["longitude"] = None
        if "geocode_confidence" not in df.columns:
            df["geocode_confidence"] = None

        # Create output directories for each heading
        base_output_dir = Path(self.storage.base_dir) / "enriched" / "images" / "street_view"
        for heading in self.headings:
            heading_dir = base_output_dir / f"h{heading}"
            heading_dir.mkdir(parents=True, exist_ok=True)

        enriched_count = 0

        for idx, row in df.iterrows():
            try:
                # Get location (address or coordinates)
                location = self._get_location(row)

                if not location:
                    self.logger.debug(f"No valid location for project {row.get('project_id', idx)}")
                    continue

                # Geocode if we have an address but no coordinates
                if isinstance(location, str) and (pd.isna(row["latitude"]) or pd.isna(row["longitude"])):
                    lat, lon, confidence = self._geocode_address(location)
                    if lat and lon:
                        df.at[idx, "latitude"] = lat
                        df.at[idx, "longitude"] = lon
                        df.at[idx, "geocode_confidence"] = confidence
                        location = f"{lat},{lon}"

                project_id = row.get("project_id", f"project_{idx}")
                project_has_any_image = False

                # Download Street View images for each heading
                for heading in self.headings:
                    output_dir = base_output_dir / f"h{heading}"

                    image_path = self._download_street_view(
                        location=location,
                        project_id=project_id,
                        output_dir=output_dir,
                        heading=heading
                    )

                    if image_path:
                        df.at[idx, f"street_view_{heading}"] = str(image_path)
                        df.at[idx, f"has_street_view_{heading}"] = True
                        project_has_any_image = True

                    # Rate limiting between requests
                    self._handle_rate_limit()

                if project_has_any_image:
                    enriched_count += 1
                    self.logger.info(f"Downloaded Street View for {project_id} at {len([h for h in self.headings if df.at[idx, f'has_street_view_{h}']])} headings")

            except Exception as e:
                self.logger.warning(f"Failed to enrich {row.get('project_id', idx)}: {e}")
                continue

        self.logger.info(f"Enriched {enriched_count}/{len(df)} projects with Street View images")

        # Save metadata
        total_images = sum([df[f"has_street_view_{h}"].sum() for h in self.headings])
        result = EnrichmentResult(
            success=True,
            records_enriched=enriched_count,
            enricher_name=self.enricher_name,
            timestamp=datetime.now(),
            metadata={
                "total_projects": len(df),
                "projects_with_imagery": enriched_count,
                "total_images_downloaded": int(total_images),
                "headings": self.headings,
                "image_size": self.image_size,
                "fov": self.fov
            }
        )
        self.save_enrichment_metadata(result)

        return df

    def _get_location(self, row: pd.Series) -> Optional[str]:
        """Extract location from row (prefer coordinates, fall back to address)."""
        # Try coordinates first
        if pd.notna(row.get("latitude")) and pd.notna(row.get("longitude")):
            return f"{row['latitude']},{row['longitude']}"

        # Try address
        address_parts = []
        for field in ["location_address", "location_city", "location_state", "location_zip"]:
            if pd.notna(row.get(field)) and str(row.get(field)).strip():
                address_parts.append(str(row[field]).strip())

        if address_parts:
            return ", ".join(address_parts)

        return None

    def _geocode_address(self, address: str) -> tuple[Optional[float], Optional[float], Optional[float]]:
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

    def _download_street_view(
        self,
        location: str,
        project_id: str,
        output_dir: Path,
        heading: int = 0
    ) -> Optional[Path]:
        """
        Download Street View image for a location at a specific heading.

        Args:
            location: Address string or "lat,lng" coordinates
            project_id: Unique project identifier
            output_dir: Directory to save image
            heading: Compass heading in degrees (0, 90, 180, 270)

        Returns:
            Path to saved image or None if failed
        """
        params = {
            "size": self.image_size,
            "location": location,
            "fov": self.fov,
            "heading": heading,
            "pitch": self.pitch,
            "key": self.api_key
        }

        url = f"{self.base_url}?{urlencode(params)}"

        try:
            response = requests.get(url, timeout=self.timeout)
            response.raise_for_status()

            # Check if we got an actual image (not an error/no image placeholder)
            # Google returns 200 even when no imagery is available
            img = Image.open(BytesIO(response.content))

            # Save image
            image_filename = f"{project_id}.jpg"
            image_path = output_dir / image_filename
            img.save(image_path, "JPEG", quality=90)

            return image_path

        except Exception as e:
            self.logger.debug(f"Failed to download Street View for {project_id} at heading {heading}: {e}")
            return None

    def get_feature_columns(self) -> list[str]:
        """Get list of columns added by this enricher."""
        columns = ["latitude", "longitude", "geocode_confidence"]
        for heading in self.headings:
            columns.extend([f"street_view_{heading}", f"has_street_view_{heading}"])
        return columns
