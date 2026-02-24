"""API-based data collectors for Phase 1 sources."""

import time
from datetime import datetime
from typing import Any, Optional

import pandas as pd
import requests

from .base import BaseCollector, CollectionResult
from ..utils.storage import StorageManager


class USASpendingCollector(BaseCollector):
    """Collector for USAspending.gov API (Federal contract awards)."""

    BASE_URL = "https://api.usaspending.gov/api/v2"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("usaspending", storage, rate_limit_delay=1.0, **kwargs)

    def collect(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Collect Massachusetts construction contract awards.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            limit: Maximum number of records to collect
        """
        self.logger.info("Starting USAspending.gov collection for MA construction")

        all_awards = []
        page = 1
        has_more = True

        while has_more:
            payload = self._build_search_payload(start_date, end_date, page)

            response = self._retry_request(
                self._make_request,
                "/search/spending_by_award/",
                payload
            )

            if response is None:
                break

            results = response.get("results", [])
            all_awards.extend(results)

            self.logger.info(f"Collected {len(results)} awards (page {page}, total: {len(all_awards)})")

            # Check pagination
            if len(results) < 100 or (limit and len(all_awards) >= limit):
                has_more = False
            else:
                page += 1
                self._handle_rate_limit()

            if limit and len(all_awards) >= limit:
                all_awards = all_awards[:limit]
                break

        # Save raw data
        if all_awards:
            self.save_raw_data(all_awards, "awards")

            # Convert to DataFrame
            df = pd.DataFrame([self.get_project_data(a) for a in all_awards])
            self.storage.save_tabular(df, "awards", "usaspending")

        return CollectionResult(
            success=len(all_awards) > 0,
            records_collected=len(all_awards),
            source=self.source_name,
            timestamp=datetime.now(),
            metadata={"date_range": f"{start_date} to {end_date}"}
        )

    def _make_request(self, endpoint: str, payload: dict) -> Optional[dict]:
        """Make API request."""
        response = requests.post(
            f"{self.BASE_URL}{endpoint}",
            json=payload,
            timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def _build_search_payload(
        self,
        start_date: Optional[str],
        end_date: Optional[str],
        page: int
    ) -> dict:
        """Build search payload for API request.

        USAspending API requires specific filter format:
        - award_type_codes: contract types (A=IDA, B=BPA, C=Other, D=Definitive)
        - place_of_performance_locations: where work happens
        - naics_codes: list of NAICS codes as strings
        """
        filters = {
            "award_type_codes": ["A", "B", "C", "D"],  # Contract types
            # Use place_of_performance for where work is done
            "place_of_performance_locations": [
                {
                    "country": "USA",
                    "state": "MA"
                }
            ],
            # NAICS 23 = Construction sector
            "naics_codes": ["23"],
        }

        if start_date or end_date:
            filters["time_period"] = [{
                "start_date": start_date or "2020-01-01",
                "end_date": end_date or datetime.now().strftime("%Y-%m-%d")
            }]

        return {
            "filters": filters,
            "fields": [
                "Award ID",
                "Recipient Name",
                "Award Amount",
                "Awarding Agency",
                "Awarding Sub Agency",
                "Award Type",
                "NAICS Code",
                "NAICS Description",
                "Description",
                "Start Date",
                "End Date",
                "Place of Performance City",
                "Place of Performance State Code",
                "recipient_address_line_1",
                "recipient_city_name",
                "recipient_state_code",
                "recipient_zip_code"
            ],
            "page": page,
            "limit": 100,
            "sort": "Award Amount",
            "order": "desc"
        }

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform USAspending record to standardized format."""
        return {
            "project_id": f"USASPEND_{raw_record.get('Award ID', '')}",
            "source": "usaspending",
            "project_name": raw_record.get("Description", "")[:200] if raw_record.get("Description") else "",
            "description": raw_record.get("Description", ""),
            "project_type": self._classify_project_type(raw_record.get("NAICS Code", "")),
            "location_address": raw_record.get("recipient_address_line_1", ""),
            "location_city": raw_record.get("recipient_city_name", ""),
            "location_state": raw_record.get("recipient_state_code", "MA"),
            "location_zip": raw_record.get("recipient_zip_code", ""),
            "award_amount": raw_record.get("Award Amount"),
            "winning_bidder": raw_record.get("Recipient Name", ""),
            "award_date": raw_record.get("Start Date"),
            "status": "awarded",
            "naics_code": raw_record.get("NAICS Code"),
            "naics_description": raw_record.get("NAICS Description"),
            "agency": raw_record.get("Awarding Agency"),
            "sub_agency": raw_record.get("Awarding Sub Agency"),
        }

    def _classify_project_type(self, naics_code: str) -> str:
        """Classify project type from NAICS code."""
        if not naics_code:
            return "unknown"

        code = str(naics_code)
        if code.startswith("236"):
            return "building"
        elif code.startswith("237"):
            return "utility"
        elif code.startswith("238"):
            return "specialty_trade"
        else:
            return "construction"


class DataBostonCollector(BaseCollector):
    """Collector for data.boston.gov CKAN API (Building permits)."""

    BASE_URL = "https://data.boston.gov/api/3/action"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("data_boston", storage, rate_limit_delay=1.0, **kwargs)

    def collect(
        self,
        dataset_id: Optional[str] = None,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Collect Boston building permit data.

        Args:
            dataset_id: Specific dataset ID (default: approved building permits)
            limit: Maximum number of records to collect
        """
        self.logger.info("Starting data.boston.gov collection")

        # Default to approved building permits dataset
        dataset_id = dataset_id or "6ddcd912-32a0-43df-9908-63574f8c7e77"

        all_permits = []
        offset = 0
        batch_size = 1000

        while True:
            response = self._retry_request(
                self._fetch_dataset,
                dataset_id,
                offset,
                batch_size
            )

            if response is None:
                break

            records = response.get("result", {}).get("records", [])
            if not records:
                break

            all_permits.extend(records)
            self.logger.info(f"Collected {len(records)} permits (offset {offset}, total: {len(all_permits)})")

            if limit and len(all_permits) >= limit:
                all_permits = all_permits[:limit]
                break

            offset += batch_size
            self._handle_rate_limit()

        # Save raw data
        if all_permits:
            self.save_raw_data(all_permits, "permits")

            # Convert to DataFrame
            df = pd.DataFrame([self.get_project_data(p) for p in all_permits])
            self.storage.save_tabular(df, "permits", "data_boston")

        return CollectionResult(
            success=len(all_permits) > 0,
            records_collected=len(all_permits),
            source=self.source_name,
            timestamp=datetime.now()
        )

    def _fetch_dataset(self, dataset_id: str, offset: int, limit: int) -> Optional[dict]:
        """Fetch data from CKAN API."""
        url = f"{self.BASE_URL}/datastore_search"
        params = {
            "id": dataset_id,
            "offset": offset,
            "limit": limit
        }

        response = requests.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform Boston permit record to standardized format."""
        # Extract relevant fields (field names vary by dataset)
        return {
            "project_id": f"BOS_PERMIT_{raw_record.get('permitnum', raw_record.get('_id', ''))}",
            "source": "data_boston",
            "project_name": raw_record.get("worktype", ""),
            "description": raw_record.get("description", ""),
            "project_type": self._map_permit_type(raw_record.get("worktype", "")),
            "location_address": raw_record.get("address", ""),
            "location_city": "Boston",
            "location_state": "MA",
            "location_zip": raw_record.get("zip", ""),
            "permit_value": self._parse_float(raw_record.get("declared_valuation")),
            "winning_bidder": raw_record.get("contractor", ""),
            "permit_date": raw_record.get("issued_date") or raw_record.get("permitissuedate"),
            "status": raw_record.get("status", ""),
            "permit_number": raw_record.get("permitnum", ""),
            "owner_name": raw_record.get("owner", ""),
            "sq_feet": self._parse_float(raw_record.get("sq_feet")),
        }

    def _map_permit_type(self, worktype: str) -> str:
        """Map permit work type to project type."""
        if not worktype:
            return "unknown"

        worktype = worktype.lower()
        if "new" in worktype:
            return "new_construction"
        elif "renovation" in worktype or "alteration" in worktype:
            return "renovation"
        elif "demolition" in worktype:
            return "demolition"
        else:
            return "other"

    def _parse_float(self, value: Any) -> Optional[float]:
        """Parse value to float."""
        if value is None:
            return None
        try:
            return float(str(value).replace("$", "").replace(",", ""))
        except (ValueError, TypeError):
            return None


class CambridgeOpenDataCollector(BaseCollector):
    """Collector for Cambridge Open Data Portal building permits (CKAN API)."""

    BASE_URL = "https://data.cambridgema.gov/api/3/action"

    def __init__(self, storage: StorageManager, **kwargs):
        super().__init__("cambridge_opendata", storage, rate_limit_delay=1.0, **kwargs)

    def collect(
        self,
        dataset_id: Optional[str] = None,
        limit: Optional[int] = None
    ) -> CollectionResult:
        """
        Collect Cambridge building permit data.

        Args:
            dataset_id: Specific dataset ID (default: building permits)
            limit: Maximum number of records to collect
        """
        self.logger.info("Starting Cambridge Open Data collection")

        # Default to building permits dataset
        dataset_id = dataset_id or "x2bv-i6i5"

        all_permits = []
        offset = 0
        batch_size = 1000

        while True:
            response = self._retry_request(
                self._fetch_dataset,
                dataset_id,
                offset,
                batch_size
            )

            if response is None:
                break

            records = response.get("result", {}).get("records", [])
            if not records:
                break

            all_permits.extend(records)
            self.logger.info(f"Collected {len(records)} permits (offset {offset}, total: {len(all_permits)})")

            if limit and len(all_permits) >= limit:
                all_permits = all_permits[:limit]
                break

            offset += batch_size
            self._handle_rate_limit()

        # Save raw data
        if all_permits:
            self.save_raw_data(all_permits, "permits")

            # Convert to DataFrame
            df = pd.DataFrame([self.get_project_data(p) for p in all_permits])
            self.storage.save_tabular(df, "permits", "cambridge_opendata")

        return CollectionResult(
            success=len(all_permits) > 0,
            records_collected=len(all_permits),
            source=self.source_name,
            timestamp=datetime.now()
        )

    def _fetch_dataset(self, dataset_id: str, offset: int, limit: int) -> Optional[dict]:
        """Fetch data from CKAN API."""
        url = f"{self.BASE_URL}/datastore_search"
        params = {
            "id": dataset_id,
            "offset": offset,
            "limit": limit
        }

        response = requests.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def get_project_data(self, raw_record: dict) -> dict:
        """Transform Cambridge permit record to standardized format."""
        return {
            "project_id": f"CAMB_{raw_record.get('permit_number', raw_record.get('_id', ''))}",
            "source": "cambridge_opendata",
            "project_name": raw_record.get("work_type", ""),
            "description": raw_record.get("description", ""),
            "project_type": self._map_permit_type(raw_record.get("work_type", "")),
            "location_address": raw_record.get("address", ""),
            "location_city": "Cambridge",
            "location_state": "MA",
            "location_zip": raw_record.get("zip_code", ""),
            "permit_value": self._parse_float(raw_record.get("valuation")),
            "winning_bidder": raw_record.get("contractor", ""),
            "permit_date": raw_record.get("issued_date"),
            "status": raw_record.get("status", ""),
            "permit_number": raw_record.get("permit_number", ""),
            "owner_name": raw_record.get("owner", ""),
            "sq_feet": self._parse_float(raw_record.get("floor_area")),
        }

    def _map_permit_type(self, work_type: str) -> str:
        """Map permit work type to project type."""
        if not work_type:
            return "unknown"

        work_type = work_type.lower()
        if "new" in work_type:
            return "new_construction"
        elif "renovation" in work_type or "alteration" in work_type:
            return "renovation"
        elif "demolition" in work_type:
            return "demolition"
        else:
            return "other"

    def _parse_float(self, value: Any) -> Optional[float]:
        """Parse value to float."""
        if value is None:
            return None
        try:
            return float(str(value).replace("$", "").replace(",", ""))
        except (ValueError, TypeError):
            return None
