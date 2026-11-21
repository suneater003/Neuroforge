"""
glTF 2.0 and GLB Loader.
Supports .glb and .gltf with external .bin buffers.
Extracts nodes, meshes, primitives, transforms, and attributes.
"""

import os
import json
import struct
import numpy as np

TYPE_MAP = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32
}

COMP_COUNT = {
    'SCALAR': 1,
    'VEC2': 2,
    'VEC3': 3,
    'VEC4': 4,
    'MAT4': 16
}

def quat_to_matrix(q):
    """Convert quaternion [x, y, z, w] to 4x4 rotation matrix."""
    x, y, z, w = q
    return np.array([
        [1 - 2*(y*y + z*z),     2*(x*y - z*w),     2*(x*z + y*w), 0],
        [    2*(x*y + z*w), 1 - 2*(x*x + z*z),     2*(y*z - x*w), 0],
        [    2*(x*z - y*w),     2*(y*z + x*w), 1 - 2*(x*x + y*y), 0],
        [                0,                 0,                 0, 1]
    ], dtype=np.float32)

def compose_transform(translation=None, rotation=None, scale=None, matrix=None):
    """Compute 4x4 transformation matrix from TRS or matrix."""
    if matrix is not None:
        return np.array(matrix, dtype=np.float32).reshape(4, 4).T
    
    T = np.eye(4, dtype=np.float32)
    R = np.eye(4, dtype=np.float32)
    S = np.eye(4, dtype=np.float32)
    
    if translation is not None:
        T[0, 3] = translation[0]
        T[1, 3] = translation[1]
        T[2, 3] = translation[2]
        
    if rotation is not None:
        R = quat_to_matrix(rotation)
        
    if scale is not None:
        S[0, 0] = scale[0]
        S[1, 1] = scale[1]
        S[2, 2] = scale[2]
        
    return T @ R @ S

class GLTFModel:
    def __init__(self, file_path):
        self.file_path = file_path
        self.dir_path = os.path.dirname(file_path)
        self.data, self.buffers = self._read_model(file_path)
        self.nodes = self.data.get('nodes', [])
        self.meshes = self.data.get('meshes', [])
        self.materials = self.data.get('materials', [])
        self.accessors = self.data.get('accessors', [])
        self.buffer_views = self.data.get('bufferViews', [])
        self.node_world_transforms = self._compute_world_transforms()

    def _read_model(self, path):
        if path.lower().endswith('.glb'):
            with open(path, 'rb') as f:
                magic, version, length = struct.unpack('<4sII', f.read(12))
                chunk_len, chunk_type = struct.unpack('<II', f.read(8))
                json_bytes = f.read(chunk_len)
                data = json.loads(json_bytes.decode('utf-8'))
                
                chunk_len2, chunk_type2 = struct.unpack('<II', f.read(8))
                bin_blob = f.read(chunk_len2)
                return data, [bin_blob]
        else:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            buffers = []
            for b in data.get('buffers', []):
                uri = b.get('uri')
                if uri:
                    bin_path = os.path.join(self.dir_path, uri)
                    with open(bin_path, 'rb') as bf:
                        buffers.append(bf.read())
            return data, buffers

    def get_accessor_data(self, acc_idx):
        if acc_idx is None:
            return None
        acc = self.accessors[acc_idx]
        if 'bufferView' not in acc:
            return None
        bv_idx = acc['bufferView']
        bv = self.buffer_views[bv_idx]
        buf_idx = bv.get('buffer', 0)
        bin_blob = self.buffers[buf_idx]
        
        dtype = TYPE_MAP[acc['componentType']]
        count = acc['count']
        num_comp = COMP_COUNT[acc['type']]
        byte_offset = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
        byte_stride = bv.get('byteStride', 0)
        
        item_size = dtype().itemsize * num_comp
        if byte_stride == 0 or byte_stride == item_size:
            raw = bin_blob[byte_offset : byte_offset + count * item_size]
            arr = np.frombuffer(raw, dtype=dtype)
            if num_comp > 1:
                return arr.reshape(count, num_comp)
            return arr
        else:
            # Strided access
            res = []
            for i in range(count):
                start = byte_offset + i * byte_stride
                raw = bin_blob[start : start + item_size]
                res.append(np.frombuffer(raw, dtype=dtype))
            arr = np.array(res)
            if num_comp > 1:
                return arr.reshape(count, num_comp)
            return arr

    def _compute_world_transforms(self):
        parent_map = {}
        for parent_idx, node in enumerate(self.nodes):
            for child_idx in node.get('children', []):
                parent_map[child_idx] = parent_idx

        local_transforms = []
        for node in self.nodes:
            t = node.get('translation')
            r = node.get('rotation')
            s = node.get('scale')
            m = node.get('matrix')
            local_transforms.append(compose_transform(t, r, s, m))

        world_transforms = [None] * len(self.nodes)
        
        def get_world(idx):
            if world_transforms[idx] is not None:
                return world_transforms[idx]
            local = local_transforms[idx]
            if idx in parent_map:
                world = get_world(parent_map[idx]) @ local
            else:
                world = local
            world_transforms[idx] = world
            return world

        for i in range(len(self.nodes)):
            get_world(i)
            
        return world_transforms

    def get_mesh_primitives(self, mesh_idx, world_mat=None):
        if world_mat is None:
            world_mat = np.eye(4, dtype=np.float32)
            
        mesh = self.meshes[mesh_idx]
        prims = []
        for prim in mesh.get('primitives', []):
            pos_acc = prim['attributes'].get('POSITION')
            norm_acc = prim['attributes'].get('NORMAL')
            ind_acc = prim.get('indices')
            
            positions = self.get_accessor_data(pos_acc)
            if positions is None:
                continue
            normals = self.get_accessor_data(norm_acc)
            indices = self.get_accessor_data(ind_acc)
            
            if indices is not None:
                indices = indices.reshape(-1, 3)
            else:
                indices = np.arange(len(positions), dtype=np.uint32).reshape(-1, 3)
                
            # Apply world transform
            ones = np.ones((len(positions), 1), dtype=np.float32)
            pos_h = np.hstack([positions, ones])
            world_pos = (pos_h @ world_mat.T)[:, :3]
            
            if normals is not None:
                rot_scale = world_mat[:3, :3]
                try:
                    inv_trans = np.linalg.inv(rot_scale).T
                    world_norm = (normals @ inv_trans.T)
                    norm_len = np.linalg.norm(world_norm, axis=1, keepdims=True)
                    norm_len[norm_len == 0] = 1.0
                    world_norm = world_norm / norm_len
                except Exception:
                    world_norm = normals
            else:
                # Compute face normals if normal attribute is missing
                world_norm = None
                
            prims.append({
                'positions': world_pos,
                'normals': world_norm,
                'indices': indices,
                'material': prim.get('material')
            })
        return prims

if __name__ == '__main__':
    gltf_path = r'assets\anatomy\source\upper_limb\zip_extracted\gltf\upper-limb-human-anatomy-3d-model.gltf'
    model = GLTFModel(gltf_path)
    print('Loaded upper-limb glTF successfully.')
    print('Meshes:', len(model.meshes), 'Nodes:', len(model.nodes))
    p0 = model.get_mesh_primitives(0)
    print('Primitive 0 positions shape:', p0[0]['positions'].shape)
    print('Primitive 0 indices shape:', p0[0]['indices'].shape)
