import os
import requests
import json

# Minimal test for Zenodo file limit
TOKEN = os.environ.get("ZENODO_TOKEN")
SANDBOX = os.environ.get("ZENODO_SANDBOX", "true") == "true"
BASE_URL = "https://sandbox.zenodo.org/api" if SANDBOX else "https://zenodo.org/api"

def test_limit():
    if not TOKEN:
        print("Set ZENODO_TOKEN")
        return

    # 1. Create deposition
    r = requests.post(f"{BASE_URL}/deposit/depositions", params={"access_token": TOKEN}, json={}, headers={"Content-Type": "application/json"})
    r.raise_for_status()
    dep = r.json()
    dep_id = dep['id']
    bucket_url = dep['links']['bucket']
    print(f"Created deposition {dep_id}")

    try:
        # 2. Upload 105 small files
        for i in range(1, 106):
            filename = f"test_file_{i:03}.txt"
            content = f"Content for file {i}"
            res = requests.put(f"{bucket_url}/{filename}", data=content, params={"access_token": TOKEN})
            if res.status_code != 201:
                print(f"FAILED at file {i}: {res.status_code} - {res.text}")
                return
            if i % 10 == 0:
                print(f"Uploaded {i} files...")
        
        print("SUCCESS! Uploaded 105 files. The 100-file limit might not be strictly enforced via the bucket API.")
    finally:
        # Cleanup
        # requests.delete(f"{BASE_URL}/deposit/depositions/{dep_id}", params={"access_token": TOKEN})
        print(f"Test deposition {dep_id} left for manual inspection.")

if __name__ == "__main__":
    test_limit()
