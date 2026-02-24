# Data Enrichment Pipeline

## Overview

This enrichment pipeline adds multimodal features to construction project data for regression modeling. It implements the plan described in `Implementation_plan.txt`.

## What Was Implemented

### Phase 1: Data Cleaning ✅
- Added `validate_project()` method to `TabularProcessor`
- Marks projects as valid/invalid based on target amounts
- Filters out $0/$1 placeholder values
- Filters out boston_bids (navigation links, not real projects)
- Creates clean dataset with only valid projects (expected: 37 projects)

### Phase 2-3: Enrichment Sources ✅

Implemented 5 priority enrichment sources:

1. **Google Street View Enricher** (`streetview_enricher.py`)
   - Downloads street view images for project addresses
   - Geocodes addresses to lat/lon coordinates
   - Saves images to `data/enriched/images/street_view/`
   - **Requires**: Google API key with Street View Static API enabled

2. **MassGIS Enricher** (`massgis_enricher.py`)
   - Queries MassGIS REST API for spatial features
   - Adds zoning information (Boston-specific)
   - Calculates distance to nearest MBTA transit stop
   - **No API key required** (free public API)

3. **FEMA Flood Zone Enricher** (`fema_enricher.py`)
   - Queries FEMA National Flood Hazard Layer API
   - Classifies flood risk (High/Medium/Low/Minimal)
   - **No API key required** (free public API)

4. **MassGIS Orthoimagery Enricher** (`orthoimagery_enricher.py`)
   - Downloads aerial imagery from MassGIS WMS service
   - Saves images to `data/enriched/images/aerial/`
   - **No API key required** (free public API)

### New Features Added

The enrichment pipeline adds these columns to the project dataset:

| Column | Type | Source | Description |
|--------|------|--------|-------------|
| `data_validity` | string | Validation | valid/placeholder_value/not_real_project |
| `street_view_image` | string | Street View | Path to street view image |
| `has_street_view` | boolean | Street View | Whether image was retrieved |
| `latitude` | float | Geocoding | Geocoded latitude |
| `longitude` | float | Geocoding | Geocoded longitude |
| `geocode_confidence` | float | Geocoding | Confidence score (0-1) |
| `zoning_code` | string | MassGIS | Zoning classification code |
| `zoning_description` | string | MassGIS | Zoning type description |
| `transit_distance_m` | float | MassGIS | Distance to nearest T stop (meters) |
| `nearest_t_stop` | string | MassGIS | Name of nearest MBTA station |
| `flood_zone` | string | FEMA | FEMA flood zone classification |
| `flood_risk_level` | string | FEMA | High/Medium/Low/Minimal |
| `aerial_image` | string | Orthoimagery | Path to aerial image |
| `has_aerial` | boolean | Orthoimagery | Whether aerial image was retrieved |

## Usage

### Setup

1. **Install dependencies**:
```bash
pip install -r requirements.txt
```

2. **Configure API keys** (create `.env` file):
```bash
cp .env.example .env
# Edit .env and add your Google API key
```

3. **Verify data collection** completed:
```bash
# Check that you have raw data
ls data/raw/tabular/
```

### Running the Pipeline

**Full enrichment pipeline**:
```bash
python -m src.pipeline_enrich
```

**Clean data only** (no enrichment):
```bash
python -m src.pipeline_enrich --clean-only
```

**Skip specific enrichers**:
```bash
# Skip Street View (if no API key)
python -m src.pipeline_enrich --skip-streetview

# Skip multiple enrichers
python -m src.pipeline_enrich --skip-streetview --skip-aerial
```

### Output Files

After running the pipeline, you'll find:

```
data/
├── processed/
│   ├── projects_validated.parquet   # All projects with validity flags
│   └── projects_clean.parquet        # Only valid projects
├── enriched/
│   ├── project_features.parquet      # Final enriched dataset
│   ├── images/
│   │   ├── street_view/             # Street view images
│   │   └── aerial/                  # Aerial imagery
│   └── metadata/
│       ├── enrichment_report.json    # Coverage statistics
│       ├── streetview_metadata.json
│       ├── massgis_metadata.json
│       ├── fema_metadata.json
│       └── orthoimagery_metadata.json
```

