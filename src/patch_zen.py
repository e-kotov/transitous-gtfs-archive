import sys
from pathlib import Path
import os

def patch_zen():
    # Find the zen package in the current environment
    try:
        import zen
        zen_dir = Path(zen.__file__).parent
        metadata_py = zen_dir / "metadata.py"
    except ImportError:
        print("❌ Error: 'zen' package not found in current environment.")
        sys.exit(1)

    if not metadata_py.exists():
        print(f"❌ Error: {metadata_py} not found.")
        sys.exit(1)

    print(f"🔍 Found zen metadata at: {metadata_py}")

    content = metadata_py.read_text()
    
    # The target line to fix:
    target = "super().__init__(data, key, list())"
    replacement = "super().__init__(data, key)"

    if target in content:
        print("🩹 Applying patch to fix _MetaBaseListString.__init__ argument mismatch...")
        new_content = content.replace(target, replacement)
        metadata_py.write_text(new_content)
        print("✅ Patch applied successfully.")
    elif replacement in content:
        print("⚖️ zen is already patched or fixed upstream.")
    else:
        print("⚠ Could not find target line for patching. Version might have changed.")
        # We don't exit with error here to avoid breaking CI if it's already fixed
        # But we print a warning.

if __name__ == "__main__":
    patch_zen()
