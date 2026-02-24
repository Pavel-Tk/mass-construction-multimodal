"""Engineering drawing extraction and classification."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image

from ..utils.logging import get_logger
from ..utils.storage import StorageManager

try:
    import fitz  # pymupdf
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False


@dataclass
class DrawingInfo:
    """Information about an extracted drawing."""
    image_id: str
    project_id: str
    document_id: str
    file_path: str
    image_type: str  # site_plan, elevation, section, detail, unknown
    page_number: int
    title: Optional[str]
    scale: Optional[str]
    sheet_number: Optional[str]


class DrawingExtractor:
    """Extract and classify engineering drawings from PDFs."""

    # Keywords for drawing classification
    DRAWING_KEYWORDS = {
        "site_plan": ["site plan", "plot plan", "layout", "site layout", "overall site"],
        "elevation": ["elevation", "front view", "side view", "exterior"],
        "section": ["section", "cross-section", "profile", "longitudinal"],
        "detail": ["detail", "enlarged", "typical", "partial", "connection"],
        "floor_plan": ["floor plan", "plan view", "level ", "story"],
        "structural": ["structural", "framing", "beam", "column", "foundation"],
        "electrical": ["electrical", "power", "lighting", "conduit"],
        "mechanical": ["mechanical", "hvac", "duct", "ventilation"],
        "plumbing": ["plumbing", "piping", "water", "drainage", "sewer"],
        "civil": ["civil", "grading", "drainage", "erosion", "paving"],
    }

    def __init__(
        self,
        storage: StorageManager,
        min_size: tuple[int, int] = (500, 500),
        output_dpi: int = 200
    ):
        if not HAS_PYMUPDF:
            raise ImportError("pymupdf (fitz) is required. Install with: pip install pymupdf")

        self.storage = storage
        self.min_size = min_size
        self.output_dpi = output_dpi
        self.logger = get_logger("extractors.drawing")

    def extract_from_pdf(
        self,
        pdf_path: Path,
        project_id: str,
        document_id: str
    ) -> list[DrawingInfo]:
        """
        Extract engineering drawings from a PDF.

        For construction documents, drawings are typically full-page
        vector graphics rather than embedded images.

        Args:
            pdf_path: Path to the PDF file
            project_id: Associated project ID
            document_id: Document identifier

        Returns:
            List of DrawingInfo for extracted drawings
        """
        self.logger.info(f"Extracting drawings from {pdf_path}")

        drawings = []

        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            self.logger.error(f"Failed to open PDF {pdf_path}: {e}")
            return drawings

        for page_num, page in enumerate(doc):
            # Check if page looks like a drawing
            if self._is_drawing_page(page):
                drawing = self._extract_page_as_drawing(
                    page, page_num, doc, pdf_path, project_id, document_id
                )
                if drawing:
                    drawings.append(drawing)

        doc.close()
        return drawings

    def _is_drawing_page(self, page) -> bool:
        """Determine if a page is a drawing vs text page."""
        text = page.get_text()

        # Drawings typically have minimal text
        text_ratio = len(text.strip()) / (page.rect.width * page.rect.height / 1000)

        # Check for drawing indicators
        drawing_indicators = ["scale", "drawing", "sheet", "detail", "section"]
        has_drawing_keywords = any(kw in text.lower() for kw in drawing_indicators)

        # Low text density suggests drawing
        is_low_text = text_ratio < 0.5

        return is_low_text or has_drawing_keywords

    def _extract_page_as_drawing(
        self,
        page,
        page_num: int,
        doc,
        pdf_path: Path,
        project_id: str,
        document_id: str
    ) -> Optional[DrawingInfo]:
        """Extract a PDF page as a drawing image."""
        try:
            # Render page to image
            mat = fitz.Matrix(self.output_dpi / 72, self.output_dpi / 72)
            pix = page.get_pixmap(matrix=mat)

            # Convert to PIL Image and check size
            img_data = pix.tobytes("png")
            img = Image.open(__import__("io").BytesIO(img_data))

            if img.width < self.min_size[0] or img.height < self.min_size[1]:
                return None

            # Extract text for classification
            page_text = page.get_text()

            # Classify drawing type
            drawing_type = self._classify_drawing(page_text)

            # Extract metadata from text
            title = self._extract_title(page_text)
            scale = self._extract_scale(page_text)
            sheet_number = self._extract_sheet_number(page_text)

            # Save the drawing
            image_id = f"{document_id}_sheet{page_num + 1}"
            image_filename = f"{image_id}.png"

            saved_path = self.storage.save_image(
                img_data,
                image_filename,
                "drawings",
                project_id,
                drawing_type
            )

            return DrawingInfo(
                image_id=image_id,
                project_id=project_id,
                document_id=document_id,
                file_path=str(saved_path),
                image_type=drawing_type,
                page_number=page_num + 1,
                title=title,
                scale=scale,
                sheet_number=sheet_number
            )

        except Exception as e:
            self.logger.warning(f"Failed to extract page {page_num} as drawing: {e}")
            return None

    def _classify_drawing(self, text: str) -> str:
        """Classify drawing type based on text content."""
        text_lower = text.lower()

        scores = {}
        for drawing_type, keywords in self.DRAWING_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in text_lower)
            if score > 0:
                scores[drawing_type] = score

        if scores:
            return max(scores, key=scores.get)
        return "unknown"

    def _extract_title(self, text: str) -> Optional[str]:
        """Extract drawing title from text."""
        # Common patterns for drawing titles
        patterns = [
            r"title[:\s]+([^\n]+)",
            r"drawing[:\s]+([^\n]+)",
            r"sheet[:\s]+\d+\s*[-–]\s*([^\n]+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()[:200]  # Limit length

        return None

    def _extract_scale(self, text: str) -> Optional[str]:
        """Extract drawing scale from text."""
        patterns = [
            r"scale[:\s]+([\d\"'\s]+=[\s\d\"']+)",
            r"scale[:\s]+(\d+['\"]?\s*=\s*\d+['\"]?)",
            r"(\d/\d\")?\s*scale",
            r"n?ts\s*(not to scale)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(0).strip()

        return None

    def _extract_sheet_number(self, text: str) -> Optional[str]:
        """Extract sheet number from text."""
        patterns = [
            r"sheet[:\s]+(\d+(?:\s*of\s*\d+)?)",
            r"s[-–]?(\d+)",
            r"dwg[-–]?(\d+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()

        return None

    def to_dict(self, drawing: DrawingInfo) -> dict:
        """Convert DrawingInfo to dictionary for storage."""
        return {
            "image_id": drawing.image_id,
            "project_id": drawing.project_id,
            "document_id": drawing.document_id,
            "file_path": drawing.file_path,
            "image_type": drawing.image_type,
            "page_number": drawing.page_number,
            "title": drawing.title,
            "scale": drawing.scale,
            "sheet_number": drawing.sheet_number
        }
