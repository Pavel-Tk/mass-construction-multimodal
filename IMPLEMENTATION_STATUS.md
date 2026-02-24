# Phase 2 Implementation Status

## Completed Sprints (16/19 tasks)

### ✅ Sprint 1: Visual Fixes (5/5)
- Task 1.1: Re-downloaded missing satellite images (15→18)
- Task 1.2: Increased Mapillary search radius (100m→300m)
- Task 1.3: Multi-heading Street View (0/90/180/270°)
- Task 1.4: Multi-zoom satellite (levels 13/15/17)
- Task 1.5: Cambridge + Somerville collectors

### ✅ Sprint 2: Document Modality (4/4)
- Task 2.1: Document downloader for PDFs
- Task 2.2: PDF extractors in enrichment pipeline
- Task 2.3: Tabular extractor for bid schedules
- Task 2.4: Document fields in parquet schema

### ✅ Sprint 3: Structured Enrichment (4/4)
- Task 3.1: GTFS transit fallback (no API needed)
- Task 3.2: Boston parcel/assessor data join
- Task 3.3: Census ACS tract features
- Task 3.4: City centroid geocoding for federal contracts

### ✅ Sprint 4: Phase 2 Sources (3/3)
- Task 4.1: COMMBUYS collector enabled (requires credentials)
- Task 4.2: MassDOT project database scraper
- Task 4.3: Date range expanded (2020→2015)

### ⏳ Sprint 5: Embeddings (0/3)
- Task 5.1: CLIP image embeddings
- Task 5.2: Text embeddings (Sentence Transformers)
- Task 5.3: Embedding store with index

---

## Quick Start Commands

**Run enrichment with new features:**
```bash
python -m src.pipeline_enrich
```

**Collect data from new sources:**
```bash
python run_pipeline.py --limit 100
```

**Check dataset stats:**
```bash
python -c "import pandas as pd; df = pd.read_parquet('data/enriched/project_features.parquet'); print(f'{len(df)} projects, {len(df.columns)} features')"
```

---

## Next Actions

1. **Execute enrichment pipeline** to activate:
   - GTFS transit distances
   - Multi-zoom satellite
   - City centroid geocoding
   - Document extraction

2. **Run collection** to grow dataset:
   - Cambridge building permits
   - Somerville bid listings
   - Historical federal contracts (2015-2020)

3. **Implement Sprint 5** for embeddings

4. **Train baseline models** on tabular data while dataset grows

---

## Dataset Growth Projections

**Current:** 38 projects

**After new collection (limited):** 100-150 projects
- Cambridge: +50-100
- Somerville: +10-20
- Historical federal: +20-50

**After full collection (no limit):** 300+ projects
- Cambridge: +150/year
- Somerville: +20/year
- COMMBUYS: +500/year (needs credentials)
- MassDOT: +50

**Multimodal readiness:** 300+ projects with 90% satellite, 50% documents, 100% geospatial
