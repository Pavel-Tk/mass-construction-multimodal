# Massachusetts Bid Data Collection Infrastructure

A system for building a multimodal dataset (tabular, text, images/drawings) for predicting construction bid amounts in Massachusetts.

## Prediction Target

- **Regression**: Predict the dollar amount of construction project bids/awards
  - Target variable: `award_amount` (USD)
  - Available from: USAspending.gov (federal contracts), data.boston.gov (permit values)
  - Current dataset: 80+ projects with dollar amounts

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.template .env

# Run Phase 1 collection (no accounts required)
python run_pipeline.py --evaluate

# Limit collection for testing
python run_pipeline.py --limit 50 --evaluate
```

## Project Structure

```
dataset_v2/
├── config/
│   ├── config.yaml           # Main configuration
│   └── sources.yaml          # Data source definitions
├── src/
│   ├── collectors/           # Data collection modules
│   │   ├── api_collectors.py # USAspending, data.boston.gov
│   │   └── scrape_collectors.py # Boston.gov, MassDOT scrapers
│   ├── extractors/           # PDF and drawing extraction
│   ├── processors/           # Data cleaning and normalization
│   └── utils/                # Storage and logging utilities
├── data/
│   ├── raw/                  # Original downloaded data
│   ├── processed/            # Cleaned and unified data
│   └── metadata/             # Schema and data dictionaries
└── notebooks/                # Exploration notebooks
```

## Data Sources

### Phase 1: No Account Required

| Source | Data Type | Modalities |
|--------|-----------|------------|
| USAspending.gov | Federal contracts | Tabular, Text |
| data.boston.gov | Building permits | Tabular |
| Boston.gov | City bids | Text, PDF links |
| MassDOT | Highway bids | Text |

### Phase 2: Account Required

| Source | Data Type | Modalities |
|--------|-----------|------------|
| COMMBUYS | State procurement | Tabular, Text, PDFs |
| BidExpress | MassDOT detailed | All bidders, Drawings |
| BidNet Direct | Municipal bids | Text, PDFs |

## Data Schema

### Projects Table

| Field | Type | Description |
|-------|------|-------------|
| project_id | string | Unique identifier |
| source | string | Data source name |
| project_name | string | Project title |
| description | text | Full description |
| project_type | string | Category (highway, building, etc.) |
| award_amount | float | **Prediction target** - Dollar amount |
| permit_value | float | Alternative amount from permits |

See `data/metadata/data_dictionary.json` for full schema.

## Configuration

Edit `config/config.yaml` for:
- Rate limiting settings
- Storage paths
- Logging configuration
- Date ranges

Edit `config/sources.yaml` for:
- Source-specific settings
- Selector patterns for scrapers
- Filter parameters

## Extending Collectors

To add a new data source:

1. Create a collector in `src/collectors/`
2. Inherit from `BaseCollector`
3. Implement `collect()` and `get_project_data()`
4. Add configuration to `sources.yaml`

```python
from .base import BaseCollector, CollectionResult

class MyCollector(BaseCollector):
    def collect(self, **kwargs) -> CollectionResult:
        # Fetch data
        data = self._fetch_data()

        # Save raw data
        self.save_raw_data(data, "my_source")

        return CollectionResult(
            success=True,
            records_collected=len(data),
            source=self.source_name,
            timestamp=datetime.now()
        )

    def get_project_data(self, raw_record: dict) -> dict:
        return {
            "project_id": f"MY_{raw_record['id']}",
            "source": "my_source",
            # ... map to standard schema
        }
```

## Data Quality Evaluation

After collection, evaluate data quality:

```bash
python run_pipeline.py --evaluate
```

This reports:
- Number of projects collected
- Modality coverage (tabular, text, images)
- Completeness of key fields
- Recommendations for next steps

## License

MIT License - For educational and research purposes.
