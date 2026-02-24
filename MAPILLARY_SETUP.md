# Mapillary Street-Level Imagery - Free Alternative to Google Street View

## Why Mapillary?

**Google Street View Issues:**
- API key/project mismatch errors
- Billing requirements
- Complex API enablement
- $0.05 per image (within free tier, but still requires billing)

**Mapillary Advantages:**
- ✅ **100% Free** - No billing account needed
- ✅ **2+ billion images** worldwide (crowdsourced)
- ✅ **Simple API** - Just sign up and get token
- ✅ **No project mismatch issues**
- ✅ **Good urban coverage** - Especially in major cities like Boston

---

## Quick Setup (2 minutes)

### 1. Get Mapillary Access Token

1. Go to: https://www.mapillary.com/developer
2. Click **"Sign Up"** or **"Log In"**
3. After login, click **"Register an Application"**
4. Fill in:
   - Application Name: `MA Construction Dataset`
   - Description: `Collecting street-level imagery for construction projects`
5. Click **"Register"**
6. Copy your **Client Token** (this is your access token)

### 2. Add to .env File

```bash
# Edit C:\Software_projects\Multimodal\dataset_v2\.env
MAPILLARY_ACCESS_TOKEN=your_token_here
```

### 3. Run Pipeline with Mapillary

```bash
# Skip Google Street View, use Mapillary instead
python -m src.pipeline_enrich --skip-streetview --use-mapillary

# Or run both (if you have Google API working)
python -m src.pipeline_enrich --use-mapillary
```

---

## What Mapillary Provides

For each geocoded project (18 in your dataset):
- ✅ Street-level photograph from nearest location
- ✅ Up to **2048x2048** resolution (configurable)
- ✅ Image capture date/time
- ✅ Compass angle (camera direction)
- ✅ Mapillary image ID for reference

**Output:**
- Images saved to: `data/enriched/images/mapillary/`
- Columns added:
  - `mapillary_image`: Path to downloaded image
  - `has_mapillary`: Boolean flag
  - `mapillary_image_id`: Unique Mapillary ID
  - `mapillary_captured_at`: When photo was taken

---

## Coverage Expectations

### Boston Coverage
- **Very Good** - Boston is well-covered by Mapillary
- Most streets have multiple images
- Urban areas better than residential

### Search Radius
- Default: 100 meters around each project
- Configurable in code: `MapillaryEnricher(radius=100)`

### What to Expect
- **Best case:** 15-18/18 images (83-100%)
- **Likely:** 12-15/18 images (67-83%)
- **Worst case:** 8-12/18 images (44-67%)

Some projects may not have coverage if:
- Location is newly developed
- Area hasn't been mapped by contributors
- Construction blocked street access

---

## Image Quality Comparison

| Feature | Google Street View | Mapillary |
|---------|-------------------|-----------|
| **Resolution** | 600x400 (default) | Up to 2048x2048 |
| **Coverage** | Near 100% in US | 70-90% in urban US |
| **Freshness** | Varies (often old) | Varies (crowdsourced) |
| **Cost** | $0.05/image (with billing) | **FREE** |
| **Quality** | Professional 360° cars | Consumer cameras/phones |
| **Consistency** | Very consistent | Varies by contributor |

**Bottom Line:**
- Google: More consistent, better coverage in rural areas
- Mapillary: Free, often newer in cities, higher resolution available

---

## Configuration Options

Edit `src/enrichers/mapillary_enricher.py` to customize:

```python
mapillary = MapillaryEnricher(
    storage=storage,
    access_token=token,
    image_size=2048,      # 256, 1024, or 2048
    rate_limit_delay=0.2  # Seconds between requests
)
```

**Image Sizes:**
- `256`: Thumbnail (fast, small files)
- `1024`: Medium quality (good balance)
- `2048`: Full resolution (larger files, slower)

---

## Expected Runtime

For 18 geocoded projects:
- **Image search**: ~5-10 seconds (batch API call)
- **Image downloads**: ~2-3 minutes (2048px images)
- **Total**: ~3-4 minutes

Compare to Google Street View: ~5 minutes (same)

---

## Troubleshooting

### "No Mapillary imagery found"
- Some areas may not have coverage
- Try increasing search radius:
  ```python
  # In mapillary_enricher.py, line 132
  radius: int = 200  # Increase from 100 to 200 meters
  ```

### "Invalid access token"
- Check token is correctly copied to `.env`
- No quotes needed in `.env` file
- Make sure you're using the **Client Token**, not Client ID

### "API rate limit"
- Mapillary is generous with rate limits
- Increase `rate_limit_delay` if needed:
  ```python
  MapillaryEnricher(rate_limit_delay=0.5)  # Slower, safer
  ```

### Images Look Different from Google
- Mapillary images are taken by regular people, not Google's professional cars
- Quality varies based on camera used
- Some images may be at different angles
- **This is normal** - crowdsourced data has natural variation

---

## Full Multimodal Dataset with Mapillary

After running with Mapillary:

```bash
python -m src.pipeline_enrich --skip-streetview --use-mapillary
```

**You'll have:**
- 38 total projects
- 18 with satellite imagery (OSM, 600x600)
- 12-18 with street-level imagery (Mapillary, 2048x2048)
- **~30-36 images total** for fully multimodal learning

**Dataset Features:**
- Text: Project descriptions
- Tabular: Amounts, contractors, dates
- Geospatial: Lat/lon coordinates
- Visual (Aerial): Satellite view
- Visual (Street): Mapillary street photos

---

## Combining Both Sources

Want to use BOTH Google and Mapillary?

```bash
# Run with both enabled (if Google API works)
python -m src.pipeline_enrich --use-mapillary
```

This will:
1. Get Google Street View where available
2. ALSO get Mapillary images (different columns)
3. You'll have TWO street-level views per project

**Use case:**
- Compare different angles/perspectives
- Fill gaps where one service lacks coverage
- Ensemble learning with multiple visual features
- More robust training data

---

## API Documentation

Full Mapillary API docs: https://www.mapillary.com/developer/api-documentation

**Our implementation uses:**
- **Images endpoint**: Search for images near location
- **Image details**: Get thumbnail URL for specific image
- **Bounding box search**: Find images within radius

---

## Next Steps

1. **Get your token** (2 minutes)
   - https://www.mapillary.com/developer

2. **Add to .env**
   ```bash
   MAPILLARY_ACCESS_TOKEN=MLY|xxx|xxx
   ```

3. **Run pipeline**
   ```bash
   python -m src.pipeline_enrich --skip-streetview --use-mapillary
   ```

4. **Check results**
   ```bash
   ls data/enriched/images/mapillary/
   # Should see BOS_PERMIT_1.jpg, BOS_PERMIT_2.jpg, etc.
   ```

5. **Load and visualize**
   ```python
   import pandas as pd
   from PIL import Image

   df = pd.read_parquet('data/enriched/project_features.parquet')

   # Get project with Mapillary image
   project = df[df['has_mapillary'] == True].iloc[0]
   img = Image.open(project['mapillary_image'])
   img.show()

   print(f"Captured: {project['mapillary_captured_at']}")
   print(f"Mapillary ID: {project['mapillary_image_id']}")
   ```

**You're ready to get street-level imagery for your multimodal dataset! 🎉**
