# Enable Google Maps APIs for Multimodal Dataset

## Current Status

| API | Status | Impact |
|-----|--------|--------|
| **Geocoding API** | ✅ ENABLED | Addresses → Coordinates |
| **Street View Static API** | ❌ NOT ENABLED | Missing street-level photos |
| **Maps Static API** | ❌ NOT ENABLED | Falling back to OSM (lower quality) |

## What You're Missing Without These APIs

### Street View Static API
- **Street-level photographs** of each construction site
- **Building facades** and surrounding context
- **Best for**: Urban projects with street addresses (18 Boston permits)
- **Quality**: High-resolution, professionally captured
- **Cost**: $2.83 per 1,000 images (~$0.05 for your 18 images)

### Maps Static API
- **High-quality satellite imagery** from Google
- **Better than OpenStreetMap**: Higher resolution, more recent
- **Best for**: Aerial views of project sites
- **Quality**: Up to 640x640 pixels, recent imagery
- **Cost**: $2.00 per 1,000 images (~$0.08 for your 38 images)

**Total Cost**: ~$0.13 (well within $200/month free credit)

---

## Step-by-Step: Enable All APIs (5 minutes)

### 1. Go to Google Cloud Console
https://console.cloud.google.com/apis/library

### 2. Enable Street View Static API
**Direct link**: https://console.cloud.google.com/apis/library/street-view-image-backend.googleapis.com

- Click **"ENABLE"** button
- Wait 30 seconds for activation

### 3. Enable Maps Static API
**Direct link**: https://console.cloud.google.com/apis/library/static-maps-backend.googleapis.com

- Click **"ENABLE"** button
- Wait 30 seconds for activation

### 4. Verify Billing is Enabled
https://console.cloud.google.com/billing

- Make sure a billing account is linked
- Required even for free tier ($200/month credit)

---

## Test That APIs Are Working

Run this test after enabling:

```bash
cd /c/Software_projects/Multimodal/dataset_v2
python -c "
import requests
import os

api_key = os.getenv('GOOGLE_API_KEY')

# Test 1: Street View
sv_url = 'https://maps.googleapis.com/maps/api/streetview/metadata'
sv_response = requests.get(sv_url, params={'location': '42.3601,-71.0589', 'key': api_key})
sv_status = sv_response.json().get('status')

# Test 2: Maps Static
ms_url = 'https://maps.googleapis.com/maps/api/staticmap'
ms_response = requests.get(ms_url, params={'center': '42.3601,-71.0589', 'zoom': 18, 'size': '400x400', 'maptype': 'satellite', 'key': api_key})
ms_status = ms_response.status_code

print('API Status Check:')
print(f'  Street View: {\"ENABLED\" if sv_status == \"OK\" else \"NOT ENABLED\"}')
print(f'  Maps Static: {\"ENABLED\" if ms_status == 200 and \"image\" in ms_response.headers.get(\"Content-Type\", \"\") else \"NOT ENABLED\"}')

if sv_status == 'OK' and ms_status == 200:
    print('\n✓ All APIs are ENABLED! Ready to download images.')
else:
    print('\n✗ APIs still not enabled. Wait 1-2 minutes and try again.')
"
```

---

## Run Full Multimodal Enrichment

Once APIs are enabled:

```bash
python -m src.pipeline_enrich
```

This will download:
- ✅ **18 street view images** (Boston permits with addresses)
- ✅ **38 satellite images** (Google for all geocoded, OSM for rest)
- ✅ **Geocoded coordinates** (already done)
- ✅ **Flood zones** (already done)

Expected runtime: **10-15 minutes**

---

## Current Fallback (Working Now)

Even without Google APIs, you can get satellite images using OpenStreetMap:

```bash
python -m src.pipeline_enrich --skip-streetview
```

This downloads:
- ⚠️ **38 satellite images from OSM** (lower quality but free)
- ✅ Geocoded coordinates
- ✅ Flood zones

---

## Image Quality Comparison

| Source | Resolution | Freshness | Coverage | Cost |
|--------|-----------|-----------|----------|------|
| **Google Street View** | 600x400 | 2023-2024 | Urban areas | $2.83/1000 |
| **Google Satellite** | 600x600 | 2023-2024 | Everywhere | $2.00/1000 |
| **OpenStreetMap** | 600x600 (stitched) | 2020-2023 | Everywhere | Free |

**Recommendation**: Enable Google APIs for best quality, use OSM as fallback.

---

## After Enabling APIs

Your multimodal dataset will have:

### Text Features
- Project descriptions (100%)
- Project names (100%)

### Tabular Features
- Target amounts (100%)
- Locations (47%)
- Contractors (100%)
- Flood zones (100%)

### Visual Features - Street Level
- **18 street view images** (Boston permits)
- Building facades, street context
- 600x400 resolution

### Visual Features - Aerial
- **38 satellite images** (all projects)
- Bird's eye view of sites
- 600x600 resolution

**→ True multimodal dataset ready for computer vision + NLP!**

---

## Troubleshooting

### "API still not enabled after 2 minutes"
- Check you're in the correct Google Cloud project
- Verify billing is enabled
- Try logging out and back into Google Cloud Console

### "Billing required"
- Even for free tier, you must add a payment method
- You won't be charged for usage under $200/month
- Your project costs ~$0.13 total

### "Quota exceeded"
- Default quota: 25,000 requests/day
- Your project needs ~38 requests
- If exceeded, wait 24 hours or request quota increase

---

## Cost Breakdown (Your 38 Projects)

| Item | Quantity | Unit Cost | Total |
|------|----------|-----------|-------|
| Geocoding | 18 requests | $5.00/1000 | $0.09 |
| Street View | 18 images | $2.83/1000 | $0.05 |
| Satellite | 38 images | $2.00/1000 | $0.08 |
| **TOTAL** | | | **$0.22** |

**Free credit**: $200/month → You can enrich ~34,000 projects/month for free!
