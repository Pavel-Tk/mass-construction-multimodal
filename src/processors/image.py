"""Image processing and feature extraction."""

import io
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from ..utils.logging import get_logger
from ..utils.storage import StorageManager


class ImageProcessor:
    """Process and analyze construction drawings and images."""

    def __init__(
        self,
        storage: StorageManager,
        target_size: tuple[int, int] = (1024, 1024),
        min_size: tuple[int, int] = (200, 200)
    ):
        self.storage = storage
        self.target_size = target_size
        self.min_size = min_size
        self.logger = get_logger("processors.image")

    def load_image(self, image_path: Path) -> Optional[Image.Image]:
        """Load an image from disk."""
        try:
            img = Image.open(image_path)
            return img.convert("RGB")
        except Exception as e:
            self.logger.warning(f"Failed to load image {image_path}: {e}")
            return None

    def resize_image(
        self,
        image: Image.Image,
        target_size: Optional[tuple[int, int]] = None,
        keep_aspect: bool = True
    ) -> Image.Image:
        """
        Resize image to target size.

        Args:
            image: PIL Image
            target_size: Target (width, height)
            keep_aspect: Whether to preserve aspect ratio

        Returns:
            Resized image
        """
        target_size = target_size or self.target_size

        if keep_aspect:
            image.thumbnail(target_size, Image.Resampling.LANCZOS)
            return image
        else:
            return image.resize(target_size, Image.Resampling.LANCZOS)

    def compute_image_stats(self, image: Image.Image) -> dict:
        """
        Compute statistical features from an image.

        Args:
            image: PIL Image

        Returns:
            Dictionary of image statistics
        """
        img_array = np.array(image)

        stats = {
            "width": image.width,
            "height": image.height,
            "aspect_ratio": image.width / image.height,
            "channels": len(image.getbands()),
        }

        # Color statistics per channel
        for i, band in enumerate(image.getbands()):
            channel_data = img_array[:, :, i] if len(img_array.shape) > 2 else img_array
            stats[f"{band}_mean"] = float(np.mean(channel_data))
            stats[f"{band}_std"] = float(np.std(channel_data))
            stats[f"{band}_median"] = float(np.median(channel_data))

        # Brightness (average across channels)
        if len(img_array.shape) > 2:
            stats["brightness"] = float(np.mean(img_array))
        else:
            stats["brightness"] = float(np.mean(img_array))

        # Contrast (standard deviation of brightness)
        stats["contrast"] = float(np.std(img_array))

        # Estimate if image is mostly line drawing vs photo
        # Drawings have high contrast and limited colors
        stats["is_line_drawing_estimate"] = (
            stats["contrast"] > 50 and
            stats["brightness"] < 200
        )

        return stats

    def detect_drawing_type(self, image: Image.Image) -> dict:
        """
        Detect characteristics that indicate drawing type.

        Args:
            image: PIL Image

        Returns:
            Dictionary with drawing type indicators
        """
        img_array = np.array(image)

        # Convert to grayscale for analysis
        if len(img_array.shape) > 2:
            gray = np.mean(img_array, axis=2)
        else:
            gray = img_array

        # Edge density (indicates line drawings)
        # Simple gradient-based edge detection
        dx = np.abs(np.diff(gray, axis=1))
        dy = np.abs(np.diff(gray, axis=0))

        edge_density = (np.mean(dx) + np.mean(dy)) / 2

        # White pixel ratio (drawings are mostly white background)
        white_ratio = np.mean(gray > 240)

        # Color count (limited colors = drawing)
        unique_colors = len(np.unique(img_array.reshape(-1, img_array.shape[-1] if len(img_array.shape) > 2 else 1), axis=0))

        return {
            "edge_density": float(edge_density),
            "white_ratio": float(white_ratio),
            "unique_colors": int(unique_colors),
            "likely_drawing": white_ratio > 0.7 and edge_density > 5,
            "likely_photo": white_ratio < 0.5 and unique_colors > 1000,
        }

    def process_image(
        self,
        image_path: Path,
        project_id: str,
        save_processed: bool = True
    ) -> dict:
        """
        Process a single image file.

        Args:
            image_path: Path to image file
            project_id: Associated project ID
            save_processed: Whether to save processed version

        Returns:
            Dictionary with processing results
        """
        image = self.load_image(image_path)
        if image is None:
            return {"error": "Failed to load image", "path": str(image_path)}

        # Check minimum size
        if image.width < self.min_size[0] or image.height < self.min_size[1]:
            return {
                "error": "Image too small",
                "path": str(image_path),
                "size": (image.width, image.height)
            }

        # Compute statistics
        stats = self.compute_image_stats(image)
        drawing_info = self.detect_drawing_type(image)

        result = {
            "image_path": str(image_path),
            "project_id": project_id,
            "image_id": f"{project_id}_{image_path.stem}",
            **stats,
            **drawing_info,
        }

        # Save processed/resized version if requested
        if save_processed:
            processed = self.resize_image(image)
            output_path = self.storage.raw_dir / "images" / "processed" / project_id / image_path.name
            output_path.parent.mkdir(parents=True, exist_ok=True)
            processed.save(output_path, quality=95)
            result["processed_path"] = str(output_path)

        return result

    def batch_process(
        self,
        image_dir: Path,
        project_id: str
    ) -> list[dict]:
        """
        Process all images in a directory.

        Args:
            image_dir: Directory containing images
            project_id: Associated project ID

        Returns:
            List of processing results
        """
        results = []

        image_extensions = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}

        for image_file in image_dir.rglob("*"):
            if image_file.suffix.lower() in image_extensions:
                result = self.process_image(image_file, project_id)
                results.append(result)

        self.logger.info(f"Processed {len(results)} images for project {project_id}")
        return results

    def create_image_summary(
        self,
        image_results: list[dict]
    ) -> dict:
        """
        Create summary statistics from batch image processing.

        Args:
            image_results: List of image processing results

        Returns:
            Summary statistics
        """
        if not image_results:
            return {}

        successful = [r for r in image_results if "error" not in r]

        if not successful:
            return {
                "total_images": len(image_results),
                "successful": 0,
                "failed": len(image_results),
            }

        # Aggregate statistics
        avg_brightness = np.mean([r.get("brightness", 0) for r in successful])
        avg_contrast = np.mean([r.get("contrast", 0) for r in successful])
        drawings = sum(1 for r in successful if r.get("likely_drawing", False))
        photos = sum(1 for r in successful if r.get("likely_photo", False))

        return {
            "total_images": len(image_results),
            "successful": len(successful),
            "failed": len(image_results) - len(successful),
            "avg_brightness": float(avg_brightness),
            "avg_contrast": float(avg_contrast),
            "drawing_count": drawings,
            "photo_count": photos,
            "avg_width": float(np.mean([r.get("width", 0) for r in successful])),
            "avg_height": float(np.mean([r.get("height", 0) for r in successful])),
        }
