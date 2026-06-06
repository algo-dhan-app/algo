#!/usr/bin/env python3
"""
Test Dhan API Connection
Tests if the API credentials are working correctly
"""

import requests
import json
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

DHAN_API_KEY = os.getenv('DHAN_API_KEY')
DHAN_API_SECRET = os.getenv('DHAN_API_SECRET')
DHAN_BASE_URL = os.getenv('DHAN_BASE_URL')

print("=" * 60)
print("🔍 DHAN API CONNECTION TEST")
print("=" * 60)

# Test 1: Check credentials
print("\n✅ TEST 1: Checking Credentials")
print(f"API Key: {DHAN_API_KEY}")
print(f"API Secret: {DHAN_API_SECRET[:10]}***")
print(f"Base URL: {DHAN_BASE_URL}")

# Test 2: Basic API call
print("\n✅ TEST 2: Making API Request")

headers = {
    "Authorization": f"Bearer {DHAN_API_KEY}",
    "Content-Type": "application/json"
}

try:
    # Test endpoint - Get account info
    url = f"{DHAN_BASE_URL}/v1/account"
    response = requests.get(url, headers=headers, timeout=10)
    
    print(f"Request URL: {url}")
    print(f"Status Code: {response.status_code}")
    
    if response.status_code == 200:
        print("✅ API Connection SUCCESS!")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
    else:
        print(f"⚠️ API Response Status: {response.status_code}")
        print(f"Response: {response.text}")
        
except requests.exceptions.ConnectionError:
    print("❌ Connection Error - Check your internet")
except requests.exceptions.Timeout:
    print("❌ Request Timeout")
except Exception as e:
    print(f"❌ Error: {str(e)}")

# Test 3: Get Market Data
print("\n✅ TEST 3: Fetching Market Data")

try:
    url = f"{DHAN_BASE_URL}/v1/instruments"
    response = requests.get(url, headers=headers, timeout=10)
    
    if response.status_code == 200:
        print("✅ Market Data Fetched Successfully!")
        data = response.json()
        print(f"Total Instruments: {len(data)}")
        print(f"Sample: {json.dumps(data[:2], indent=2)}")
    else:
        print(f"⚠️ Status: {response.status_code}")
        print(f"Response: {response.text}")
        
except Exception as e:
    print(f"❌ Error: {str(e)}")

print("\n" + "=" * 60)
print("Test Complete!")
print("=" * 60)
