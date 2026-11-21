"""
Full pipeline script to generate all anatomical preview renders,
activation masks, and contact sheet.
"""

import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from glb_loader import GLTFModel
from render_engine import StudioRenderer

def main():
    print("=== STARTING ANATOMICAL ASSET GENERATION PIPELINE ===")
    
    # 1. Ensure output directories
    os.makedirs(r"assets\anatomy\previews\upper_limb", exist_ok=True)
    os.makedirs(r"assets\anatomy\previews\brain", exist_ok=True)
    os.makedirs(r"assets\anatomy\masks", exist_ok=True)
    
    # 2. Initialize renderer (1024x1024)
    renderer = StudioRenderer(width=1024, height=1024)
    renderer.setup_lighting(
        key_dir=(1.2, 1.5, 1.4),
        fill_dir=(-1.3, 0.6, 0.8),
        rim_dir=(0.0, -1.0, -1.5)
    )
    
    # =========================================================================
    # PART A: UPPER LIMB & FOREARM RENDERS + MASKS
    # =========================================================================
    print("\n--- Loading Upper Limb Musculoskeletal Model ---")
    gltf_limb_path = r"assets\anatomy\source\upper_limb\zip_extracted\gltf\upper-limb-human-anatomy-3d-model.gltf"
    limb = GLTFModel(gltf_limb_path)
    
    # Filter keywords
    exclude_always = [
        'clavicle', 'scapula', 'rib', 'vertebra', 'sternum', 'pectoralis', 'trapezius', 
        'deltoid', 'latissimus', 'subscapularis', 'supraspinatus', 'infraspinatus', 'teres major', 
        'teres minor', 'rhomboid', 'levator', 'serratus', 'costal', 'acromi', 'scapular', 
        'thoracodorsal', 'axillary', 'thoracic', 'cervical', 'pectoral'
    ]
    
    flexor_kw = [
        'flexor carpi radialis', 'flexor carpi ulnaris', 'palmaris longus', 
        'flexor digitorum superficialis', 'flexor digitorum profundus', 'flexor pollicis longus'
    ]
    
    extensor_kw = [
        'extensor carpi radialis longus', 'extensor carpi radialis brevis', 'extensor digitorum', 
        'extensor digiti minimi', 'extensor carpi ulnaris', 'extensor pollicis longus', 
        'extensor pollicis brevis', 'extensor indicis'
    ]
    
    other_forearm_muscles = [
        'pronator teres', 'pronator quadratus', 'supinator', 'brachioradialis', 'anconeus'
    ]
    
    hand_muscles_bones = [
        'radius', 'ulna', 'carpal', 'hand', 'wrist', 'interosseous', 'metacarpal',
        'phalanx', 'phalanges', 'palmar', 'abductor pollicis', 'adductor pollicis',
        'opponens', 'lumbrical', 'interossei', 'hypothenar', 'thenar', 'synovial',
        'retinaculum', 'sheath', 'pisiform', 'triquetrum', 'lunate', 'scaphoid',
        'trapezium', 'trapezoid', 'capitate', 'hamate', 'articular capsule of elbow',
        'radial collateral ligament of elbow', 'ulnar collateral ligament of elbow',
        'olecranon bursa', 'annular ligament'
    ]
    
    # Material color palettes (Realistic anatomical aesthetic)
    COLOR_MUSCLE_FLEXOR = (0.76, 0.26, 0.24, 1.0)      # Rich deep anatomical red
    COLOR_MUSCLE_EXTENSOR = (0.72, 0.28, 0.28, 1.0)    # Anatomical striated red
    COLOR_MUSCLE_OTHER = (0.70, 0.30, 0.28, 1.0)       # Supporting muscle red
    COLOR_BONE = (0.88, 0.83, 0.74, 1.0)               # Warm ivory cortical bone
    COLOR_TENDON = (0.92, 0.90, 0.86, 0.95)            # Pearlescent fibrous ivory
    
    scene_items = []
    ch1_prims = []
    ch2_prims = []
    non_target_prims = []
    
    for idx, node in enumerate(limb.nodes):
        name = node.get('name', '').lower()
        mesh_idx = node.get('mesh')
        if mesh_idx is None:
            continue
        if any(k in name for k in exclude_always):
            continue
            
        is_ch1 = any(k in name for k in flexor_kw)
        is_ch2 = any(k in name for k in extensor_kw)
        is_supp = any(k in name for k in other_forearm_muscles)
        is_hand_bone = any(k in name for k in hand_muscles_bones)
        is_humerus = 'humerus' in name
        
        if is_ch1 or is_ch2 or is_supp or is_hand_bone or is_humerus:
            world_mat = limb.node_world_transforms[idx]
            prims = limb.get_mesh_primitives(mesh_idx, world_mat)
            
            for p in prims:
                if is_ch1:
                    scene_items.append({'prim': p, 'color': COLOR_MUSCLE_FLEXOR, 'shininess': 20.0})
                    ch1_prims.append(p)
                elif is_ch2:
                    scene_items.append({'prim': p, 'color': COLOR_MUSCLE_EXTENSOR, 'shininess': 20.0})
                    ch2_prims.append(p)
                elif is_supp:
                    scene_items.append({'prim': p, 'color': COLOR_MUSCLE_OTHER, 'shininess': 20.0})
                    non_target_prims.append(p)
                elif any(b in name for b in ['radius', 'ulna', 'carpal', 'metacarpal', 'phalanx', 'phalanges', 'humerus', 'bone']):
                    scene_items.append({'prim': p, 'color': COLOR_BONE, 'shininess': 15.0})
                    non_target_prims.append(p)
                else:
                    scene_items.append({'prim': p, 'color': COLOR_TENDON, 'shininess': 35.0})
                    non_target_prims.append(p)
                    
    print(f"Loaded {len(scene_items)} forearm scene items ({len(ch1_prims)} CH1 flexor prims, {len(ch2_prims)} CH2 extensor prims).")
    
    # Camera setup for Forearm
    target_limb = [-0.224, 0.985, 0.010]
    fov_limb = 35.0
    dist_limb = 0.88
    
    # 1. Anterior Base Render
    print("Rendering forearm_anterior_base.png...")
    eye_ant = [target_limb[0], target_limb[1], target_limb[2] + dist_limb]
    renderer.clear()
    renderer.set_camera(eye_ant, target_limb, up=(0, 1, 0), fov=fov_limb)
    renderer.render_scene(scene_items)
    img_ant = renderer.capture_image()
    ant_path = r"assets\anatomy\previews\upper_limb\forearm_anterior_base.png"
    img_ant.save(ant_path)
    print(f"  Saved -> {ant_path}")
    
    # Also render anterior flexor mask
    renderer.render_mask_primitives(ch1_prims, non_target_prims + ch2_prims)
    mask_ant = renderer.capture_image(is_mask=True)
    mask_ant.save(r"assets\anatomy\masks\flexor_mask_anterior.png")
    
    # 2. Posterior Base Render
    print("Rendering forearm_posterior_base.png...")
    eye_post = [target_limb[0], target_limb[1], target_limb[2] - dist_limb]
    renderer.clear()
    renderer.set_camera(eye_post, target_limb, up=(0, 1, 0), fov=fov_limb)
    renderer.render_scene(scene_items)
    img_post = renderer.capture_image()
    post_path = r"assets\anatomy\previews\upper_limb\forearm_posterior_base.png"
    img_post.save(post_path)
    print(f"  Saved -> {post_path}")
    
    # Also render posterior extensor mask
    renderer.render_mask_primitives(ch2_prims, non_target_prims + ch1_prims)
    mask_post = renderer.capture_image(is_mask=True)
    mask_post.save(r"assets\anatomy\masks\extensor_mask_posterior.png")
    
    # 3. Three-Quarter View Render
    print("Rendering forearm_three_quarter.png...")
    azimuth = np.radians(38.0)
    elevation = np.radians(12.0)
    dx = -dist_limb * np.sin(azimuth) * np.cos(elevation)
    dy = dist_limb * np.sin(elevation)
    dz = dist_limb * np.cos(azimuth) * np.cos(elevation)
    eye_tq = [target_limb[0] + dx, target_limb[1] + dy, target_limb[2] + dz]
    
    renderer.clear()
    renderer.set_camera(eye_tq, target_limb, up=(0, 1, 0), fov=fov_limb)
    renderer.render_scene(scene_items)
    img_tq = renderer.capture_image()
    tq_path = r"assets\anatomy\previews\upper_limb\forearm_three_quarter.png"
    img_tq.save(tq_path)
    print(f"  Saved -> {tq_path}")
    
    # 4. Pure Grayscale Pixel-Aligned Masks (Three-Quarter aligned for Contact Sheet & Dashboard)
    print("Rendering pixel-aligned flexor_mask.png (Three-Quarter)...")
    # Identical camera!
    renderer.set_camera(eye_tq, target_limb, up=(0, 1, 0), fov=fov_limb)
    renderer.render_mask_primitives(ch1_prims, non_target_prims + ch2_prims)
    flexor_mask = renderer.capture_image(is_mask=True)
    flexor_mask_path = r"assets\anatomy\masks\flexor_mask.png"
    flexor_mask.save(flexor_mask_path)
    print(f"  Saved -> {flexor_mask_path}")
    
    print("Rendering pixel-aligned extensor_mask.png (Three-Quarter)...")
    renderer.set_camera(eye_tq, target_limb, up=(0, 1, 0), fov=fov_limb)
    renderer.render_mask_primitives(ch2_prims, non_target_prims + ch1_prims)
    extensor_mask = renderer.capture_image(is_mask=True)
    extensor_mask_path = r"assets\anatomy\masks\extensor_mask.png"
    extensor_mask.save(extensor_mask_path)
    print(f"  Saved -> {extensor_mask_path}")
    
    # =========================================================================
    # PART B: BRAIN RENDERS
    # =========================================================================
    print("\n--- Loading Allen Brain Anatomical Model ---")
    brain_path = r"assets\anatomy\source\brain\3d-vh-m-allen-brain.glb"
    brain = GLTFModel(brain_path)
    
    brain_prims = []
    for idx, node in enumerate(brain.nodes):
        mesh_idx = node.get('mesh')
        if mesh_idx is not None:
            world_mat = brain.node_world_transforms[idx]
            prims = brain.get_mesh_primitives(mesh_idx, world_mat)
            brain_prims.extend(prims)
            
    print(f"Loaded {len(brain_prims)} brain primitives across {len(brain.meshes)} anatomical structures.")
    
    target_brain = [0.0, 0.830, 0.0]
    fov_brain = 32.0
    dist_brain = 0.35
    COLOR_BRAIN = (0.87, 0.80, 0.74, 1.0) # Cerebral cortex warm tan/pinkish ivory
    
    # 5. Brain Lateral View
    print("Rendering brain_lateral.png...")
    eye_b_lat = [target_brain[0] + dist_brain, target_brain[1], target_brain[2]]
    renderer.clear()
    renderer.set_camera(eye_b_lat, target_brain, up=(0, 1, 0), fov=fov_brain)
    renderer.render_primitives(brain_prims, color=COLOR_BRAIN, shininess=18.0)
    img_b_lat = renderer.capture_image()
    b_lat_path = r"assets\anatomy\previews\brain\brain_lateral.png"
    img_b_lat.save(b_lat_path)
    print(f"  Saved -> {b_lat_path}")
    
    # 6. Brain Oblique View
    print("Rendering brain_oblique.png...")
    b_az = np.radians(45.0)
    b_el = np.radians(24.0)
    b_dx = dist_brain * np.cos(b_el) * np.sin(b_az)
    b_dy = dist_brain * np.sin(b_el)
    b_dz = dist_brain * np.cos(b_el) * np.cos(b_az)
    eye_b_obl = [target_brain[0] + b_dx, target_brain[1] + b_dy, target_brain[2] + b_dz]
    
    renderer.clear()
    renderer.set_camera(eye_b_obl, target_brain, up=(0, 1, 0), fov=fov_brain)
    renderer.render_primitives(brain_prims, color=COLOR_BRAIN, shininess=18.0)
    img_b_obl = renderer.capture_image()
    b_obl_path = r"assets\anatomy\previews\brain\brain_oblique.png"
    img_b_obl.save(b_obl_path)
    print(f"  Saved -> {b_obl_path}")
    
    # 7. Brain Base View (Ventral / Inferior)
    print("Rendering brain_base.png...")
    eye_b_base = [target_brain[0], target_brain[1] - dist_brain, target_brain[2]]
    renderer.clear()
    renderer.set_camera(eye_b_base, target_brain, up=(0, 0, 1), fov=fov_brain)
    renderer.render_primitives(brain_prims, color=COLOR_BRAIN, shininess=18.0)
    img_b_base = renderer.capture_image()
    b_base_path = r"assets\anatomy\previews\brain\brain_base.png"
    img_b_base.save(b_base_path)
    print(f"  Saved -> {b_base_path}")
    
    # Close OpenGL window
    renderer.close()
    
    # =========================================================================
    # PART C: COMPOSE HIGH-RESOLUTION SCIENTIFIC CONTACT SHEET
    # =========================================================================
    print("\n--- Composing Preview Contact Sheet ---")
    # Contact sheet combines:
    # 1. Forearm anterior view
    # 2. Forearm posterior view
    # 3. Forearm three-quarter view with flexor highlight
    # 4. Forearm three-quarter view with extensor highlight
    # 5. Brain lateral view
    # 6. Brain oblique view
    
    # Create highlighted versions using the pixel-aligned masks
    tq_base_rgba = Image.open(tq_path).convert("RGBA")
    f_mask = Image.open(flexor_mask_path).convert("L")
    e_mask = Image.open(extensor_mask_path).convert("L")
    
    # 1) Flexor Highlight Overlay (Vibrant Cyan / Teal Bio-luminescence)
    tq_flex_hl = tq_base_rgba.copy()
    tq_flex_arr = np.array(tq_flex_hl, dtype=np.float32)
    f_mask_arr = np.array(f_mask, dtype=np.float32) / 255.0 # [H, W]
    
    # Blend glow
    cyan_glow = np.array([0, 240, 210], dtype=np.float32) # RGB
    for c in range(3):
        # Multiplicative and additive blend
        tq_flex_arr[:, :, c] = tq_flex_arr[:, :, c] * (1.0 - 0.65 * f_mask_arr) + cyan_glow[c] * 0.75 * f_mask_arr
    tq_flex_arr = np.clip(tq_flex_arr, 0, 255).astype(np.uint8)
    img_tq_flexor_hl = Image.fromarray(tq_flex_arr, mode="RGBA")
    
    # 2) Extensor Highlight Overlay (Vibrant Amber / Coral Bio-luminescence)
    tq_ext_hl = tq_base_rgba.copy()
    tq_ext_arr = np.array(tq_ext_hl, dtype=np.float32)
    e_mask_arr = np.array(e_mask, dtype=np.float32) / 255.0
    
    coral_glow = np.array([255, 110, 40], dtype=np.float32) # RGB
    for c in range(3):
        tq_ext_arr[:, :, c] = tq_ext_arr[:, :, c] * (1.0 - 0.65 * e_mask_arr) + coral_glow[c] * 0.75 * e_mask_arr
    tq_ext_arr = np.clip(tq_ext_arr, 0, 255).astype(np.uint8)
    img_tq_extensor_hl = Image.fromarray(tq_ext_arr, mode="RGBA")
    
    # Assemble 3 columns x 2 rows contact sheet
    tile_w, tile_h = 800, 800
    margin_x, margin_y = 40, 40
    header_h = 140
    footer_h = 60
    
    sheet_w = 3 * tile_w + 4 * margin_x
    sheet_h = 2 * tile_h + 3 * margin_y + header_h + footer_h
    
    # Create dark slate background
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (11, 14, 20, 255))
    draw = ImageDraw.Draw(sheet)
    
    # Typography: Try system fonts (Segoe UI, Arial)
    try:
        font_title = ImageFont.truetype("segoeui.ttf", 36)
        font_sub = ImageFont.truetype("segoeui.ttf", 20)
        font_card_title = ImageFont.truetype("segoeuib.ttf", 22)
        font_card_sub = ImageFont.truetype("segoeui.ttf", 16)
        font_tag = ImageFont.truetype("segoeuib.ttf", 14)
    except Exception:
        try:
            font_title = ImageFont.truetype("arial.ttf", 36)
            font_sub = ImageFont.truetype("arial.ttf", 20)
            font_card_title = ImageFont.truetype("arialbd.ttf", 22)
            font_card_sub = ImageFont.truetype("arial.ttf", 16)
            font_tag = ImageFont.truetype("arialbd.ttf", 14)
        except Exception:
            font_title = ImageFont.load_default()
            font_sub = font_title
            font_card_title = font_title
            font_card_sub = font_title
            font_tag = font_title

    # Header
    draw.text((margin_x, 30), "HYBRID EEG–EMG ANATOMICAL GROUNDING SYSTEM", fill=(240, 243, 246), font=font_title)
    draw.text((margin_x, 78), "Offline Biological Ground Truth Renders & Muscular Compartment Mapping | Allen Institute Brain (NIH 3DPX-020960) & Open3D Upper Limb", fill=(136, 146, 160), font=font_sub)
    draw.line([(margin_x, 115), (sheet_w - margin_x, 115)], fill=(32, 40, 56), width=2)
    
    tiles_data = [
        # (Image, Title, Subtitle, Tag, Tag_Color)
        (Image.open(ant_path), "FOREARM ANTERIOR VIEW", "Base Musculoskeletal Anatomy (Elbow to Hand)", "EMG BASE", (60, 110, 180)),
        (Image.open(post_path), "FOREARM POSTERIOR VIEW", "Extensor Compartment Surface & Dorsal Carpus", "EMG BASE", (60, 110, 180)),
        (img_tq_flexor_hl, "CH1 FLEXOR ACTIVATION OVERLAY", "Target: FCR, FCU, PL, FDS, FDP, FPL", "CH1 FLEXOR", (0, 190, 160)),
        (img_tq_extensor_hl, "CH2 EXTENSOR ACTIVATION OVERLAY", "Target: ECRL, ECRB, ED, EDM, ECU, EPL, EPB, EI", "CH2 EXTENSOR", (230, 95, 35)),
        (Image.open(b_lat_path), "WHOLE BRAIN LATERAL VIEW", "Cerebral Cortex, Lateral Sulcus & Cerebellum", "EEG GROUNDING", (140, 90, 210)),
        (Image.open(b_obl_path), "WHOLE BRAIN OBLIQUE VIEW", "Anterolateral Topography (10-20 Continuous Loci)", "EEG GROUNDING", (140, 90, 210)),
    ]
    
    for i, (tile_img, title, subtitle, tag, tag_color) in enumerate(tiles_data):
        row = i // 3
        col = i % 3
        x = margin_x + col * (tile_w + margin_x)
        y = header_h + margin_y + row * (tile_h + margin_y)
        
        # Draw card container
        card_rect = [x, y, x + tile_w, y + tile_h]
        draw.rounded_rectangle(card_rect, radius=12, fill=(18, 22, 32, 255), outline=(36, 44, 62), width=2)
        
        # Subtle grid background inside card
        grid_col = (24, 29, 42)
        for gx in range(x + 40, x + tile_w, 80):
            draw.line([(gx, y + 10), (gx, y + tile_h - 70)], fill=grid_col, width=1)
        for gy in range(y + 40, y + tile_h - 70, 80):
            draw.line([(x + 10, gy), (x + tile_w - 10, gy)], fill=grid_col, width=1)
            
        # Resize rendered image to fit inside card
        preview_sz = tile_w - 60
        img_resized = tile_img.resize((preview_sz, preview_sz), Image.Resampling.LANCZOS)
        sheet.paste(img_resized, (x + 30, y + 20), img_resized)
        
        # Tag pill
        tag_w = draw.textlength(tag, font=font_tag) + 20
        tag_rect = [x + 25, y + tile_h - 60, x + 25 + tag_w, y + tile_h - 35]
        draw.rounded_rectangle(tag_rect, radius=6, fill=tag_color)
        draw.text((x + 35, y + tile_h - 57), tag, fill=(255, 255, 255), font=font_tag)
        
        # Titles
        draw.text((x + 35 + tag_w + 10, y + tile_h - 62), title, fill=(240, 243, 246), font=font_card_title)
        draw.text((x + 35 + tag_w + 10, y + tile_h - 38), subtitle, fill=(140, 150, 165), font=font_card_sub)

    # Footer
    draw.line([(margin_x, sheet_h - footer_h + 10), (sheet_w - margin_x, sheet_h - footer_h + 10)], fill=(32, 40, 56), width=1)
    footer_text = "HYBRID BCI SIMULATION PIPELINE  |  127.0.0.1:5005 (EEG)  |  127.0.0.1:5006 (EMG)  |  UNITY 3D CREATION WORKSPACE COMPATIBLE"
    draw.text((margin_x, sheet_h - footer_h + 24), footer_text, fill=(100, 110, 125), font=font_sub)
    
    contact_path = r"assets\anatomy\previews\contact_sheet.png"
    sheet.save(contact_path)
    print(f"\nContact sheet successfully created -> {contact_path}")
    print(f"Dimensions: {sheet_w} x {sheet_h} pixels")
    print("\n=== PIPELINE EXECUTION COMPLETED SUCCESSFULLY ===")

if __name__ == "__main__":
    main()

