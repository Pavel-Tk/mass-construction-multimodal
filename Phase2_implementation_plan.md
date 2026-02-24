# Phase 2 Implementation Plan: Dataset Improvement for Better Predictions

## Current State Summary

**Critical weaknesses that limit predictive accuracy:**

| Problem | Impact |
|---|---|
| 38 total projects (20 usable for image models) | Too small for any neural approach |
| 4/38 (11%) street-level images | Street view barely present |
| Two disconnected populations ($36K vs $50M median) | Single regression model is confused by scale |
| Descriptions avg 57 chars | Insufficient text signal |
| PDF extractor built but never used | Untapped document modality |
| MassGIS transit features all failed | Missing spatial signal |
| No pre-computed embeddings | Dataset not ML-ready |

---

## Improvement Strategy

Organized by highest impact to prediction quality, with multimodal density as the primary objective.

---

## Track 1: Volume — Get More Projects

The single biggest bottleneck is sample count. 38 projects cannot train any model that uses visual features.

### 1.1 Expand Geographic Scope

Add Massachusetts city open data portals alongside Boston. Each is a REST API with no credentials.

**New collectors to build** (pattern: clone `api_collectors.py:DataBostonCollector`, swap dataset ID):

| City | Source | Endpoint | Est. Projects |
|---|---|---|---|
| Cambridge | data.cambridgema.gov | Building permits | ~200/yr |
| Somerville | data.somervillema.gov | Building permits | ~150/yr |
| Worcester | worcesterma.gov/open-data | Permits + bids | ~100/yr |
| Quincy | CKAN API | Permits | ~80/yr |
| Springfield | data.springfield.gov | Bids + permits | ~60/yr |

**Implementation**: Each city collector outputs to the same `PROJECT_SCHEMA`, so the rest of the pipeline is unchanged. Add `location_city` as a feature (already in schema).

### 1.2 Enable Phase 2 Sources (Already Configured)

COMMBUYS, BidExpress, and BidNet are already defined in `sources.yaml` — they just need accounts and `enabled: true`.

- **COMMBUYS**: All MA state agency construction contracts. Estimated 500+ projects/year with full bid tabulations.
- **BidExpress**: MassDOT detailed results with item-level cost breakdowns — extremely high signal for regression.
- **BidNet**: Municipal bids across all MA cities — addresses the geographic gap.

Priority: **COMMBUYS first** (largest volume, public agency, most structured data).

### 1.3 Extend Date Range

Current: 2020-01-01 to present. The USAspending API has data back to 2008. Change `config.yaml`:

```yaml
collection:
  date_range:
    start: "2015-01-01"
```

USAspending federal contracts from 2015 onward adds ~150+ additional MA construction awards at large values. Good for the upper tail of the distribution.

### 1.4 MassDOT Project Database (No Auth)

MassDOT publishes a project database at `https://www.massdotprojects.com`. It includes:
- Highway, bridge, and transit construction projects statewide
- Estimated costs, bid results, contractor names
- Often includes PDF bid documents

Build `MassDOTProjectsCollector` in `scrape_collectors.py`. This is all public data.

**Target**: 50+ additional large infrastructure projects with complete bid history.

---

## Track 2: Visual Coverage — Fix Gaps and Add Modalities

### 2.1 Immediate Fixes (Hours of Work)

**Satellite re-download** — 3 images failed due to DNS errors. Re-run:
```bash
python -m src.pipeline_enrich --skip-streetview --skip-geocode
```
Expected: +3 satellite images, bringing satellite coverage to 18/18 geocoded projects.

**Mapillary search radius** — Increase from 100m to 300m in `mapillary_enricher.py`. Boston streets have gaps; 300m catches imagery from intersections. Expected: +4–8 additional street views.

### 2.2 Google Street View — Enable for All Geocoded Projects

