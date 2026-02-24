# Street View Alternatives - Complete Comparison

## Overview

Your current issue: Google Street View API is blocked due to project mismatch. Here are **all viable alternatives** for getting street-level imagery.

---

## Quick Recommendation

**For your use case (Boston construction projects):**

**🏆 Best Choice: Mapillary**
- ✅ Free (no billing)
- ✅ Simple setup (2 minutes)
- ✅ Good Boston coverage
- ✅ Already implemented for you
- ✅ 2048px high resolution

**See:** `MAPILLARY_SETUP.md` for setup instructions

---

## Full Comparison Table

| Service | Cost | Coverage | API Complexity | Implementation | Resolution | Best For |
|---------|------|----------|----------------|----------------|------------|----------|
| **Mapillary** | FREE | Good (urban) | Simple | ✅ Ready | 2048px | **Your project** |
| **KartaView** | FREE | Moderate | Simple | Easy | 1920px | Rural areas |
| **Bing Streetside** | ~$1.25/1K | Excellent (US) | Moderate | Easy | 1024px | High quality needs |
| **Google Street View** | $0.05/image | Excellent | Complex | ✅ Ready | 640px | If API fixed |
| **Cyclomedia** | $$$ Paid | Excellent (gov) | Complex | Hard | Very high | Government only |
| **Nearmap** | $$$ Paid | Limited US | Complex | Hard | Very high | Aerial not street |

---

## 1. Mapillary (RECOMMENDED) ⭐

### Overview
- **Cost:** 100% FREE
- **Coverage:** 2+ billion images worldwide
- **API:** Simple REST API with token
- **Boston Coverage:** Very good (urban areas)
- **Resolution:** Up to 2048x2048px

### Pros
- ✅ No billing account needed
- ✅ Simple API (just token, no project setup)
- ✅ Crowdsourced = often newer than Google in cities
- ✅ High resolution available
- ✅ Good metadata (capture date, compass angle)
- ✅ Active community (regularly updated)

### Cons
- ❌ Coverage gaps in rural/new areas
- ❌ Quality varies (consumer cameras)
- ❌ Inconsistent angles
- ❌ Some images may be older

### Setup Time: 2 minutes
1. Sign up at https://www.mapillary.com/developer
2. Get access token
3. Add to `.env`
4. Run pipeline

### Implementation Status
✅ **DONE** - `src/enrichers/mapillary_enricher.py`

### How to Use
```bash
python -m src.pipeline_enrich --skip-streetview --use-mapillary
```

### Expected Results for Your Dataset
- **Best case:** 16-18/18 images (89-100%)
- **Likely:** 12-16/18 images (67-89%)
- **Worst case:** 10-12/18 images (56-67%)

Boston is well-covered, so expect good results.

---

## 2. KartaView (OpenStreetCam)

### Overview
- **Cost:** 100% FREE
- **Coverage:** 190+ million images
- **API:** Simple REST API
- **Boston Coverage:** Moderate
- **Resolution:** Up to 1920x1440px

### Pros
- ✅ Free and open source
- ✅ No billing needed
- ✅ Decent API documentation
- ✅ Part of OpenStreetMap ecosystem
- ✅ High resolution

### Cons
- ❌ Less coverage than Mapillary (especially urban)
- ❌ Boston coverage spotty
- ❌ Smaller contributor base
- ❌ Some areas very outdated

### Setup Time: 5 minutes
1. No signup needed (fully open API)
2. Just use API endpoints directly

### Implementation Needed
- Similar to Mapillary (1-2 hours to build enricher)

### API Example
```python
# Search for images near location
url = "https://api.openstreetcam.org/2.0/photo/"
params = {
    "bbox": f"{min_lon},{min_lat},{max_lon},{max_lat}",
    "zoom": 18
}
```

### Expected Results for Your Dataset
- **Best case:** 8-12/18 images (44-67%)
- **Likely:** 5-8/18 images (28-44%)
- **Worst case:** 3-5/18 images (17-28%)

