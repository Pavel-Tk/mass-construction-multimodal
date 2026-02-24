# How to Enable Google Street View Static API

## Current Status
- ✅ Geocoding API: **ENABLED** (working)
- ❌ Street View Static API: **NOT ENABLED** (blocking image downloads)

## Steps to Enable Street View

### Option 1: Direct Link (Fastest)
Click this link and enable the API:
https://console.cloud.google.com/apis/library/street-view-image-backend.googleapis.com

### Option 2: Manual Steps
1. Go to Google Cloud Console: https://console.cloud.google.com/apis/library

2. Make sure you're in the correct project (where your API key is from)

3. Search for: **"Street View Static API"**

4. Click on "Street View Static API"

5. Click the **"ENABLE"** button

6. Wait 1-2 minutes for activation

## After Enabling

Run this test to verify:
```bash
cd /c/Software_projects/Multimodal/dataset_v2
python -c "
import requests
api_key = 'AIzaSyDpn20SkyVMzZnX-Oa8qFk9kAXy-zomiAg'
url = 'https://maps.googleapis.com/maps/api/streetview/metadata'
params = {'location': '42.3601,-71.0589', 'key': api_key}
response = requests.get(url, params=params)
data = response.json()
print(f'Status: {data.get(\"status\")}')
if data.get('status') == 'OK':
    print('✓ Street View API is now ENABLED!')
else:
    print(f'✗ Still not working: {data.get(\"error_message\")}')"
```

## Then Re-run Pipeline

Once enabled, run:
```bash
python -m src.pipeline_enrich
```

This will:
- Geocode all Boston permit addresses
- Download street view images for each location
- Save images to `data/enriched/images/street_view/`

## Cost Estimate
- Geocoding: Already done (free for our 38 projects)
- Street View: ~18 images @ $2.83/1000 = $0.05 total
- Well within $200/month free credit
