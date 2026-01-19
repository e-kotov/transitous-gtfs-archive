#!/usr/bin/env python3
"""
Reproduction Script for zen Library Bug
========================================

This script demonstrates a bug in the `zen` library (Open-Earth-Monitor/zen)
where the `_MetaBaseListString` class incorrectly calls its parent constructor
with too many arguments, causing a TypeError.

Bug Location: zen/metadata.py, class _MetaBaseListString.__init__

The Problem:
------------
The child class `_MetaBaseListString` calls:
    super().__init__(data, key, list())  # 3 arguments

But the parent class `_MetaBaseList.__init__` only accepts:
    def __init__(self, data, key) -> None  # 2 arguments

This causes:
    TypeError: __init__() takes from 1 to 3 positional arguments but 4 were given

When Does This Error Occur?
---------------------------
This error is triggered whenever you try to access or set metadata fields that
use the `_MetaBaseListString` class internally, such as:
- dep.metadata.keywords
- dep.metadata.references
- Any other list-of-strings metadata field

How to Run:
-----------
    pip install -e 'git+https://github.com/Open-Earth-Monitor/zen#egg=zen'
    python repro_bug.py

Expected Result (if bug is fixed):
    ✅ Success: Metadata keywords accessed without error.

Actual Result (with bug present):
    ❌ TypeError: _MetaBaseList.__init__() takes from 1 to 3 positional arguments but 4 were given
"""

import sys
import os

def reproduce_bug_minimal():
    """
    Minimal reproduction: Access metadata.keywords which uses _MetaBaseListString.
    """
    print("=" * 70)
    print("ZEN LIBRARY BUG REPRODUCTION")
    print("=" * 70)
    print()
    print("Test 1: Minimal Reproduction (Direct Metadata Access)")
    print("-" * 70)
    
    try:
        from zen.metadata import Metadata
        
        # Create a Metadata object with an empty metadata dict
        # This is exactly how the library initializes metadata internally
        m = Metadata({"metadata": {}})
        
        # Accessing 'keywords' triggers _MetaBaseListString.__init__
        # which incorrectly passes 3 arguments to _MetaBaseList.__init__
        print("Attempting to access m.keywords...")
        keywords = m.keywords
        
        print(f"✅ Success: m.keywords = {keywords}")
        print("   Bug appears to be FIXED or PATCHED.")
        return True
        
    except TypeError as e:
        print(f"❌ FAILED with TypeError:")
        print(f"   {e}")
        print()
        print("Analysis:")
        print("   This error occurs because _MetaBaseListString.__init__ passes")
        print("   3 arguments (data, key, list()) to _MetaBaseList.__init__,")
        print("   which only accepts 2 arguments (data, key).")
        return False


def reproduce_bug_real_world():
    """
    Real-world reproduction: Create a Zenodo deposition and try to set metadata.
    This demonstrates the bug in an actual use case.
    
    Requires: ZENODO_TOKEN environment variable (sandbox token recommended)
    """
    print()
    print("Test 2: Real-World Reproduction (Zenodo Deposition)")
    print("-" * 70)
    
    token = os.environ.get("ZENODO_TOKEN")
    sandbox = os.environ.get("ZENODO_SANDBOX", "").lower() in ("true", "1", "yes")
    
    if not token:
        print("⏭️  Skipped: ZENODO_TOKEN not set.")
        print("   Set ZENODO_TOKEN and ZENODO_SANDBOX=true to test with real API.")
        return None
    
    try:
        from zen import Zenodo
        
        url = Zenodo.sandbox_url if sandbox else Zenodo.url
        print(f"Connecting to: {url}")
        
        zen = Zenodo(url=url, token=token)
        dep = zen.depositions.create()
        print(f"Created deposition: {dep.id}")
        
        # This is where the bug manifests in real usage
        print("Attempting to set metadata...")
        dep.metadata.title = "Test Deposition"
        dep.metadata.description = "Testing metadata access"
        dep.metadata.upload_type = "dataset"
        
        # This line triggers the bug
        print("Attempting to clear creators (uses _MetaBaseListString)...")
        dep.metadata.creators.clear()
        
        print("✅ Success: Metadata operations completed without error.")
        
        # Cleanup
        dep.delete()
        print(f"Cleaned up deposition {dep.id}")
        return True
        
    except TypeError as e:
        print(f"❌ FAILED with TypeError:")
        print(f"   {e}")
        return False
    except Exception as e:
        print(f"⚠️  Unexpected error: {type(e).__name__}: {e}")
        return None


def main():
    print(__doc__)
    
    result1 = reproduce_bug_minimal()
    result2 = reproduce_bug_real_world()
    
    print()
    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    if result1 is False or result2 is False:
        print("❌ Bug is PRESENT. The library needs to be patched.")
        print()
        print("Fix: In zen/metadata.py, class _MetaBaseListString:")
        print("  Change:  super().__init__(data, key, list())")
        print("  To:      super().__init__(data, key)")
        sys.exit(1)
    else:
        print("✅ All tests passed. Bug is fixed or library is patched.")
        sys.exit(0)


if __name__ == "__main__":
    main()
