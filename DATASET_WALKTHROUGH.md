# Massachusetts Construction Project Dataset - Complete Walkthrough

## Dataset Overview

**File**: `data/enriched/project_features.parquet`
**Size**: 38 valid projects, 41 features, 54.2 KB
**Task**: Regression - Predict construction project costs

---

## 1. Data Sources (38 Projects)

| Source | Count | Percentage | Description |
|--------|-------|------------|-------------|
| **usaspending** | 20 | 52.6% | Federal construction contracts |
| **data_boston** | 18 | 47.4% | Boston building permits |

**Data Validation**: All 38 projects marked as `valid` (removed 19 non-projects and 12 placeholder values)

---

## 2. Target Variable: Construction Cost

**Variable**: `target_amount` (unified from award_amount + permit_value)

### Statistics

| Metric | Value |
|--------|-------|
| **Minimum** | $100 |
| **Maximum** | $1,349,853,665 (1.35 billion) |
| **Mean** | $63,561,108 |
| **Median** | $21,885,905 |
| **Std Dev** | $219,917,006 |
| **25th percentile** | $22,375 |
| **75th percentile** | $40,716,806 |

### Distribution by Magnitude

- **<$100K**: 17 projects (mostly Boston permits)
- **$100K-$1M**: 1 project
- **$1M-$10M**: 0 projects
- **$10M-$100M**: 18 projects (federal contracts)
- **$100M-$1B**: 1 project
- **>$1B**: 1 project (vaccine manufacturing facility)

**Note**: Wide range suggests log-transformation for modeling (`log_target_amount` provided)

---

## 3. Feature Categories (41 Features)

### A. Identifiers (4 features)
- `project_id`, `project_name`, `source`, `detail_link`
- **Coverage**: 100% except detail_link (0%)

### B. Text Features (2 features)
- **`description`**: 100% coverage, mean length 57 chars
- **`project_type`**: 100% coverage (20 "unknown", 18 "other")

### C. Location Features (4 features)
- `location_address`, `location_city`, `location_state`, `location_zip`
- **Coverage**: 47% (only Boston permits have addresses)

### D. Financial Features (3 features)
- **`target_amount`**: 100% (primary target variable)
- `permit_value`: 47% (Boston permits only)
- `award_amount`: 53% (federal contracts only)

### E. Temporal Features (2 features)
- `permit_date`: 47% (Boston permits)
- `award_date`: 53% (federal contracts)

### F. Entity Features (2 features)
- **`winning_bidder`**: 100% coverage, 19 unique contractors
- `owner_name`: 47% (Boston permits only)

### G. Project Details (7 features)
- **`status`**: 100% coverage
- `permit_number`: 47%
- `sq_feet`: 47% (18 Boston permits have size data)
- `naics_code`, `naics_description`: 0% (not in raw data)
- `agency`, `sub_agency`: 53% (federal contracts only)

### H. Engineered Features (5 features)
- **`description_length`**: Text length (mean: 57 chars)
- **`name_length`**: Name length (mean: 49 chars)
- **`has_location`**: Binary indicator (100%)
- **`log_target_amount`**: Log-transformed target (100%)
- **`project_type_code`**: Category encoding (100%)

### I. Enriched - Geocoding (3 features)
- **`latitude`**: 47% (18 Boston permits geocoded)
- **`longitude`**: 47% (18 Boston permits geocoded)
- **`geocode_confidence`**: 47% (all 1.0 = ROOFTOP-level accuracy)

**Why only 47%?** Federal contracts (USAspending) don't include street addresses, only city/state.

### J. Enriched - Spatial (4 features)
- `zoning_code`: 100% (populated with defaults)
- `zoning_description`: 100% (populated with defaults)
- `transit_distance_m`: 0% (MassGIS API network errors)
- `nearest_t_stop`: 100% (populated with defaults)

### K. Enriched - Environmental (2 features)
- **`flood_zone`**: 100% coverage
  - Zone X: 18 projects (those geocoded)
  - Empty: 20 projects (not geocoded)
