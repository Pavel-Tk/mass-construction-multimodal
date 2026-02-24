# Fix Street View API - Project Mismatch Issue

## Problem Identified

Your Street View API is enabled ✅, but your API key is from a **different Google Cloud project**.

**Symptom**: API returns "This API is not activated" even though console shows "API Enabled"

**Root Cause**: API key and API enablement are in different projects.

---

## Solution (Choose One)

### Option A: Find the Correct API Key (Recommended - 2 minutes)

1. **Go to the project where you enabled Street View**:
   - Look at your screenshot - note which project name is shown
   - Go to: https://console.cloud.google.com/apis/credentials

2. **Check if this is the right project**:
   - Look for your API key: `AIzaSyDpn20SkyVMzZnX-Oa8qFk9kAXy-zomiAg`
   - If you DON'T see it → You're in the wrong project!

3. **Switch to the correct project**:
   - Click the project dropdown (top left)
   - Find the project that has your API key
   - OR create a new API key in the project where Street View is enabled

4. **Update your .env file**:
   ```bash
   # Edit this file:
   C:\Software_projects\Multimodal\dataset_v2\.env

   # Update the line:
   GOOGLE_API_KEY=<your_new_api_key_here>
   ```

---

### Option B: Enable API in the Correct Project (3 minutes)

1. **Find which project has your API key**:
   - Go to: https://console.cloud.google.com/apis/credentials
   - Click through projects until you find: `AIzaSyDpn20SkyVMzZnX-Oa8qFk9kAXy-zomiAg`

2. **In THAT project, enable Street View**:
   - https://console.cloud.google.com/apis/library/street-view-image-backend.googleapis.com
   - Click **ENABLE**

3. **Also enable Maps Static API** (for better satellite images):
   - https://console.cloud.google.com/apis/library/static-maps-backend.googleapis.com
   - Click **ENABLE**

4. **Verify billing is enabled** in that project:
   - https://console.cloud.google.com/billing

---

## How to Verify It's Fixed

Run this test:

```bash
cd /c/Software_projects/Multimodal/dataset_v2

# Make sure .env is loaded
export GOOGLE_API_KEY=$(grep GOOGLE_API_KEY .env | cut -d '=' -f2)

python -c "
import requests
import os

api_key = os.getenv('GOOGLE_API_KEY')
print(f'Testing API key: {api_key[:20]}...')

# Test geocoding (we know this works)
geocode_url = 'https://maps.googleapis.com/maps/api/geocode/json'
geocode_response = requests.get(geocode_url, params={'address': 'Boston', 'key': api_key})
geocode_status = geocode_response.json().get('status')
print(f'Geocoding API: {geocode_status}')

# Test street view
sv_url = 'https://maps.googleapis.com/maps/api/streetview/metadata'
sv_response = requests.get(sv_url, params={'location': '42.3601,-71.0589', 'key': api_key})
sv_status = sv_response.json().get('status')
print(f'Street View API: {sv_status}')

if geocode_status == 'OK' and sv_status == 'OK':
    print('\n✓ BOTH APIs WORKING - Ready to download images!')
elif geocode_status == 'OK':
    print('\n✗ Geocoding works but Street View does not')
    print('  Action: Enable Street View in the project with this API key')
else:
    print('\n✗ Neither API working - check API key')
"
```

Expected output:
```
Testing API key: AIzaSyDpn20SkyVMzZ...
Geocoding API: OK
Street View API: OK

✓ BOTH APIs WORKING - Ready to download images!
```

---

## Then Re-run Pipeline

Once the test passes:

```bash
python -m src.pipeline_enrich
```

This will download:
- ✅ 18 street view images (600x400)
- ✅ 18 satellite images (600x600, upgraded to Google if Maps Static API enabled)

**Total**: 36 images for fully multimodal dataset!

---

## Common Issues

### "Can't find my API key"
- Try searching in all projects
- Or create a NEW API key in the project where APIs are enabled:
  1. Go to: https://console.cloud.google.com/apis/credentials
  2. Click "CREATE CREDENTIALS" → "API key"
  3. Copy the new key
  4. Update `.env` file

### "API still says not activated"
- Wait 1-2 minutes after enabling
- Clear browser cache
- Try in incognito window

### "Billing not enabled"
- Even for free tier, must add payment method
- Go to: https://console.cloud.google.com/billing
- Add billing account to the project

---

## Quick Checklist

- [ ] Find which project has the API key
- [ ] Verify Street View API is enabled in THAT project
- [ ] Verify billing is enabled in THAT project
- [ ] Run the test script above
- [ ] See "BOTH APIs WORKING"
- [ ] Run `python -m src.pipeline_enrich`
- [ ] Check `data/enriched/images/street_view/` for images

**Once fixed, you'll have a complete multimodal dataset with street view + satellite images!**
