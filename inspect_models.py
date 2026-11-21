"""
Inspection script for anatomical GLB and glTF models.
Analyzes node hierarchies, meshes, primitives, materials, textures,
bounding boxes, dimensions, orientation, and identifies anatomical structures.
"""

import os
import sys
import json
import struct
import numpy as np

def parse_glb_or_gltf(filepath):
    if filepath.endswith('.glb'):
        with open(filepath, 'rb') as f:
            magic, version, length = struct.unpack('<4sII', f.read(12))
            assert magic == b'glTF', f"Invalid magic: {magic}"
            chunk_len, chunk_type = struct.unpack('<II', f.read(8))
            assert chunk_type == 0x4E4F534A, f"Invalid chunk type: {chunk_type}"
            json_bytes = f.read(chunk_len)
            data = json.loads(json_bytes.decode('utf-8'))
            
            # Read BIN chunk if present
            bin_chunk = b""
            if f.tell() < length:
                bchunk_len, bchunk_type = struct.unpack('<II', f.read(8))
                if bchunk_type == 0x004E4942: # 'BIN\x00'
                    bin_chunk = f.read(bchunk_len)
            return data, bin_chunk, os.path.dirname(filepath)
    else:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # Check external bin buffers
        base_dir = os.path.dirname(filepath)
        bin_buffers = []
        for buf in data.get('buffers', []):
            uri = buf.get('uri')
            if uri:
                bin_path = os.path.join(base_dir, uri)
                if os.path.exists(bin_path):
                    with open(bin_path, 'rb') as bf:
                        bin_buffers.append(bf.read())
        bin_chunk = bin_buffers[0] if bin_buffers else b""
        return data, bin_chunk, base_dir

def inspect_model(filepath, label):
    print(f"\n=======================================================")
    print(f"MODEL: {label}")
    print(f"PATH: {filepath}")
    print(f"=======================================================")
    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
    print(f"File Size: {file_size_mb:.2f} MB")
    
    data, bin_chunk, base_dir = parse_glb_or_gltf(filepath)
    asset = data.get('asset', {})
    print(f"Asset Version: {asset.get('version')}")
    print(f"Generator: {asset.get('generator')}")
    
    scenes = data.get('scenes', [])
    nodes = data.get('nodes', [])
    meshes = data.get('meshes', [])
    materials = data.get('materials', [])
    textures = data.get('textures', [])
    images = data.get('images', [])
    accessors = data.get('accessors', [])
    
    print(f"Counts: Scenes={len(scenes)}, Nodes={len(nodes)}, Meshes={len(meshes)}, Materials={len(materials)}, Textures={len(textures)}, Images={len(images)}")
    
    # Calculate bounding box from accessors for position
    min_coords = [float('inf'), float('inf'), float('inf')]
    max_coords = [float('-inf'), float('-inf'), float('-inf')]
    
    total_primitives = 0
    total_triangles = 0
    
    for mesh in meshes:
        for prim in mesh.get('primitives', []):
            total_primitives += 1
            pos_acc_idx = prim.get('attributes', {}).get('POSITION')
            if pos_acc_idx is not None and pos_acc_idx < len(accessors):
                acc = accessors[pos_acc_idx]
                if 'min' in acc and 'max' in acc:
                    for i in range(3):
                        min_coords[i] = min(min_coords[i], acc['min'][i])
                        max_coords[i] = max(max_coords[i], acc['max'][i])
            # Count indices
            indices_acc_idx = prim.get('indices')
            if indices_acc_idx is not None and indices_acc_idx < len(accessors):
                total_triangles += accessors[indices_acc_idx]['count'] // 3
                
    dims = [max_coords[i] - min_coords[i] for i in range(3)]
    print(f"Total Primitives: {total_primitives}, Total Triangles: {total_triangles:,}")
    print(f"Bounding Box Min: {[round(x, 4) for x in min_coords]}")
    print(f"Bounding Box Max: {[round(x, 4) for x in max_coords]}")
    print(f"Dimensions (X, Y, Z): {[round(x, 4) for x in dims]}")
    
    # Analyze node hierarchy
    print("\n--- NODE HIERARCHY SUMMARY ---")
    node_mesh_map = {}
    for idx, node in enumerate(nodes):
        if 'mesh' in node:
            node_mesh_map[idx] = node['mesh']
            
    print(f"Nodes with mesh references: {len(node_mesh_map)}")
    
    # Collect all node names and mesh names
    named_nodes = [(i, n.get('name', '')) for i, n in enumerate(nodes) if n.get('name')]
    named_meshes = [(i, m.get('name', '')) for i, m in enumerate(meshes) if m.get('name')]
    named_mats = [(i, m.get('name', '')) for i, m in enumerate(materials) if m.get('name')]
    
    print(f"Named nodes: {len(named_nodes)} / {len(nodes)}")
    print(f"Named meshes: {len(named_meshes)} / {len(meshes)}")
    print(f"Named materials: {len(named_mats)} / {len(materials)}")
    
    return data, nodes, meshes, materials

if __name__ == "__main__":
    b_data, b_nodes, b_meshes, b_mats = inspect_model(
        r"d:\programs\major\assets\anatomy\source\brain\3d-vh-m-allen-brain.glb",
        "Allen Brain 3D Model"
    )
    
    u_glb_data, u_glb_nodes, u_glb_meshes, u_glb_mats = inspect_model(
        r"d:\programs\major\assets\anatomy\source\upper_limb\upper-limb.glb",
        "Upper Limb GLB"
    )
    
    u_gltf_data, u_gltf_nodes, u_gltf_meshes, u_gltf_mats = inspect_model(
        r"d:\programs\major\assets\anatomy\source\upper_limb\zip_extracted\gltf\upper-limb-human-anatomy-3d-model.gltf",
        "Upper Limb Extracted glTF"
    )

