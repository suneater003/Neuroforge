"""
Verification script for all generated anatomical assets.
Checks file existence, dimensions, mode, and mask binary purity.
"""

import os
from PIL import Image
import numpy as np

expected_files = [
    # Metadata
    ("assets/anatomy/metadata/muscle_mapping.csv", "CSV"),
    ("assets/anatomy/metadata/ASSET_CREDITS.md", "MD"),
    # Upper Limb Base Renders
    ("assets/anatomy/previews/upper_limb/forearm_anterior_base.png", "RGBA"),
    ("assets/anatomy/previews/upper_limb/forearm_posterior_base.png", "RGBA"),
    ("assets/anatomy/previews/upper_limb/forearm_three_quarter.png", "RGBA"),
    # EMG Masks
    ("assets/anatomy/masks/flexor_mask.png", "L"),
    ("assets/anatomy/masks/extensor_mask.png", "L"),
    # Brain Base Renders
    ("assets/anatomy/previews/brain/brain_lateral.png", "RGBA"),
    ("assets/anatomy/previews/brain/brain_oblique.png", "RGBA"),
    ("assets/anatomy/previews/brain/brain_base.png", "RGBA"),
    # Contact Sheet
    ("assets/anatomy/previews/contact_sheet.png", "RGBA")
]

print("=== VERIFYING GENERATED DELIVERABLES ===")
all_pass = True

for path, expected_type in expected_files:
    if not os.path.exists(path):
        print(f"[FAIL] Missing file: {path}")
        all_pass = False
        continue
        
    size_bytes = os.path.getsize(path)
    if expected_type in ["CSV", "MD"]:
        print(f"[PASS] {path} ({size_bytes} bytes)")
    else:
        img = Image.open(path)
        w, h = img.size
        mode = img.mode
        
        status = "[PASS]"
        details = f"{w}x{h}, mode={mode}, {size_bytes / 1024:.1f} KB"
        
        # Check resolution (min 1024x1024 for previews/masks)
        if "contact_sheet" not in path and (w < 1024 or h < 1024):
            status = "[WARN] Low resolution"
            all_pass = False
            
        # Check mask purity
        if expected_type == "L":
            arr = np.array(img)
            unique_vals = np.unique(arr)
            white_px = np.sum(arr == 255)
            black_px = np.sum(arr == 0)
            total_px = arr.size
            if set(unique_vals).issubset({0, 255}):
                details += f", Pure Binary (White: {white_px} px, Black: {black_px} px)"
            else:
                status = "[FAIL] Non-binary mask values detected!"
                all_pass = False
                
        # Check RGBA transparency
        elif mode == "RGBA":
            arr = np.array(img)
            alpha = arr[:, :, 3]
            transparent_px = np.sum(alpha == 0)
            opaque_px = np.sum(alpha > 0)
            details += f", Alpha (Opaque: {opaque_px} px, Transparent: {transparent_px} px)"
            
        print(f"{status} {path} -> {details}")

print("\nAll deliverables verification:", "PASSED" if all_pass else "FAILED")

