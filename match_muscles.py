"""
Detailed inspector and muscle matcher for Upper Limb and Brain.
"""

import os
import json
import csv
from inspect_models import parse_glb_or_gltf

def inspect_upper_limb_muscles():
    glb_path = r"d:\programs\major\assets\anatomy\source\upper_limb\upper-limb.glb"
    data, _, _ = parse_glb_or_gltf(glb_path)
    nodes = data.get('nodes', [])
    meshes = data.get('meshes', [])
    materials = data.get('materials', [])
    
    print("Total nodes:", len(nodes))
    print("Total meshes:", len(meshes))
    print("Total materials:", len(materials))
    
    # Target candidates for CH1 Flexor and CH2 Extensor
    flexor_candidates = [
        "Flexor carpi radialis",
        "Flexor carpi ulnaris",
        "Palmaris longus",
        "Flexor digitorum superficialis",
        "Flexor digitorum profundus",
        "Flexor pollicis longus"
    ]
    
    extensor_candidates = [
        "Extensor carpi radialis longus",
        "Extensor carpi radialis brevis",
        "Extensor digitorum",
        "Extensor digiti minimi",
        "Extensor carpi ulnaris",
        "Extensor pollicis longus",
        "Extensor pollicis brevis",
        "Extensor indicis"
    ]
    
    other_forearm = [
        "Pronator teres",
        "Pronator quadratus",
        "Supinator",
        "Brachioradialis",
        "Anconeus"
    ]
    
    all_targets = (
        [("CH1 - FLEXOR", "Anterior", c) for c in flexor_candidates] +
        [("CH2 - EXTENSOR", "Posterior", c) for c in extensor_candidates] +
        [("OTHER - FOREARM", "Deep/Lateral", c) for c in other_forearm]
    )
    
    results = []
    
    print("\n--- MUSCLE MATCHING RESULTS ---")
    for channel, comp, target in all_targets:
        target_norm = target.lower().replace(" ", "_")
        target_norm_alt = target.lower()
        
        matches = []
        for idx, n in enumerate(nodes):
            name = n.get('name', '')
            name_norm = name.lower().replace(" ", "_").replace("-", "_")
            if target_norm in name_norm or target_norm_alt in name.lower():
                mesh_idx = n.get('mesh')
                mesh_name = meshes[mesh_idx].get('name') if mesh_idx is not None else ""
                matches.append((idx, name, mesh_idx, mesh_name))
                
        if matches:
            for m in matches:
                print(f"[{channel}] {target} -> Node {m[0]}: '{m[1]}' | Mesh {m[2]}: '{m[3]}'")
                results.append({
                    "Channel": channel,
                    "Anatomical structure name": target,
                    "Source mesh/node name": m[1],
                    "Compartment": comp,
                    "Identification status": "CONFIRMED",
                    "Notes": f"Node index {m[0]}, Mesh index {m[2]}"
                })
        else:
            print(f"[{channel}] {target} -> NOT FOUND")
            results.append({
                "Channel": channel,
                "Anatomical structure name": target,
                "Source mesh/node name": "N/A",
                "Compartment": comp,
                "Identification status": "NOT_PRESENT",
                "Notes": "Structure not present in model hierarchy"
            })
            
    # List all nodes in upper-limb that contain forearm / wrist / muscle
    print("\n--- SCANNING ALL MUSCLE NODES IN UPPER LIMB ---")
    muscle_nodes = []
    for idx, n in enumerate(nodes):
        name = n.get('name', '')
        if 'muscle' in name.lower() or 'tendon' in name.lower():
            muscle_nodes.append((idx, name))
            
    print(f"Total muscle/tendon nodes: {len(muscle_nodes)}")
    for m in muscle_nodes[:40]:
        print(f"   Node {m[0]:3d}: {m[1]}")
    if len(muscle_nodes) > 40:
        print(f"   ... and {len(muscle_nodes) - 40} more")
        
    return results

def inspect_brain_components():
    glb_path = r"d:\programs\major\assets\anatomy\source\brain\3d-vh-m-allen-brain.glb"
    data, _, _ = parse_glb_or_gltf(glb_path)
    nodes = data.get('nodes', [])
    meshes = data.get('meshes', [])
    materials = data.get('materials', [])
    
    print("\n=======================================================")
    print("BRAIN MODEL COMPONENT HIERARCHY")
    print("=======================================================")
    print(f"Total brain nodes: {len(nodes)}, meshes: {len(meshes)}, materials: {len(materials)}")
    for m in materials:
        print(f"Material: {m.get('name')}")
        
    print("\nSample brain node names (first 30):")
    for i, n in enumerate(nodes[:30]):
        print(f"   Node {i:3d}: {n.get('name')}")
        
    # Check for cortex, cerebellum, brainstem, lobes
    structures = ['cortex', 'cerebell', 'stem', 'frontal', 'temporal', 'parietal', 'occipital', 'thalamus', 'ventricle', 'hippocampus']
    for s in structures:
        matched = [n.get('name') for n in nodes if s in n.get('name', '').lower()]
        print(f"Keyword '{s}': {len(matched)} match(es), e.g. {matched[:3]}")

if __name__ == "__main__":
    results = inspect_upper_limb_muscles()
    inspect_brain_components()

