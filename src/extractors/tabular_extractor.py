"""Extract tables from PDF documents (bid schedules, cost breakdowns)."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import pandas as pd

from ..utils.logging import get_logger
from ..utils.storage import StorageManager

try:
    import tabula
    HAS_TABULA = True
except ImportError:
    HAS_TABULA = False

try:
    import camelot
    HAS_CAMELOT = True
except ImportError:
    HAS_CAMELOT = False


@dataclass
class BidLineItem:
    """Single line item from a bid schedule."""
    item_number: str
    description: str
    quantity: Optional[float]
    unit: Optional[str]
    unit_price: Optional[float]
    total_price: Optional[float]


class TabularExtractor:
    """Extract tables from PDF documents (bid schedules, cost breakdowns)."""

    def __init__(
        self,
        storage: StorageManager,
        preferred_engine: str = "tabula",  # "tabula" or "camelot"
        min_rows: int = 2
    ):
        self.storage = storage
        self.preferred_engine = preferred_engine
        self.min_rows = min_rows
        self.logger = get_logger("extractors.tabular")

        # Check available engines
        if not HAS_TABULA and not HAS_CAMELOT:
            raise ImportError(
                "No table extraction library found. "
                "Install with: pip install tabula-py or camelot-py[cv]"
            )

        if preferred_engine == "tabula" and not HAS_TABULA:
            self.logger.warning("tabula-py not available, falling back to camelot")
            self.preferred_engine = "camelot"

        if preferred_engine == "camelot" and not HAS_CAMELOT:
            self.logger.warning("camelot not available, falling back to tabula")
            self.preferred_engine = "tabula"

    def extract_tables(self, pdf_path: Path) -> List[pd.DataFrame]:
        """
        Extract tables from PDF using available engine.

        Args:
            pdf_path: Path to PDF file

        Returns:
            List of DataFrames, one per table
        """
        self.logger.info(f"Extracting tables from {pdf_path}")

        tables = []

        if self.preferred_engine == "tabula":
            tables = self._extract_with_tabula(pdf_path)
        else:
            tables = self._extract_with_camelot(pdf_path)

        # Filter out small tables
        tables = [t for t in tables if len(t) >= self.min_rows]

        self.logger.info(f"Extracted {len(tables)} tables from {pdf_path.name}")
        return tables

    def _extract_with_tabula(self, pdf_path: Path) -> List[pd.DataFrame]:
        """Extract tables using tabula-py."""
        try:
            # Extract all tables from all pages
            tables = tabula.read_pdf(
                str(pdf_path),
                pages='all',
                multiple_tables=True,
                guess=True,
                lattice_mode=False,
                stream_mode=True
            )
            return tables
        except Exception as e:
            self.logger.error(f"Tabula extraction failed: {e}")
            return []

    def _extract_with_camelot(self, pdf_path: Path) -> List[pd.DataFrame]:
        """Extract tables using camelot."""
        try:
            # Try lattice mode first (for bordered tables)
            tables_lattice = camelot.read_pdf(
                str(pdf_path),
                pages='all',
                flavor='lattice'
            )

            # Also try stream mode (for borderless tables)
            tables_stream = camelot.read_pdf(
                str(pdf_path),
                pages='all',
                flavor='stream'
            )

            # Combine and deduplicate
            all_tables = []

            for table in tables_lattice:
                df = table.df
                if len(df) > 0:
                    all_tables.append(df)

            for table in tables_stream:
                df = table.df
                if len(df) > 0:
                    # Check if this table is already in all_tables (rough dedup)
                    is_duplicate = False
                    for existing in all_tables:
                        if df.equals(existing):
                            is_duplicate = True
                            break

                    if not is_duplicate:
                        all_tables.append(df)

            return all_tables
        except Exception as e:
            self.logger.error(f"Camelot extraction failed: {e}")
            return []

    def parse_bid_schedule(self, tables: List[pd.DataFrame]) -> List[BidLineItem]:
        """
        Parse bid schedule tables into line items.

        Args:
            tables: List of extracted tables

        Returns:
            List of BidLineItem objects
        """
        line_items = []

        for table in tables:
            try:
                items = self._parse_single_table(table)
                line_items.extend(items)
            except Exception as e:
                self.logger.debug(f"Failed to parse table: {e}")
                continue

        return line_items

    def _parse_single_table(self, table: pd.DataFrame) -> List[BidLineItem]:
        """
        Parse a single table into bid line items.

        Looks for common patterns:
        - Item number, Description, Quantity, Unit, Unit Price, Total
        """
        items = []

        # Clean table
        table = table.fillna('')
        table = table.astype(str)

        # Try to identify column types
        col_mapping = self._identify_columns(table)

        if not col_mapping:
            return []

        # Extract rows
        for idx, row in table.iterrows():
            try:
                item = self._parse_row(row, col_mapping)
                if item and item.item_number and item.description:
                    items.append(item)
            except Exception:
                continue

        return items

    def _identify_columns(self, table: pd.DataFrame) -> Optional[dict]:
        """
        Identify which columns contain which data.

        Returns dict mapping: {
            'item_number': col_idx,
            'description': col_idx,
            'quantity': col_idx,
            'unit': col_idx,
            'unit_price': col_idx,
            'total': col_idx
        }
        """
        # Check first few rows for headers
        header_keywords = {
            'item_number': ['item', 'no', 'number', '#', 'pay item'],
            'description': ['description', 'item description', 'work item', 'pay item'],
            'quantity': ['qty', 'quantity', 'quant'],
            'unit': ['unit', 'uom', 'units'],
            'unit_price': ['unit price', 'price', 'rate', 'cost'],
            'total': ['total', 'amount', 'extended', 'ext price']
        }

        mapping = {}

        # Check first 3 rows for header patterns
        for row_idx in range(min(3, len(table))):
            row = table.iloc[row_idx].str.lower()

            for col_idx, cell in enumerate(row):
                for field, keywords in header_keywords.items():
                    if any(keyword in str(cell) for keyword in keywords):
                        if field not in mapping:  # Don't overwrite
                            mapping[field] = col_idx

        # If no headers found, try to infer from position
        if not mapping and len(table.columns) >= 3:
            # Assume standard order: Item #, Description, Qty, Unit, Price, Total
            num_cols = len(table.columns)

            if num_cols >= 2:
                mapping['item_number'] = 0
                mapping['description'] = 1

            if num_cols >= 3:
                mapping['quantity'] = 2

            if num_cols >= 4:
                mapping['unit'] = 3

            if num_cols >= 5:
                mapping['unit_price'] = 4

            if num_cols >= 6:
                mapping['total'] = 5

        return mapping if mapping else None

    def _parse_row(self, row: pd.Series, col_mapping: dict) -> Optional[BidLineItem]:
        """Parse a single row into a BidLineItem."""
        def get_value(field_name: str) -> str:
            col_idx = col_mapping.get(field_name)
            if col_idx is not None and col_idx < len(row):
                return str(row.iloc[col_idx])
            return ""

        def parse_float(value: str) -> Optional[float]:
            """Parse monetary/quantity value."""
            if not value:
                return None
            try:
                # Remove $, commas, etc.
                cleaned = re.sub(r'[^\d.]', '', value)
                return float(cleaned) if cleaned else None
            except (ValueError, TypeError):
                return None

        item_num = get_value('item_number').strip()
        description = get_value('description').strip()

        # Skip header rows
        if any(keyword in item_num.lower() for keyword in ['item', 'description', 'pay item']):
            return None

        # Skip empty rows
        if not item_num or not description:
            return None

        return BidLineItem(
            item_number=item_num,
            description=description,
            quantity=parse_float(get_value('quantity')),
            unit=get_value('unit').strip(),
            unit_price=parse_float(get_value('unit_price')),
            total_price=parse_float(get_value('total'))
        )

    def extract_and_parse_bid_schedule(self, pdf_path: Path) -> List[BidLineItem]:
        """
        Extract tables from PDF and parse as bid schedule.

        Convenience method combining extract_tables() and parse_bid_schedule().

        Args:
            pdf_path: Path to PDF file

        Returns:
            List of BidLineItem objects
        """
        tables = self.extract_tables(pdf_path)
        return self.parse_bid_schedule(tables)

    def save_bid_schedule(
        self,
        line_items: List[BidLineItem],
        project_id: str,
        output_format: str = "csv"
    ) -> Optional[Path]:
        """
        Save parsed bid schedule to file.

        Args:
            line_items: List of bid line items
            project_id: Project identifier
            output_format: Output format ('csv' or 'parquet')

        Returns:
            Path to saved file or None
        """
        if not line_items:
            return None

        # Convert to DataFrame
        df = pd.DataFrame([
            {
                'item_number': item.item_number,
                'description': item.description,
                'quantity': item.quantity,
                'unit': item.unit,
                'unit_price': item.unit_price,
                'total_price': item.total_price
            }
            for item in line_items
        ])

        # Save
        output_dir = Path(self.storage.base_dir) / "enriched" / "bid_schedules"
        output_dir.mkdir(parents=True, exist_ok=True)

        if output_format == "csv":
            output_path = output_dir / f"{project_id}_bid_schedule.csv"
            df.to_csv(output_path, index=False)
        else:
            output_path = output_dir / f"{project_id}_bid_schedule.parquet"
            df.to_parquet(output_path, index=False)

        self.logger.info(f"Saved bid schedule to {output_path}")
        return output_path
