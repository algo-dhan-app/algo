import os
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv()

DHAN_API_KEY = os.getenv('DHAN_API_KEY')
DHAN_API_SECRET = os.getenv('DHAN_API_SECRET')
DHAN_BASE_URL = os.getenv('DHAN_BASE_URL')

print(f"API Key: {DHAN_API_KEY[:10]}...")
print(f"API Secret: {DHAN_API_SECRET[:10]}...")
print(f"Base URL: {DHAN_BASE_URL}")

# Test different endpoints
endpoints = [
    f"{DHAN_BASE_URL}/charts/historical",
    f"{DHAN_BASE_URL}/v2/charts/historical",
    f"{DHAN_BASE_URL}/historical",
]

headers = {
    'Authorization': f'Bearer {DHAN_API_KEY}',
    'Content-Type': 'application/json'
}

params = {
    'symbol': 'NIFTY 50',
    'resolution': '5minute',
    'from': int((datetime.utcnow() - timedelta(days=15)).timestamp()),
    'to': int(datetime.utcnow().timestamp())
}

for endpoint in endpoints:
    print(f"\n\nTesting: {endpoint}")
    try:
        response = requests.get(endpoint, headers=headers, params=params, timeout=5)
        print(f"Status: {response.status_code}")
        print(f"Response: {response.text[:300]}")
    except Exception as e:
        print(f"Error: {e}")