The `streetview_enricher.py` is already implemented. Enable the Street View Static API in Google Cloud Console (free tier covers 18 images at $0.007/image = ~$0.13). This brings street-level coverage from 4 to 18 projects.

Also: capture **4 headings** (0°, 90°, 180°, 270°) per location to give the model full context around the site. This is a 4× multiplier on street-level images with ~3 minutes of code change.

### 2.3 City Centroid Geocoding for Federal Contracts

The 20 federal contracts have no street address — only city/state. They currently get no images. Strategy:

1. Use the project description + contractor name to do a **web search** for the real project address (many large contracts are public news).
2. For the ~10 that can't be resolved: geocode to **city centroid** (Boston: 42.3601, -71.0589) and tag them `geocode_type: "city_centroid"`.
3. Pull satellite imagery at city-centroid coordinates, using a **wider zoom** (zoom level 14 vs 17) to show the general area.

This brings satellite coverage from 15/38 to potentially 30+/38.

### 2.4 Multi-Scale Satellite Imagery

Currently: single 600×600 image at zoom=17 (~neighborhood block level).

Add two additional zoom levels per project:
- **Zoom 15** (~district level, 2km radius): shows neighborhood density, land use mix
- **Zoom 13** (~city quadrant level, 8km radius): shows regional context, proximity to downtown

This triples visual data per project with no new API calls (OSM tiles are free). The three scales encode context at different granularities — a strong signal for cost (downtown high-rise vs suburban warehouse).

**Implementation**: Modify `satellite_enricher.py` to download at multiple zoom levels. Store as `satellite_z17`, `satellite_z15`, `satellite_z13`.

### 2.5 Bing Maps Bird's-Eye Imagery

