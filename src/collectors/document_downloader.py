"""Document downloader for project PDFs."""

import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, List
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from ..extractors.pdf_extractor import PDFExtractor
from ..extractors.drawing_extractor import DrawingExtractor
from ..utils.logging import get_logger
from ..utils.storage import StorageManager


class DocumentDownloader:
    """Downloads PDFs from project detail pages."""

    def __init__(
        self,
        storage: StorageManager,
        enable_pdf_extraction: bool = True,
        enable_drawing_extraction: bool = True,
        rate_limit_delay: float = 1.0
    ):
        self.storage = storage
        self.enable_pdf_extraction = enable_pdf_extraction
        self.enable_drawing_extraction = enable_drawing_extraction
        self.rate_limit_delay = rate_limit_delay
        self.logger = get_logger("collectors.document_downloader")

        # Initialize extractors if enabled
        self.pdf_extractor = None
        self.drawing_extractor = None

        if enable_pdf_extraction:
            try:
                self.pdf_extractor = PDFExtractor(storage)
            except ImportError as e:
                self.logger.warning(f"PDF extractor not available: {e}")

        if enable_drawing_extraction:
            try:
                self.drawing_extractor = DrawingExtractor(storage)
            except ImportError as e:
                self.logger.warning(f"Drawing extractor not available: {e}")

        # HTTP session
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    def download_documents(
        self,
        project_id: str,
        detail_url: str,
        source: str
    ) -> List[str]:
        """
        Scrape detail page for PDF links and download them.

        Args:
            project_id: Unique project identifier
            detail_url: URL of the project detail page
            source: Source name (e.g., 'boston_bids', 'massdot_bids')

        Returns:
            List of downloaded document IDs
        """
        self.logger.info(f"Downloading documents for {project_id} from {detail_url}")

        # Create output directory
        output_dir = Path(self.storage.base_dir) / "raw" / "documents" / source / project_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # Fetch detail page
        try:
            response = self.session.get(detail_url, timeout=30)
            response.raise_for_status()
        except Exception as e:
            self.logger.error(f"Failed to fetch detail page {detail_url}: {e}")
            return []

        # Find PDF links
        pdf_links = self._extract_pdf_links(response.text, detail_url)

        if not pdf_links:
            self.logger.info(f"No PDF links found on {detail_url}")
            return []

        self.logger.info(f"Found {len(pdf_links)} PDF links for {project_id}")

        # Download each PDF
        downloaded_docs = []
        for idx, pdf_url in enumerate(pdf_links):
            try:
                # Generate document ID
                doc_id = f"{project_id}_doc_{idx+1}"

                # Download PDF
                pdf_path = self._download_pdf(pdf_url, output_dir, doc_id)

                if pdf_path:
                    downloaded_docs.append(doc_id)

                    # Run extractors
                    self._run_extractors(pdf_path, project_id, doc_id)

                # Rate limiting
                time.sleep(self.rate_limit_delay)

            except Exception as e:
                self.logger.error(f"Failed to download {pdf_url}: {e}")
                continue

        return downloaded_docs

    def _extract_pdf_links(self, html: str, base_url: str) -> List[str]:
        """
        Extract PDF links from HTML content.

        Args:
            html: HTML content
            base_url: Base URL for resolving relative URLs

        Returns:
            List of absolute PDF URLs
        """
        soup = BeautifulSoup(html, "html.parser")
        pdf_links = []

        # Strategy 1: Find all links ending in .pdf
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")

            # Check if it's a PDF link
            if href.lower().endswith('.pdf') or '.pdf?' in href.lower():
                # Resolve relative URLs
                full_url = urljoin(base_url, href)

                # Avoid duplicates
                if full_url not in pdf_links:
                    pdf_links.append(full_url)

        # Strategy 2: Look for links with PDF-related text
        pdf_keywords = ['pdf', 'download', 'document', 'specification', 'drawing', 'addendum']
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")
            text = link.get_text(strip=True).lower()

            # Check if link text suggests it's a PDF
            if any(keyword in text for keyword in pdf_keywords):
                # Only add if not already in list and looks like a document link
                full_url = urljoin(base_url, href)
                if full_url not in pdf_links and not any(exclude in full_url.lower() for exclude in ['mailto:', 'javascript:', '#']):
                    # Verify it might be a PDF by checking the URL pattern
                    if re.search(r'\.(pdf|doc|docx)', full_url, re.I) or 'download' in full_url.lower():
                        pdf_links.append(full_url)

        return pdf_links

    def _download_pdf(self, pdf_url: str, output_dir: Path, doc_id: str) -> Optional[Path]:
        """
        Download a PDF file.

        Args:
            pdf_url: URL of the PDF
            output_dir: Directory to save the PDF
            doc_id: Document identifier

        Returns:
            Path to downloaded PDF or None if failed
        """
        try:
            response = self.session.get(pdf_url, timeout=60, stream=True)
            response.raise_for_status()

            # Determine filename
            content_disp = response.headers.get('content-disposition', '')
            if 'filename=' in content_disp:
                filename = re.search(r'filename="?([^";\n]+)"?', content_disp).group(1)
            else:
                # Use URL path
                filename = Path(urlparse(pdf_url).path).name
                if not filename or not filename.lower().endswith('.pdf'):
                    filename = f"{doc_id}.pdf"

            # Clean filename
            filename = self._clean_filename(filename)
            pdf_path = output_dir / filename

            # Save PDF
            with open(pdf_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            self.logger.info(f"Downloaded PDF: {pdf_path}")
            return pdf_path

        except Exception as e:
            self.logger.error(f"Failed to download PDF from {pdf_url}: {e}")
            return None

    def _clean_filename(self, filename: str) -> str:
        """Clean filename to remove invalid characters."""
        # Remove invalid characters
        cleaned = re.sub(r'[<>:"/\\|?*]', '_', filename)
        # Remove leading/trailing spaces and dots
        cleaned = cleaned.strip('. ')
        # Ensure .pdf extension
        if not cleaned.lower().endswith('.pdf'):
            cleaned += '.pdf'
        return cleaned

    def _run_extractors(self, pdf_path: Path, project_id: str, doc_id: str):
        """
        Run PDF and drawing extractors on downloaded file.

        Args:
            pdf_path: Path to downloaded PDF
            project_id: Project identifier
            doc_id: Document identifier
        """
        # Run PDF extractor
        if self.pdf_extractor:
            try:
                extracted = self.pdf_extractor.extract(
                    pdf_path=pdf_path,
                    project_id=project_id,
                    document_type="specification"
                )
                self.logger.info(f"Extracted {len(extracted.text_content)} chars from {pdf_path.name}")
            except Exception as e:
                self.logger.error(f"PDF extraction failed for {pdf_path}: {e}")

        # Run drawing extractor
        if self.drawing_extractor:
            try:
                drawings = self.drawing_extractor.extract_from_pdf(pdf_path, project_id)
                self.logger.info(f"Extracted {len(drawings)} drawings from {pdf_path.name}")
            except Exception as e:
                self.logger.error(f"Drawing extraction failed for {pdf_path}: {e}")

    def batch_download(self, projects: List[dict]) -> dict:
        """
        Download documents for multiple projects.

        Args:
            projects: List of project dicts with 'project_id', 'detail_link', and 'source' keys

        Returns:
            Dict mapping project_id to list of downloaded doc_ids
        """
        results = {}

        for project in projects:
            project_id = project.get('project_id')
            detail_url = project.get('detail_link')
            source = project.get('source')

            if not all([project_id, detail_url, source]):
                continue

            doc_ids = self.download_documents(project_id, detail_url, source)
            results[project_id] = doc_ids

            # Rate limiting between projects
            time.sleep(self.rate_limit_delay)

        return results
