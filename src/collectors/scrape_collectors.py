"""Web scraper collectors for bid data sources."""

import re
import time
from datetime import datetime
from typing import Optional
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

from .base import BaseCollector, CollectionResult
from ..utils.storage import StorageManager


class BostonBidsScraper(BaseCollector):
    """Scraper for Boston.gov procurement/bid listings."""

    BASE_URL = "https://www.boston.gov"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("boston_bids", storage, rate_limit_delay=2.0, **kwargs)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    def collect(
        self,
        include_closed: bool = True,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Scrape Boston.gov bid listings.

        Args:
            include_closed: Whether to include closed/awarded bids
            limit: Maximum number of bids to collect
        """
        self.logger.info("Starting Boston.gov bid scraping")

        all_bids = []

        # Try multiple potential bid listing URLs
        bid_urls = [
            "/procurement",
            "/departments/procurement/bid-listings",
            "/procurement/bid-opportunities",
        ]

        for path in bid_urls:
            try:
                url = f"{self.BASE_URL}{path}"
                self.logger.info(f"Trying URL: {url}")

                response = self._retry_request(
                    self._fetch_page,
                    url
                )

                if response:
                    bids = self._parse_bid_listings(response, url)
                    all_bids.extend(bids)
                    self.logger.info(f"Found {len(bids)} bids at {url}")

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to fetch {path}: {e}")
                continue

        # Deduplicate by project ID
        seen = set()
        unique_bids = []
        for bid in all_bids:
            if bid.get("project_id") and bid["project_id"] not in seen:
                seen.add(bid["project_id"])
                unique_bids.append(bid)

        all_bids = unique_bids[:limit] if limit else unique_bids

        # Save results
        if all_bids:
            self.save_raw_data(all_bids, "bids")

            df = pd.DataFrame(all_bids)
            self.storage.save_tabular(df, "bids", "boston_bids")

        return CollectionResult(
            success=len(all_bids) > 0,
            records_collected=len(all_bids),
            source=self.source_name,
            timestamp=datetime.now(),
            metadata={"urls_tried": bid_urls}
        )

    def _fetch_page(self, url: str) -> Optional[str]:
        """Fetch a web page."""
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def _parse_bid_listings(self, html: str, base_url: str) -> list[dict]:
        """Parse bid listings from HTML."""
        soup = BeautifulSoup(html, "lxml")
        bids = []

        # Look for common bid listing patterns
        # Boston.gov typically uses tables or card layouts

        # Try table-based listings
        tables = soup.find_all("table")
        for table in tables:
            bids.extend(self._parse_table(table, base_url))

        # Try card-based listings
        cards = soup.find_all(["div", "article"], class_=re.compile(r"bid|procurement|opportunity", re.I))
        for card in cards:
            bid = self._parse_card(card, base_url)
            if bid:
                bids.append(bid)

        # Try link-based listings
        links = soup.find_all("a", href=re.compile(r"bid|procurement|rfp|ifb", re.I))
        for link in links:
            bid = self._parse_link(link, base_url)
            if bid:
                bids.append(bid)

        return bids

    def _parse_table(self, table, base_url: str) -> list[dict]:
        """Parse a table of bid listings."""
        bids = []
        headers = []

        # Get headers
        header_row = table.find("tr")
        if header_row:
            headers = [th.get_text(strip=True).lower() for th in header_row.find_all(["th", "td"])]

        # Parse rows
        for row in table.find_all("tr")[1:]:  # Skip header
            cells = row.find_all("td")
            if not cells:
                continue

            bid = {}
            for i, cell in enumerate(cells):
                if i < len(headers):
                    key = headers[i]
                else:
                    key = f"col_{i}"

                text = cell.get_text(strip=True)
                link = cell.find("a")

                bid[key] = text
                if link and link.get("href"):
                    bid[f"{key}_link"] = urljoin(base_url, link["href"])

            if bid:
                bid["project_id"] = self._extract_project_id(bid)
                bid["source"] = "boston_bids"
                bids.append(bid)

        return bids

    def _parse_card(self, card, base_url: str) -> Optional[dict]:
        """Parse a card-based bid listing."""
        title_elem = card.find(["h2", "h3", "h4", "h5"])
        if not title_elem:
            return None

        title = title_elem.get_text(strip=True)
        link = title_elem.find("a") or card.find("a")

        bid = {
            "project_name": title,
            "description": card.get_text(strip=True),
            "source": "boston_bids",
        }

        if link and link.get("href"):
            bid["detail_link"] = urljoin(base_url, link["href"])
            bid["project_id"] = self._extract_project_id(bid)

        return bid if bid.get("project_id") else None

    def _parse_link(self, link, base_url: str) -> Optional[dict]:
        """Parse a link-based bid listing."""
        href = link.get("href", "")
        text = link.get_text(strip=True)

        if not text or len(text) < 5:
            return None

        return {
            "project_name": text,
            "detail_link": urljoin(base_url, href),
            "project_id": self._extract_project_id({"project_name": text, "detail_link": href}),
            "source": "boston_bids",
        }

    def _extract_project_id(self, bid: dict) -> str:
        """Extract or generate a project ID."""
        # Try to find existing ID
        for key in ["bid_number", "ifb_number", "rfp_number", "project_number", "id"]:
            if bid.get(key):
                return f"BOS_{bid[key]}"

        # Generate from name
        name = bid.get("project_name", bid.get("description", ""))
        if name:
            # Create ID from first letters of words + hash
            words = name.split()[:4]
            prefix = "".join(w[0].upper() for w in words if w)
            hash_val = abs(hash(name)) % 10000
            return f"BOS_{prefix}_{hash_val}"

        return f"BOS_{int(time.time())}"

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform raw bid record to standardized format."""
        return {
            "project_id": raw_record.get("project_id", ""),
            "source": "boston_bids",
            "project_name": raw_record.get("project_name", raw_record.get("title", "")),
            "description": raw_record.get("description", ""),
            "detail_link": raw_record.get("detail_link", raw_record.get("link", "")),
            "status": self._parse_status(raw_record),
            "location_city": "Boston",
            "location_state": "MA",
        }

    def _parse_status(self, record: dict) -> str:
        """Parse bid status from record."""
        status = record.get("status", record.get("bid_status", "")).lower()

        if "open" in status:
            return "open"
        elif "closed" in status:
            return "closed"
        elif "awarded" in status or "award" in status:
            return "awarded"
        elif "cancelled" in status:
            return "cancelled"
        else:
            return "unknown"


class MassDOTBidsScraper(BaseCollector):
    """Scraper for MassDOT bid results (BidExpress public data)."""

    BASE_URL = "https://massdot.bidx.com"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("massdot_bids", storage, rate_limit_delay=2.0, **kwargs)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    def collect(
        self,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Scrape MassDOT bid results.

        Args:
            limit: Maximum number of bids to collect
        """
        self.logger.info("Starting MassDOT bid scraping")

        all_bids = []

        # Try BidExpress public results page
        urls_to_try = [
            f"{self.BASE_URL}/public",
            f"{self.BASE_URL}/bids",
            f"{self.BASE_URL}/projects",
            "https://www.massdot.state.ma.us/highway/DoingBusinessWithUs/Proposals/Pages/default.aspx",
        ]

        for url in urls_to_try:
            try:
                self.logger.info(f"Trying URL: {url}")

                response = self._retry_request(
                    self._fetch_page,
                    url
                )

                if response:
                    bids = self._parse_bids(response, url)
                    all_bids.extend(bids)
                    self.logger.info(f"Found {len(bids)} bids at {url}")

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to fetch {url}: {e}")
                continue

        # Deduplicate
        seen = set()
        unique_bids = []
        for bid in all_bids:
            if bid.get("project_id") and bid["project_id"] not in seen:
                seen.add(bid["project_id"])
                unique_bids.append(bid)

        all_bids = unique_bids[:limit] if limit else unique_bids

        # Save results
        if all_bids:
            self.save_raw_data(all_bids, "bids")

            df = pd.DataFrame(all_bids)
            self.storage.save_tabular(df, "bids", "massdot")

        return CollectionResult(
            success=len(all_bids) > 0,
            records_collected=len(all_bids),
            source=self.source_name,
            timestamp=datetime.now(),
            metadata={"urls_tried": urls_to_try}
        )

    def _fetch_page(self, url: str) -> Optional[str]:
        """Fetch a web page."""
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def _parse_bids(self, html: str, base_url: str) -> list[dict]:
        """Parse bid information from HTML."""
        soup = BeautifulSoup(html, "lxml")
        bids = []

        # Look for project/bid listings
        # BidExpress typically uses tables

        tables = soup.find_all("table")
        for table in tables:
            bids.extend(self._parse_bids_table(table, base_url))

        # Also look for list items
        lists = soup.find_all(["ul", "ol"], class_=re.compile(r"project|bid", re.I))
        for lst in lists:
            for li in lst.find_all("li"):
                bid = self._parse_list_item(li, base_url)
                if bid:
                    bids.append(bid)

        # Look for data-grid or similar structures
        grids = soup.find_all("div", class_=re.compile(r"grid|list|results", re.I))
        for grid in grids:
            items = grid.find_all("div", class_=re.compile(r"item|row", re.I))
            for item in items:
                bid = self._parse_grid_item(item, base_url)
                if bid:
                    bids.append(bid)

        return bids

    def _parse_bids_table(self, table, base_url: str) -> list[dict]:
        """Parse a bids table."""
        bids = []
        headers = []

        # Get headers
        header_row = table.find("tr")
        if header_row:
            headers = [th.get_text(strip=True).lower() for th in header_row.find_all(["th", "td"])]

        # Map common column names
        col_map = {
            "project": "project_id",
            "project #": "project_id",
            "job #": "project_id",
            "description": "project_name",
            "title": "project_name",
            "bidder": "winning_bidder",
            "low bidder": "winning_bidder",
            "amount": "award_amount",
            "bid amount": "award_amount",
            "total": "award_amount",
            "date": "bid_date",
            "letting date": "bid_date",
            "opening date": "bid_opening_date",
        }

        for row in table.find_all("tr")[1:]:
            cells = row.find_all("td")
            if not cells:
                continue

            bid = {"source": "massdot_bids"}

            for i, cell in enumerate(cells):
                # Determine column name
                if i < len(headers):
                    key = col_map.get(headers[i], headers[i])
                else:
                    key = f"col_{i}"

                text = cell.get_text(strip=True)
                link = cell.find("a")

                bid[key] = text
                if link and link.get("href"):
                    bid["detail_link"] = urljoin(base_url, link["href"])

            # Generate project ID if not found
            if not bid.get("project_id"):
                bid["project_id"] = self._generate_project_id(bid)

            if bid.get("project_id"):
                bids.append(bid)

        return bids

    def _parse_list_item(self, li, base_url: str) -> Optional[dict]:
        """Parse a list item bid."""
        text = li.get_text(strip=True)
        link = li.find("a")

        if not text or len(text) < 10:
            return None

        bid = {
            "description": text,
            "source": "massdot_bids",
        }

        if link:
            bid["project_name"] = link.get_text(strip=True)
            bid["detail_link"] = urljoin(base_url, link.get("href", ""))

        bid["project_id"] = self._generate_project_id(bid)
        return bid

    def _parse_grid_item(self, item, base_url: str) -> Optional[dict]:
        """Parse a grid item bid."""
        title = item.find(["h3", "h4", "h5", "strong"])
        if not title:
            return None

        bid = {
            "project_name": title.get_text(strip=True),
            "description": item.get_text(strip=True),
            "source": "massdot_bids",
        }

        link = item.find("a")
        if link:
            bid["detail_link"] = urljoin(base_url, link.get("href", ""))

        bid["project_id"] = self._generate_project_id(bid)
        return bid

    def _generate_project_id(self, bid: dict) -> str:
        """Generate a project ID from bid data."""
        # Try to extract from description
        desc = bid.get("project_name", bid.get("description", ""))

        # Look for project number pattern
        match = re.search(r"(\d{4,}[A-Z]?)", desc)
        if match:
            return f"MASSDOT_{match.group(1)}"

        # Generate from name
        if desc:
            hash_val = abs(hash(desc)) % 10000
            return f"MASSDOT_{hash_val}"

        return f"MASSDOT_{int(time.time())}"

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform raw bid record to standardized format."""
        return {
            "project_id": raw_record.get("project_id", ""),
            "source": "massdot_bids",
            "project_name": raw_record.get("project_name", ""),
            "description": raw_record.get("description", ""),
            "project_type": "highway",  # MassDOT is highway
            "award_amount": self._parse_amount(raw_record.get("award_amount")),
            "winning_bidder": raw_record.get("winning_bidder", ""),
            "bid_opening_date": raw_record.get("bid_opening_date", raw_record.get("bid_date", "")),
            "status": "awarded" if raw_record.get("winning_bidder") else "unknown",
            "detail_link": raw_record.get("detail_link", ""),
        }

    def _parse_amount(self, value: str) -> Optional[float]:
        """Parse monetary amount."""
        if not value:
            return None
        try:
            # Remove $, commas, etc.
            cleaned = re.sub(r"[^\d.]", "", str(value))
            return float(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None


class SomervilleBidsScraper(BaseCollector):
    """Scraper for Somerville procurement/bid listings."""

    BASE_URL = "https://www.somervillema.gov"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("somerville_bids", storage, rate_limit_delay=2.0, **kwargs)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    def collect(
        self,
        include_closed: bool = True,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Scrape Somerville bid listings.

        Args:
            include_closed: Whether to include closed/awarded bids
            limit: Maximum number of bids to collect
        """
        self.logger.info("Starting Somerville bid scraping")

        all_bids = []

        # Try multiple potential bid listing URLs
        bid_urls = [
            "/procurement",
            "/departments/procurement/bid-listings",
            "/purchasing",
            "/bids",
        ]

        for path in bid_urls:
            try:
                url = f"{self.BASE_URL}{path}"
                self.logger.info(f"Trying URL: {url}")

                response = self._retry_request(
                    self._fetch_page,
                    url
                )

                if response:
                    bids = self._parse_bid_listings(response, url)
                    all_bids.extend(bids)
                    self.logger.info(f"Found {len(bids)} bids at {url}")

                self._handle_rate_limit()

            except Exception as e:
                self.logger.warning(f"Failed to fetch {path}: {e}")
                continue

        # Deduplicate by project ID
        seen = set()
        unique_bids = []
        for bid in all_bids:
            if bid.get("project_id") and bid["project_id"] not in seen:
                seen.add(bid["project_id"])
                unique_bids.append(bid)

        all_bids = unique_bids[:limit] if limit else unique_bids

        # Save results
        if all_bids:
            self.save_raw_data(all_bids, "bids")

            df = pd.DataFrame(all_bids)
            self.storage.save_tabular(df, "bids", "somerville_bids")

        return CollectionResult(
            success=len(all_bids) > 0,
            records_collected=len(all_bids),
            source=self.source_name,
            timestamp=datetime.now(),
            metadata={"urls_tried": bid_urls}
        )

    def _fetch_page(self, url: str) -> Optional[str]:
        """Fetch a web page."""
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def _parse_bid_listings(self, html: str, base_url: str) -> list[dict]:
        """Parse bid listings from HTML."""
        soup = BeautifulSoup(html, "html.parser")
        bids = []

        # Try multiple selectors for bid tables/lists
        # Strategy 1: Look for tables with bid data
        tables = soup.find_all("table")
        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:  # Skip header
                cells = row.find_all(["td", "th"])
                if len(cells) >= 2:
                    bid = self._parse_table_row(cells, base_url)
                    if bid:
                        bids.append(bid)

        # Strategy 2: Look for bid cards/items
        bid_items = soup.find_all("div", class_=re.compile(r"(bid|project|listing)", re.I))
        for item in bid_items:
            bid = self._parse_bid_item(item, base_url)
            if bid:
                bids.append(bid)

        # Strategy 3: Look for links to bid detail pages
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")
            text = link.get_text(strip=True)
            if any(keyword in href.lower() for keyword in ["bid", "rfp", "rfq", "proposal"]):
                full_url = urljoin(base_url, href)
                if full_url not in [b.get("detail_link") for b in bids]:
                    bids.append({
                        "project_id": f"SOM_{len(bids)}",
                        "project_name": text[:100],
                        "detail_link": full_url,
                        "source": "somerville_bids"
                    })

        return bids

    def _parse_table_row(self, cells: list, base_url: str) -> Optional[dict]:
        """Parse a table row into bid data."""
        try:
            # Try to extract data from cells
            cell_texts = [cell.get_text(strip=True) for cell in cells]

            # Look for project name, bid number, dates, etc.
            project_name = cell_texts[0] if cell_texts else ""

            # Try to find link
            link = cells[0].find("a")
            detail_link = urljoin(base_url, link.get("href")) if link else None

            # Extract amounts if present
            amount = None
            for text in cell_texts:
                if "$" in text:
                    amount = self._parse_amount(text)
                    break

            return {
                "project_id": f"SOM_{cell_texts[1] if len(cell_texts) > 1 else hash(project_name)}",
                "project_name": project_name[:200],
                "description": " | ".join(cell_texts[1:4]),
                "award_amount": amount,
                "detail_link": detail_link,
                "source": "somerville_bids"
            }
        except Exception:
            return None

    def _parse_bid_item(self, item, base_url: str) -> Optional[dict]:
        """Parse a bid card/item div."""
        try:
            # Try to find title
            title_elem = item.find(["h2", "h3", "h4", "strong"])
            project_name = title_elem.get_text(strip=True) if title_elem else ""

            # Try to find link
            link = item.find("a", href=True)
            detail_link = urljoin(base_url, link.get("href")) if link else None

            if not project_name and not detail_link:
                return None

            return {
                "project_id": f"SOM_{hash(project_name)}",
                "project_name": project_name[:200],
                "description": item.get_text(strip=True)[:500],
                "detail_link": detail_link,
                "source": "somerville_bids"
            }
        except Exception:
            return None

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform raw bid record to standardized format."""
        return {
            "project_id": raw_record.get("project_id", ""),
            "source": "somerville_bids",
            "project_name": raw_record.get("project_name", ""),
            "description": raw_record.get("description", ""),
            "award_amount": self._parse_amount(raw_record.get("award_amount")),
            "winning_bidder": raw_record.get("winning_bidder", ""),
            "bid_opening_date": raw_record.get("bid_opening_date", raw_record.get("bid_date", "")),
            "status": "awarded" if raw_record.get("winning_bidder") else "unknown",
            "detail_link": raw_record.get("detail_link", ""),
        }

    def _parse_amount(self, value: str) -> Optional[float]:
        """Parse monetary amount."""
        if not value:
            return None
        try:
            # Remove $, commas, etc.
            cleaned = re.sub(r"[^\d.]", "", str(value))
            return float(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None


class MassDOTProjectsScraper(BaseCollector):
    """Scraper for MassDOT project database (massdotprojects.com)."""

    BASE_URL = "https://www.massdotprojects.com"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("massdot_projects", storage, rate_limit_delay=2.0, **kwargs)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    def collect(
        self,
        include_completed: bool = True,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Scrape MassDOT project listings.

        Args:
            include_completed: Whether to include completed projects
            limit: Maximum number of projects to collect
        """
        self.logger.info("Starting MassDOT Projects scraping")

        all_projects = []

        # Try to scrape project listings
        try:
            # MassDOT project database main page
            url = f"{self.BASE_URL}/"
            response = self._retry_request(self._fetch_page, url)

            if response:
                projects = self._parse_project_listings(response, url)
                all_projects.extend(projects)
                self.logger.info(f"Found {len(projects)} MassDOT projects")

        except Exception as e:
            self.logger.warning(f"Failed to scrape MassDOT projects: {e}")

        # Apply limit
        if limit:
            all_projects = all_projects[:limit]

        # Save results
        if all_projects:
            self.save_raw_data(all_projects, "projects")

            df = pd.DataFrame([self.get_project_data(p) for p in all_projects])
            self.storage.save_tabular(df, "projects", "massdot_projects")

        return CollectionResult(
            success=len(all_projects) > 0,
            records_collected=len(all_projects),
            source=self.source_name,
            timestamp=datetime.now()
        )

    def _fetch_page(self, url: str) -> Optional[str]:
        """Fetch a web page."""
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def _parse_project_listings(self, html: str, base_url: str) -> list[dict]:
        """Parse project listings from HTML."""
        soup = BeautifulSoup(html, "html.parser")
        projects = []

        # Look for project links
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")
            text = link.get_text(strip=True)

            # Check if it looks like a project link
            if any(keyword in href.lower() for keyword in ["project", "highway", "bridge", "transit"]):
                full_url = urljoin(base_url, href)

                # Avoid duplicates
                if full_url not in [p.get("detail_link") for p in projects]:
                    projects.append({
                        "project_id": f"MASSDOT_{len(projects)}",
                        "project_name": text[:100],
                        "detail_link": full_url,
                        "source": "massdot_projects"
                    })

        return projects

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform raw project record to standardized format."""
        return {
            "project_id": raw_record.get("project_id", ""),
            "source": "massdot_projects",
            "project_name": raw_record.get("project_name", ""),
            "description": raw_record.get("description", ""),
            "project_type": raw_record.get("project_type", "highway"),
            "award_amount": self._parse_amount(raw_record.get("award_amount")),
            "winning_bidder": raw_record.get("winning_bidder", ""),
            "bid_opening_date": raw_record.get("bid_opening_date", raw_record.get("bid_date", "")),
            "status": "awarded" if raw_record.get("winning_bidder") else "unknown",
            "detail_link": raw_record.get("detail_link", ""),
        }

    def _parse_amount(self, value: str) -> Optional[float]:
        """Parse monetary amount."""
        if not value:
            return None
        try:
            # Remove $, commas, etc.
            cleaned = re.sub(r"[^\d.]", "", str(value))
            return float(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None