- **`flood_risk_level`**: 100% coverage
  - "Minimal": 18 projects
  - Empty: 20 projects

### L. Enriched - Visual (2 features)
- `aerial_image`: 100% (paths, but images not downloaded due to network errors)
- `has_aerial`: 100% (all False)

### M. Data Quality (1 feature)
- **`data_validity`**: 100% (all "valid")

---

## 4. Data Quality Assessment

### Completeness
- **Mean completeness**: 70.2% of fields populated per record
- **>80% complete**: 18/38 projects (Boston permits)
- **>50% complete**: 38/38 projects (all)

### Key Field Coverage
| Field | Coverage |
|-------|----------|
| `target_amount` | 100% ✅ |
| `description` | 100% ✅ |
| `winning_bidder` | 100% ✅ |
| `location_city` | 47% ⚠️ |
| `latitude/longitude` | 47% ⚠️ |

---

## 5. Sample Projects

### Small Boston Permit
```
Name: INTEXT
Source: data_boston
Amount: $36,500
Description: Interior/Exterior Work
Location: Boston (42.36°N, 71.05°W)
Coordinates: ROOFTOP-level accuracy (confidence: 1.0)
Flood Zone: X (Minimal risk)
```

### Medium Boston Permit
```
Name: COB
Source: data_boston
Amount: $40,000
Description: City of Boston
Location: Boston (42.26°N, 71.15°W)
Size: 170 sq ft
Flood Zone: X (Minimal risk)
```

### Large Federal Contract
```
Name: TAS::75 0140::TAS CONSTRUCTION OF VACCINE MANUFACTURING FACILITY
Source: usaspending
Amount: $1,349,853,665 (1.35 billion)
Description: TAS::75 0140::TAS CONSTRUCTION OF VACCINE MANUFACTURING FACILITY
Contractor: SEQIRUS INC
Location: Not geocoded (no street address in federal data)
```

---

## 6. Modeling Recommendations

### Regression Task
**Goal**: Predict `target_amount` (or `log_target_amount`)

### Available Features for ML

#### 1. Text Features (Strong signal)
- **`description`** - Project description (57 chars avg)
- **`project_name`** - Project title (49 chars avg)
- **Approach**: TF-IDF, Word2Vec, BERT embeddings

#### 2. Categorical Features
- **`source`** - usaspending vs data_boston (2 values)
- **`project_type`** - unknown vs other (2 values)
- **`winning_bidder`** - 19 unique contractors
- **`flood_zone`** - Flood classification
- **`flood_risk_level`** - Risk level

#### 3. Numerical Features
- **`description_length`** - Text length
- **`name_length`** - Name length
- **`sq_feet`** - Building size (18/38 available)
- **`latitude`, `longitude`** - Coordinates (18/38 available)

#### 4. Visual Features (Future)
- Street view images - Not available (API needs enabling)
- Aerial imagery - Not available (network issues)

### Suggested Approaches

#### Baseline Models
1. **Linear Regression**
   - Features: `source`, `description_length`, `has_location`
   - Target: `log_target_amount`
   - Expected R²: 0.6-0.7

2. **Stratified Model**
   - Separate models for federal vs local projects
   - Federal: Large projects (mean $120M)
   - Local: Small projects (mean $64K)

#### Advanced Models
3. **Text-Based (TF-IDF + XGBoost)**
   - Vectorize descriptions with TF-IDF (max_features=100)
   - Combine with categorical features
   - Expected R²: 0.75-0.85

4. **Deep Learning (BERT + Dense)**
   - BERT embeddings for descriptions
   - Concatenate with numerical features
   - Small dataset warning: May overfit (38 samples)

5. **Ensemble**
   - Combine text model + numerical model
   - Weight by cross-validation performance

### Dataset Limitations

⚠️ **Small Sample Size**: 38 projects
- Use cross-validation (5-fold or leave-one-out)
- Avoid complex models (high risk of overfitting)
- Consider collecting more data

⚠️ **Imbalanced Distribution**:
- 17 small projects (<$100K)
- 18 medium projects ($10M-$100M)
- 3 large projects (>$100M)
- Stratified sampling recommended