**Verdict:** Use Mapillary instead (better coverage)

---

## 3. Microsoft Bing Streetside API

### Overview
- **Cost:** ~$1.25 per 1,000 transactions
- **Coverage:** Major US cities (excellent)
- **API:** Azure Maps Static API
- **Boston Coverage:** Excellent
- **Resolution:** 1024x768px

### Pros
- ✅ Professional quality (Microsoft mapping vehicles)
- ✅ Excellent urban coverage
- ✅ Good API documentation
- ✅ Reliable and consistent
- ✅ Better than Google in some areas

### Cons
- ❌ Requires Azure account and billing
- ❌ More complex setup (similar to Google)
- ❌ Limited to major cities
- ❌ Not as fresh as crowdsourced options
- ❌ Transaction fees (though cheap)

### Setup Time: 10-15 minutes
1. Create Azure account
2. Enable Azure Maps
3. Get subscription key
4. Create API calls

### Implementation Needed
- Medium complexity (3-4 hours)
- Similar structure to StreetViewEnricher

### API Example
```python
url = "https://atlas.microsoft.com/map/static/png"
params = {
    "subscription-key": key,
    "api-version": "1.0",
    "layer": "basic",
    "style": "main",
    "zoom": 16,
    "center": f"{lon},{lat}",
    "width": 1024,
    "height": 768
}
```

### Expected Results for Your Dataset
- **Best case:** 18/18 images (100%)
- **Likely:** 16-18/18 images (89-100%)
- **Worst case:** 14-16/18 images (78-89%)

**Verdict:** Good option IF you need commercial-grade imagery and don't mind paying. But Mapillary is free and likely sufficient.

---

## 4. Google Street View (Current Blocked)

### Overview
- **Cost:** $0.05 per image (within $200/month free credit)
- **Coverage:** Best worldwide
- **API:** Street View Static API
- **Boston Coverage:** Near 100%
- **Resolution:** 640x640px

### Pros
- ✅ Best coverage globally
- ✅ Professional quality
- ✅ Consistent imagery
- ✅ Well-documented API
- ✅ Within free tier for your dataset

### Cons
- ❌ **BLOCKED** - Project mismatch issue
- ❌ Requires billing account
- ❌ Complex project/API setup
- ❌ Multiple Google Cloud projects = confusion

### Current Status
**Not working** due to:
- API enabled in one project
- API key from different project
- Billing setup unclear

### To Fix (If You Want to Pursue)
See `FIX_STREETVIEW_API.md`

**Time to fix:** 5-30 minutes (depending on Google Cloud setup)

### Expected Results (If Fixed)
- **Best case:** 18/18 images (100%)
- **Likely:** 17-18/18 images (94-100%)
- **Worst case:** 16-17/18 images (89-94%)

**Verdict:** Great IF you can fix the API issue. But Mapillary is easier and free.

---

## 5. Cyclomedia

### Overview
- **Cost:** Enterprise pricing (thousands of dollars)
- **Coverage:** Government contracts (US/EU)
- **API:** Complex, requires contract
- **Boston Coverage:** Excellent (likely has contract)
- **Resolution:** Very high (professional grade)

### Pros
- ✅ Extremely high quality
- ✅ Professional oblique and panoramic imagery
- ✅ Regular updates (annual)
- ✅ Government-grade accuracy
- ✅ Includes 3D data and AI analysis

### Cons
- ❌ **Very expensive** (not for small projects)
- ❌ Requires enterprise contract
- ❌ Complex procurement process
- ❌ Overkill for your use case

### Setup Time: Weeks to months
1. Contact sales
2. Negotiate contract
3. Setup enterprise account
4. Integration work

**Verdict:** Not realistic for academic/personal projects

---

## 6. Nearmap

### Overview
- **Cost:** Subscription-based ($$$/year)
- **Coverage:** US, AU, NZ (limited)
- **API:** Nearmap API
- **Boston Coverage:** YES (major metros)
- **Resolution:** Very high (aerial, not street-level)