Bing Maps provides oblique aerial imagery (Bird's Eye) at 4 cardinal orientations — a fundamentally different perspective from vertical satellite that reveals building height and facade quality. The Bing Maps Imagery API is free for up to 125,000 requests/year.

Build `BingBirdsEyeEnricher` in `src/enrichers/`. For each geocoded project, download:
- North-facing oblique
- South-facing oblique
- East + West optional

**Why this matters for prediction**: Building height, materials, and construction complexity are clearly visible in oblique imagery — not in vertical satellite. A 4-story masonry renovation costs very differently from a wood-frame 1-story addition even at the same footprint.

### 2.6 Historical Satellite Comparison (Pre/Post)

For any project with a known `permit_date` or `award_date`, pull **two** satellite images:
- **Before**: 6 months prior to permit date (via Google Earth Engine or NASA Worldview)
- **After**: current state (already collected)

The difference image encodes project scope directly — a completely cleared lot that becomes a 10-story building is high cost; an existing building with minor exterior changes is low cost. This is a uniquely powerful signal.

**Implementation**: Use Google Earth Engine Python API (free academic tier). Build `HistoricalSatelliteEnricher`. Store as `satellite_before`, `satellite_after`, and a pixel-diff `satellite_delta`.

---

## Track 3: Document Modality — PDF Extraction

The `pdf_extractor.py` and `drawing_extractor.py` are already built but the pipeline never calls them. This is the highest-untapped modality.

### 3.1 Identify and Download Bid Documents

**Sources of PDFs:**
- Boston.gov bid pages often link to scope-of-work PDFs
- MassDOT bidx.com has full bid tabulation PDFs for every project
- USAspending `detail_link` field (currently 0% populated) links to sam.gov which has contract attachments
- COMMBUYS (Phase 2) has full document packages

**New collector method**: `collect_documents(project_id, source_url)` — scrape the project detail page, find PDF links, download to `data/raw/documents/`.

### 3.2 Extract Three Modalities from PDFs

Once downloaded, run through the existing extractors:

**Text extraction** (`pdf_extractor.py`):
- Scope of work (what's being built)
- Technical specifications (materials, methods)
- Bid schedule items (structured cost line items)

Result: Replace the 57-char stub descriptions with 500–5000 word documents per project. This transforms the text modality from weak to strong.

**Image extraction** (`pdf_extractor.py`):
- Site plans (top-down layout)
- Architectural drawings (floor plans, elevations)
- Structural diagrams

These are a distinct visual modality from satellite/street imagery — they show the design intent rather than the existing site. Critical for predicting new-construction costs.

**Table extraction** (new: add `tabular_extractor.py`):
- Bid schedule = line-item breakdown: "100 cubic yards of concrete @ $X"
- These item quantities are the ground truth of cost drivers
- For training: use for projects where we have them; for prediction: the model learns to predict these from images

### 3.3 Store Documents in Parquet

Add to `project_features.parquet`:
- `document_text`: full extracted text (or path to .txt file for long docs)
- `document_page_count`: proxy for project complexity
- `drawing_images`: list of paths to extracted drawing images
- `has_documents`: boolean flag

---

## Track 4: Structured Feature Enrichment

### 4.1 Fix MassGIS Transit Distance

The `massgis_enricher.py` had network errors — all `transit_distance_m` values are null. Retry with:
- Longer timeout (60s vs 30s)
- Fallback to GTFS static feed (MBTA publishes a free GTFS zip with all stop coordinates)

With the GTFS fallback: compute distance locally using Shapely without any API call. This is 100% reliable.

**Implementation**: Download `https://cdn.mbtace.com/archive/MBTA_GTFS.zip`, load stops.txt, compute nearest stop distance in `massgis_enricher.py` as a pure Shapely spatial join.

### 4.2 Parcel / Assessor Data

For Boston properties, the Assessing Department publishes parcel-level data on data.boston.gov (dataset `062fc6fa-b5ff-4270-86cf-202225e40858`). Join on address to get:

- `assessed_land_value` — lot value independent of structure
- `assessed_building_value` — existing structure value (high value = likely renovation)
- `lot_area_sqft` — actual parcel size
- `year_built` — existing building age (older = more complex renovation)
- `num_floors` — building height
- `building_use_code` — residential vs commercial vs industrial

These 6 features are extremely high signal for cost prediction and are a free API call.

### 4.3 US Census ACS Neighborhood Features

For each geocoded project, query the Census Bureau API (`api.census.gov`) for the Census Tract:

- Median household income
- Median home value
- Population density (people/sq mile)
- Renter-occupied % (proxy for neighborhood type)
- Labor force in construction trades (local contractor availability)

These encode construction market conditions — renovation costs more in high-income neighborhoods because labor and materials are priced accordingly. Free API, no key required for basic use.

### 4.4 RSMeans Construction Cost Index (CCI)

RSMeans publishes city cost multipliers that adjust national average construction costs to local markets. The city-level multipliers are publicly available in their annual reports and several academic datasets.

Add `cci_multiplier` as a feature: city-specific cost adjustment index. For Boston vs Worcester vs Springfield, these differ by 15–25%, which is significant for regression.

---

## Track 5: Pre-Computed Embeddings — Make the Dataset ML-Ready

Rather than shipping raw images and text, pre-compute embeddings so researchers can use the dataset immediately without GPU setup.

### 5.1 CLIP Image Embeddings

For every image (satellite, street view, PDF drawings), compute CLIP (ViT-L/14) embeddings offline and store as numpy arrays in the parquet file.

```
satellite_z17_clip: float32[768]
satellite_z15_clip: float32[768]
streetview_clip: float32[768]
drawing_clip: float32[768]
```

CLIP is preferred over ResNet because it has a shared embedding space with text — enabling cross-modal retrieval and zero-shot features like "what's the similarity between this satellite image and the text 'large steel frame warehouse'".

**Implementation**: Add `src/processors/embedding_processor.py` using `transformers` or `open_clip` library.

### 5.2 Text Embeddings

For `description` and the full document text, compute embeddings using `sentence-transformers/all-mpnet-base-v2`:

```
description_embedding: float32[768]
document_embedding: float32[768]  (mean-pooled over document chunks)
```

This replaces TF-IDF as the baseline text representation and enables semantic similarity queries.

### 5.3 Structured Embedding Store

Store embeddings alongside the parquet in an efficient format:

```
data/enriched/
├── project_features.parquet         (tabular + metadata + image paths)
├── embeddings/
│   ├── clip_satellite_z17.npy       (N × 768)
│   ├── clip_satellite_z15.npy       (N × 768)
│   ├── clip_streetview.npy          (N × 768)
│   ├── clip_drawings.npy            (N × 768)
│   ├── text_description.npy         (N × 768)
│   └── text_document.npy            (N × 768)
└── images/
    ├── satellite/z17/*.jpg
    ├── satellite/z15/*.jpg
    ├── streetview/*.jpg
    └── drawings/*/page_*.png
```

An index file `embeddings/index.json` maps `project_id` → row index in each .npy file.

---

## Target Dataset Profile (Post-Phase 2)

| Metric | Current | Target |
|---|---|---|
| Total projects | 38 | 300+ |
| Projects with satellite imagery | 15 (39%) | 280+ (90%) |
| Projects with street-level imagery | 4 (11%) | 120+ (40%) |
| Projects with PDF documents | 0 (0%) | 150+ (50%) |
| Projects with architectural drawings | 0 (0%) | 80+ (27%) |
| Mean description length | 57 chars | 800+ chars |
| Pre-computed CLIP embeddings | None | All images |
| Pre-computed text embeddings | None | All projects |
| Satellite zoom levels | 1 | 3 |
| Total images | 19 | 1,000+ |

---

## Implementation Order

### Sprint 1 — Volume and Visual Fixes (Highest ROI)
1. Re-download 3 missing satellite images
2. Increase Mapillary radius to 300m
3. Enable Google Street View (4 headings per site)
4. Add zoom levels 15 and 13 to satellite enricher
5. Add Cambridge + Somerville city collectors

### Sprint 2 — Document Modality
6. Build document downloader (scrape PDF links from source pages)
7. Wire `pdf_extractor.py` into `pipeline_enrich.py`
8. Add table extractor for bid schedules
9. Update parquet schema with document fields

### Sprint 3 — Structured Enrichment
10. GTFS-based transit distance (replaces broken MassGIS call)
11. Boston parcel/assessor data join
12. Census ACS tract features
13. City centroid geocoding for federal contracts

### Sprint 4 — Phase 2 Sources
14. Enable COMMBUYS collector (largest volume gain)
15. MassDOT project database scraper
16. Expand date range to 2015

### Sprint 5 — Embeddings and ML Readiness
17. CLIP embeddings for all images
18. Sentence-transformer embeddings for all text
19. Embedding store with index.json
20. Historical satellite comparison (Google Earth Engine)
21. Bing Bird's Eye imagery

---

## Why This Improves Predictions

**Volume**: Going from 38 to 300+ projects crosses the threshold where CLIP+MLP models become viable. With 38 samples, any visual feature leads to overfitting. With 300+, learned visual features start to generalize.

**Multi-scale satellite**: Cost correlates with urban density at multiple scales. A downtown infill project in a dense block costs differently from an identical building in a suburban commercial strip. Multi-scale encodes this without any hand-crafted features.

**PDF drawings**: The technical drawing images are directly causally related to cost — they show what is being built. A model that can read a floor plan should outperform one that can only see the current site from orbit.

**Document text**: Replacing 57-char stubs with 1,000+ word scope-of-work documents transforms the text modality from nearly useless to the strongest single predictor.

**Pre-bid vs post-award split**: With historical satellite (before/after), the model learns to predict cost from site conditions rather than just project description — a more generalizable representation.

**CLIP embeddings**: Enable cross-modal learning out-of-the-box. A model can learn that satellite images that are semantically similar to "dense urban residential block" predict higher per-sqft costs, without needing explicit feature engineering.
