# Dataset State Summary - Phase 2 Implementation

**Date:** 2026-02-17
**Projects:** 38
**Features:** 36
**Sources:** USAspending (20), data.boston.gov (18)

---

## Current Modality Coverage

### ✅ Strong Modalities

**Tabular Data: 100%**
- All 38 projects have structured features
- Target variable (award_amount): 100% ($100 - $1.35B, median $21.9M)
- Basic engineered features: 100%

**Text Data: 92%**
- 35/38 projects have descriptions
- Mean length: 57 characters

### ⚠️ Weak Modalities

**Geospatial: 47% (18/38)**
- Federal contracts lack street addresses
- **Fix ready:** City centroid geocoding will bring to 100%

**Satellite Imagery: 50% (19 images)**
- Multi-zoom not yet run (will create 18×3=54 images)
- **Fix ready:** Run enrichment pipeline

**Street-Level: 11% (4 images)**
- Mapillary only, Street View not run
- **Fix ready:** Multi-heading Street View will create 18×4=72 images

**Documents: 0%**
- No PDFs downloaded yet
- **Fix ready:** Document downloader built, needs execution

**Structured Enrichment: 0%**
- GTFS transit, parcel, Census enrichers built but not run
- **Fix ready:** Run enrichment pipeline

**Embeddings: 0%**
- No pre-computed CLIP or text embeddings
- **Status:** Sprint 5 implementation needed

---

## ML Task Readiness

### ❌ NOT READY: Multimodal Neural Networks
- **Issue:** Only 18 projects with satellite imagery
- **Need:** 1000+ samples for visual models, we have 18
- **Require:** Dense multi-modal coverage

### ✅ READY: Baseline Models
- Tabular-only regression (Random Forest, XGBoost): 38 samples
- Text-only regression (BERT): 35 samples with text
- Geospatial models (with centroid geocoding): up to 38 samples

### ⚠️ Partially Ready: Classic ML Ensemble
- Could work after Sprint 4-5 completion
- Tabular (38) + text (35) + geospatial (38) + satellite (18)

---

## Critical Gaps for Multimodal Success

### Volume: 38 → 300+ projects needed
- Cambridge/Somerville collectors: +150-350/year (built, not run)
- COMMBUYS: +500/year (enabled, requires credentials)
- Expanded date range: +historical (configured to 2015)

### Visual Density: 18 → 280+ with imagery
- Multi-zoom satellite: ready to run
- City centroid geocoding: ready to run
- Street View multi-heading: ready to run

### Document Modality: 0 → 50+ PDFs
- Document downloader built
- Need to execute on projects with detail pages

---

## Recommended Execution Order

### 1. Run Enrichment Pipeline (Immediate)
```bash
python -m src.pipeline_enrich
```
Expected outcomes:
- City centroid geocoding: 18 → 38 projects with coords
- Multi-zoom satellite: 54 images
- GTFS transit distances: all 38 projects
- Document extraction: PDFs for available projects

### 2. Run Collection (Grow Dataset)
```bash
python run_pipeline.py --limit 100
```
Expected outcomes:
- Cambridge/Somerville: +50-100 projects
- Historical federal contracts: +projects
- Target: 100-150 total projects

### 3. Implement Sprint 5 (Embeddings)
- CLIP embeddings for satellite images
- Text embeddings for descriptions
- Store in data/enriched/embeddings/

### 4. Full Collection (Critical Mass)
- Remove limit, collect all available data
- Target: 300+ projects
- 90% satellite, 50% documents, 100% geospatial

---

## Performance Expectations

**Current (38 projects):**
- Tabular models only
- MAPE: 50-100% (high variance due to small sample)
- R²: 0.2-0.4 (weak)

**After Sprint 4-5 (150 projects):**
- Tabular + text + geospatial ensemble
- MAPE: 30-50%
- R²: 0.4-0.6 (moderate)

**Target (300+ projects):**
- Full multimodal with satellite + documents
- MAPE: 20-30%
- R²: 0.6-0.8 (good)

---

## Data Quality Notes

**Valid targets:** 38/38 (100%) - all have award amounts
**Location coverage:** 18/38 (47%) - Boston permits have addresses
**Description quality:** Short (57 chars avg) but present
**Source balance:** 53% federal contracts, 47% Boston permits

**Key finding:** Federal contracts lack addresses but have city names
**Solution:** City centroid geocoding (Task 13) handles this

---

## Files Modified (Sprint 1-4)

**Sprint 1 - Visual Fixes:**
- src/enrichers/mapillary_enricher.py (radius: 100→300m)
- src/enrichers/streetview_enricher.py (multi-heading: 0/90/180/270°)
- src/enrichers/satellite_enricher.py (multi-zoom: 13/15/17)
- src/collectors/api_collectors.py (CambridgeOpenDataCollector)
- src/collectors/scrape_collectors.py (SomervilleBidsScraper)

**Sprint 2 - Documents:**
- src/collectors/document_downloader.py (NEW)
- src/extractors/tabular_extractor.py (NEW)
- src/pipeline_enrich.py (document extraction step)
- src/processors/tabular.py (document fields in schema)

**Sprint 3 - Structured Enrichment:**
- src/enrichers/massgis_enricher.py (GTFS fallback)
- src/enrichers/parcel_enricher.py (NEW - Boston assessor)
- src/enrichers/census_enricher.py (NEW - ACS demographics)
- src/enrichers/geocode_enricher.py (city centroids)

**Sprint 4 - Volume:**
- config/sources.yaml (COMMBUYS enabled, Cambridge/Somerville added)
- config/config.yaml (date range: 2020 → 2015)
- src/collectors/scrape_collectors.py (MassDOTProjectsScraper)

**Sprint 5 - Embeddings:**
- NOT YET IMPLEMENTED