### Pros
- ✅ Ultra-high resolution
- ✅ Frequent updates (2-3x/year)
- ✅ Excellent for aerial imagery
- ✅ 3D models available

### Cons
- ❌ **Not street-level** (aerial only)
- ❌ Expensive subscription required
- ❌ Limited to metro areas
- ❌ Mostly for commercial use

### Setup Time: Days
1. Contact sales
2. Get trial or subscription
3. API integration

**Verdict:** Not street-level imagery; use for aerial instead of OSM if needed

---

## 7. Custom Dash Cam / Scraping (DON'T DO THIS)

### Overview
Drive around yourself with dashcam, or scrape existing services

### Pros
- ✅ Full control
- ✅ Custom angles
- ✅ Latest imagery

### Cons
- ❌ **Time-consuming** (hours of driving)
- ❌ **Illegal** (scraping Google/Bing)
- ❌ **Copyright issues**
- ❌ Not scalable
- ❌ Safety concerns

**Verdict:** Not practical or legal

---

## Recommended Approach for Your Project

### Option A: Mapillary Only (EASIEST) ⭐
```bash
# 1. Get Mapillary token (2 min)
# 2. Add to .env
# 3. Run pipeline
python -m src.pipeline_enrich --skip-streetview --use-mapillary
```

**Pros:**
- ✅ Free
- ✅ Fast setup (2 minutes)
- ✅ Already implemented
- ✅ Good Boston coverage

**Expected:** 12-18 street-level images

---

### Option B: Fix Google + Use Mapillary as Backup

```bash
# 1. Fix Google API (see FIX_STREETVIEW_API.md)
# 2. Get Mapillary token
# 3. Run with both
python -m src.pipeline_enrich --use-mapillary
```

**Pros:**
- ✅ Best coverage (18/18 likely)
- ✅ Two different perspectives
- ✅ More training data

**Cons:**
- ❌ More setup time (15-20 min)
- ❌ Google billing required

**Expected:** 18 Google + 12-16 Mapillary = 30-34 images total

---

### Option C: Bing Streetside (If You Need Commercial Quality)

```bash
# 1. Setup Azure account + billing
# 2. Implement Bing enricher (3-4 hours)
# 3. Run pipeline
```

**Only if:**
- Need commercial-grade consistency
- Willing to pay ~$1.25/1000 images
- Have time to implement

**Expected:** 16-18 street-level images

---

## Decision Matrix

| Requirement | Recommended Service |
|-------------|-------------------|
| **Free** | Mapillary or KartaView |
| **Best coverage** | Google (if fixed) or Bing |
| **Easiest setup** | Mapillary ⭐ |
| **Highest quality** | Cyclomedia or Bing |
| **Best for Boston** | Mapillary or Google |
| **Best for research** | Mapillary (free + good enough) |
| **Commercial project** | Bing or Google |

---

## Implementation Status

| Service | Code Ready | Setup Time | Cost |
|---------|-----------|------------|------|
| Mapillary | ✅ YES | 2 min | FREE |
| Google Street View | ✅ YES (blocked) | 5-30 min | $0.05/img |
| KartaView | ❌ No | 2-3 hours | FREE |
| Bing Streetside | ❌ No | 3-4 hours | ~$1/1K |
| Cyclomedia | ❌ No | Weeks | $$$$ |
| Nearmap | ❌ No | Days | $$$ |

---

## Bottom Line

**For your project (Boston construction, research/academic):**

**USE MAPILLARY** ⭐
- Free
- Simple
- Already implemented
- Good coverage
- High resolution

**Steps:**
1. Read `MAPILLARY_SETUP.md`
2. Get token (2 minutes)
3. Run pipeline
4. Get 12-18 street-level images
5. Build your multimodal model

**Total time to working dataset:** 5 minutes

**Don't overthink it** - Mapillary is perfect for your needs. Save Google/Bing for production commercial applications.