## API Keys and Rate Limits

### Google Maps API

- **Required for**: Street View images and geocoding
- **Get key at**: https://console.cloud.google.com/apis/credentials
- **Required APIs**:
  - Street View Static API
  - Geocoding API
- **Free tier**: $200/month credit (~71,000 Street View requests)
- **Cost**: $2.83 per 1,000 Street View requests after free credit
- **Rate limit**: Configured at 0.1 seconds between requests

### MassGIS (No API Key)

- **Free**: No API key or registration required
- **Rate limit**: Configured at 0.5 seconds between requests
- **Services used**:
  - ArcGIS REST services for spatial queries
  - WMS service for aerial imagery

### FEMA NFHL (No API Key)

- **Free**: No API key or registration required
- **Rate limit**: Configured at 0.5 seconds between requests

## Data Validation

The pipeline validates projects and filters them into categories:

1. **valid**: Projects with target amount > $1 (suitable for regression)
2. **placeholder_value**: Projects with $0 or $1 amounts (filtered out)
3. **not_real_project**: Boston Bids navigation links (filtered out)

Expected result: **37 valid projects** (20 USAspending + 17 Boston permits)

## Enrichment Coverage

After running the pipeline, check `data/enriched/metadata/enrichment_report.json` for:

- Number of projects enriched by each source
- Coverage percentage for each feature
- Statistics on geocoding confidence
- Feature value distributions

## Architecture

### Module Structure

```
src/
├── enrichers/
│   ├── __init__.py
│   ├── base.py                    # BaseEnricher abstract class
│   ├── streetview_enricher.py     # Google Street View
│   ├── massgis_enricher.py        # MassGIS spatial data
│   ├── fema_enricher.py           # FEMA flood zones
│   └── orthoimagery_enricher.py   # Aerial imagery
├── processors/
│   └── tabular.py                 # Updated with validate_project()
└── pipeline_enrich.py             # Orchestration script
```

### Extensibility

To add new enrichers:

1. Create a new enricher class extending `BaseEnricher`
2. Implement `enrich(df)` method
3. Implement `get_feature_columns()` method
4. Add to `pipeline_enrich.py` orchestration

## Next Steps (Deferred)

The following enrichers are planned but deferred pending API key signup:

- **Census ACS API**: Demographics data (requires free key)
- **BLS PPI API**: Material cost trends (requires free key)
- **FRED API**: Economic indicators (requires free key)
- **Davis-Bacon Wages**: Prevailing wages (requires free key)

Additional Tier 2 enrichers (moderate effort):
- SAM.gov Entity API (contractor details)
- BPDA Project Filings (comprehensive documents)
- MEPA Portal (environmental review)
- Boston Assessing (property valuations)

## Troubleshooting

### No projects have coordinates

If Street View/MassGIS/FEMA enrichment finds no coordinates:
- Check that geocoding is working (needs Google API key)
- Verify projects have address fields populated
- Federal contracts (USAspending) may lack street addresses

### Aerial imagery fails

MassGIS orthoimagery service can be slow or rate-limited:
- Increase rate limit delay in config
- Run enrichment in smaller batches
- Check MassGIS service status

### Street View images empty

Google returns 200 status even when no imagery exists:
- Some locations have no Street View coverage
- Check `has_street_view` field to see success rate
- Urban areas (Boston) should have good coverage

## Performance

Expected runtime for 37 projects:
- Data cleaning: < 1 second
- Street View (with API key): ~2-3 minutes
- MassGIS: ~1-2 minutes
- FEMA: ~1-2 minutes
- Orthoimagery: ~2-3 minutes

**Total**: ~5-10 minutes for full enrichment pipeline
