# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Massachusetts Bid Data Collection Infrastructure** — a multimodal dataset pipeline for predicting construction project bid amounts (regression target: `award_amount`). Collects tabular, text, and image data from multiple public sources.

## Running the Pipeline

```bash
# Install dependencies
pip install -r requirements.txt

# Set up environment variables (copy and edit)
cp .env.example .env

# Run full collection pipeline
python run_pipeline.py

# Run with limit and quality evaluation (useful for testing)
python run_pipeline.py --limit 50 --evaluate

# Run only quality evaluation (no new collection)
python run_pipeline.py --evaluate

# Run enrichment pipeline (adds images, geocoding, flood zones)
python src/pipeline_enrich.py
```

## Architecture

### Data Flow
```
APIs/Web → Collectors → raw/ (JSONL + Parquet)
                ↓
          Processors (normalize to PROJECT_SCHEMA)
                ↓
          processed/ (Parquet)
                ↓
          Enrichers (geocoding, images, flood zones)
                ↓
          enriched/project_features.parquet (46 columns)
```

### Key Patterns

**Inheritance hierarchy** — all major components follow the same pattern:
- `BaseCollector` (src/collectors/base.py) → concrete collectors in api_collectors.py, scrape_collectors.py
- `BaseEnricher` (src/enrichers/base.py) → 7 concrete enrichers (streetview, geocode, satellite, massgis, orthoimagery, mapillary, fema)
- Base classes handle retry logic with exponential backoff and rate limiting

**Standard schema** — all collectors normalize to `PROJECT_SCHEMA` defined in `src/processors/tabular.py`:
`project_id`, `source`, `project_name`, `description`, `project_type`, `location_address`, `location_city`, `location_state`, `location_zip`, `engineer_estimate`, `bid_opening_date`, `award_date`, `award_amount`, `winning_bidder`, `status`

**Storage** — `StorageManager` (src/utils/storage.py) handles all I/O:
- Tabular data → Parquet
- Raw records → JSONL (append-only)
- Extracted text → flat text files
- Images → organized directories under `data/enriched/images/`

### Data Sources (config/sources.yaml)

**Phase 1 (no credentials required)**:
- USAspending.gov API — federal construction contracts in MA (NAICS 23)
- data.boston.gov API — building permits
- Boston.gov scraper — city procurement bids
- MassDOT BidX scraper — public bid results

**Phase 2 (accounts required, not yet enabled)**:
- COMMBUYS, BidExpress, BidNet — require credentials in `.env`

### Enrichment Modules (src/enrichers/)

| Module | Data Added | Cost |
|---|---|---|
| geocode_enricher.py | lat/lon (ROOFTOP precision) | Google API |
| satellite_enricher.py | 600×600 aerial images | Free (OSM) |
| streetview_enricher.py | Ground-level images | Google API |
| mapillary_enricher.py | Street-level images | Free |
| massgis_enricher.py | Zoning, MBTA distance | Free |
| orthoimagery_enricher.py | High-res aerial | Free (MassGIS WMS) |
| fema_enricher.py | Flood zone classification | Free |

## Configuration

**config/config.yaml** — rate limiting (default 1.5s delay, 3 retries, 30s timeout), storage paths, date range (2020-01-01 to present), Google Maps API key

**config/sources.yaml** — per-source collection settings, PDF extraction flags, quality thresholds (min 50 projects with amounts for training)

**Environment variables** (`.env`):
- `GOOGLE_API_KEY` — Street View & Geocoding (optional for Phase 1)
- `MAPILLARY_ACCESS_TOKEN` — free street imagery (optional)
- Phase 2 credentials: `COMMBUYS_*`, `BIDEXPRESS_*`, `BIDNET_*`

## Current Dataset State

Final dataset: `data/enriched/project_features.parquet` — 38 validated projects, 46 columns
- 100% text + tabular coverage
- 47% geospatial (18/38 projects)
- 39% satellite imagery (15/38)
- 11% street-level imagery (4/38)

Data quality flags are stored in the `validation_status` column: `valid`, `placeholder_value`, `not_real_project`.
