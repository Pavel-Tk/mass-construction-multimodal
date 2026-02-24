"""PDF text and content extraction."""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..utils.logging import get_logger
from ..utils.storage import StorageManager

try:
    import fitz  # pymupdf
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False


@dataclass
class ExtractedContent:
    """Content extracted from a PDF."""
    document_id: str
    project_id: str
    text_content: str
    page_count: int
    metadata: dict
    images: list[dict]  # List of extracted image info


class PDFExtractor:
    """Extract text and images from PDF documents."""

    def __init__(
        self,
        storage: StorageManager,
        min_text_length: int = 100,
        extract_images: bool = True,
        image_dpi: int = 150
    ):
        if not HAS_PYMUPDF:
            raise ImportError("pymupdf (fitz) is required for PDF extraction. Install with: pip install pymupdf")

        self.storage = storage
        self.min_text_length = min_text_length
        self.extract_images = extract_images
        self.image_dpi = image_dpi
        self.logger = get_logger("extractors.pdf")

    def extract(self, pdf_path: Path, project_id: str, document_type: str = "specification") -> ExtractedContent:
        """
        Extract content from a PDF file.

        Args:
            pdf_path: Path to the PDF file
            project_id: ID of the associated project
            document_type: Type of document (specification, drawing, addendum, contract)

        Returns:
            ExtractedContent with text and metadata
        """
        self.logger.info(f"Extracting content from {pdf_path}")

        document_id = f"{project_id}_{pdf_path.stem}"

        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            self.logger.error(f"Failed to open PDF {pdf_path}: {e}")
            return ExtractedContent(
                document_id=document_id,
                project_id=project_id,
                text_content="",
                page_count=0,
                metadata={"error": str(e)},
                images=[]
            )

        # Extract text from all pages
        all_text = []
        for page_num, page in enumerate(doc):
            text = page.get_text()
            if text.strip():
                all_text.append(f"--- Page {page_num + 1} ---\n{text}")

        combined_text = "\n\n".join(all_text)

        # Extract images if enabled
        images = []
        if self.extract_images:
            images = self._extract_images(doc, document_id, project_id)

        # Get metadata
        metadata = {
            "source_file": str(pdf_path),
            "document_type": document_type,
            "page_count": len(doc),
            "char_count": len(combined_text),
            "image_count": len(images),
            **self._extract_pdf_metadata(doc)
        }

        doc.close()

        # Save extracted text
        if len(combined_text) >= self.min_text_length:
            self.storage.save_text(
                combined_text,
                document_id,
                "extracted_text",
                metadata={"project_id": project_id, "source": str(pdf_path)}
            )

        return ExtractedContent(
            document_id=document_id,
            project_id=project_id,
            text_content=combined_text,
            page_count=metadata["page_count"],
            metadata=metadata,
            images=images
        )

    def _extract_images(self, doc, document_id: str, project_id: str) -> list[dict]:
        """Extract images from PDF pages."""
        images = []

        for page_num, page in enumerate(doc):
            image_list = page.get_images(full=True)

            for img_idx, img in enumerate(image_list):
                try:
                    xref = img[0]
                    base_image = doc.extract_image(xref)

                    if base_image:
                        image_data = base_image["image"]
                        image_ext = base_image["ext"]

                        # Skip small images (likely icons/headers)
                        img_width = base_image.get("width", 0)
                        img_height = base_image.get("height", 0)
                        if img_width < 200 or img_height < 200:
                            continue

                        image_id = f"{document_id}_p{page_num + 1}_i{img_idx + 1}"
                        image_filename = f"{image_id}.{image_ext}"

                        # Save image
                        saved_path = self.storage.save_image(
                            image_data,
                            image_filename,
                            "extracted",
                            project_id,
                            "pdf_extracted"
                        )

                        images.append({
                            "image_id": image_id,
                            "document_id": document_id,
                            "project_id": project_id,
                            "file_path": str(saved_path),
                            "page_number": page_num + 1,
                            "width": img_width,
                            "height": img_height,
                            "format": image_ext
                        })

                except Exception as e:
                    self.logger.warning(f"Failed to extract image {img_idx} from page {page_num}: {e}")
                    continue

        return images

    def _extract_pdf_metadata(self, doc) -> dict:
        """Extract metadata from PDF."""
        metadata = doc.metadata or {}
        return {
            "pdf_title": metadata.get("title", ""),
            "pdf_author": metadata.get("author", ""),
            "pdf_subject": metadata.get("subject", ""),
            "pdf_creator": metadata.get("creator", ""),
            "pdf_producer": metadata.get("producer", ""),
            "pdf_creation_date": metadata.get("creationDate", ""),
            "pdf_mod_date": metadata.get("modDate", ""),
        }

    def extract_batch(self, pdf_dir: Path, project_id: str) -> list[ExtractedContent]:
        """Extract content from all PDFs in a directory."""
        results = []

        for pdf_file in pdf_dir.glob("*.pdf"):
            try:
                result = self.extract(pdf_file, project_id)
                results.append(result)
            except Exception as e:
                self.logger.error(f"Failed to process {pdf_file}: {e}")

        return results