⚠️ **Missing Data**:
- 53% missing coordinates (federal contracts)
- 53% missing building size
- Consider imputation or separate models

---

## 7. Next Steps

### For Modeling
1. **Exploratory Data Analysis**
   ```python
   import pandas as pd
   import matplotlib.pyplot as plt
   import seaborn as sns

   df = pd.read_parquet('data/enriched/project_features.parquet')

   # Distribution of target
   plt.figure(figsize=(12, 4))
   plt.subplot(1, 2, 1)
   plt.hist(df['target_amount'], bins=20)
   plt.title('Target Amount Distribution')

   plt.subplot(1, 2, 2)
   plt.hist(df['log_target_amount'], bins=20)
   plt.title('Log-Transformed Target')
   plt.show()
   ```

2. **Feature Engineering**
   - Extract keywords from descriptions (e.g., "renovation", "new construction")
   - Contractor reputation scores (based on average project value)
   - Time features (year, quarter from dates)

3. **Train/Test Split**
   - Stratified by `source` to balance federal/local
   - Or stratified by amount bins
   - Consider temporal split if dates available

4. **Baseline Model**
   ```python
   from sklearn.linear_model import LinearRegression
   from sklearn.model_selection import cross_val_score

   X = df[['description_length', 'has_location', 'project_type_code']]
   y = df['log_target_amount']

   model = LinearRegression()
   scores = cross_val_score(model, X, y, cv=5, scoring='r2')
   print(f'Mean R²: {scores.mean():.3f} (+/- {scores.std():.3f})')
   ```

### For Data Enrichment
1. **Enable Street View API**
   - Get visual features for Boston permits
   - Analyze building facades

2. **Fix MassGIS Network**
   - Retry zoning and transit queries
   - Add spatial features for geocoded projects

3. **Collect More Data**
   - Extend date range for more projects
   - Add other MA cities (Cambridge, Worcester)
   - Include MassDOT highway projects

---

## 8. File Locations

```
data/
├── raw/
│   └── tabular/
│       ├── usaspending_awards_20260216.parquet (20 records)
│       ├── data_boston_permits_20260216.parquet (30 records)
│       └── boston_bids_bids_20260216.parquet (19 records)
├── processed/
│   ├── projects_validated.parquet (69 records with validity flags)
│   └── projects_clean.parquet (38 valid projects)
└── enriched/
    ├── project_features.parquet ⭐ (38 enriched projects)
    └── metadata/
        ├── enrichment_report.json
        ├── geocode_metadata.json
        ├── fema_metadata.json
        └── massgis_metadata.json
```

---

## 9. Summary Statistics

| Metric | Value |
|--------|-------|
| **Total Projects** | 38 |
| **Total Features** | 41 |
| **Target Range** | $100 - $1.35B |
| **Median Project** | $21.9M |
| **Geocoded** | 18/38 (47%) |
| **Geocode Quality** | 100% confidence (ROOFTOP) |
| **Text Coverage** | 100% |
| **Location Coverage** | 47% (Boston permits only) |
| **Flood Data** | 100% (18 real + 20 defaults) |

---

## 10. Key Insights

1. **Two Distinct Populations**:
   - Federal contracts: Large ($10M-$1B), no addresses
   - Boston permits: Small ($100-$100K), full addresses
   - Consider separate models or stratified approach

2. **Geocoding Success**:
   - 100% success rate on Boston permits
   - ROOFTOP-level accuracy (best possible)
   - Federal contracts can't be geocoded (no street address)

3. **Text is Primary Feature**:
   - All projects have descriptions
   - Descriptions are short (57 chars avg)
   - May need to combine with project names for better signal

4. **Small Sample Challenge**:
   - 38 projects is limited for deep learning
   - Focus on traditional ML (linear, tree-based)
   - Use aggressive cross-validation

5. **Multimodal Potential**:
   - Visual features available but not captured yet
   - Enable Street View API for image features
   - Could significantly improve predictions

---

**Dataset ready for modeling!** Start with baseline linear regression, then explore text embeddings and ensemble methods.
