"""
High-Fidelity Anatomical OpenGL Studio Renderer.
Uses Pygame hidden OpenGL context and native opengl32.dll with zero external dependencies.
Renders 1024x1024 studio-quality images with transparent background, studio lighting,
and pixel-aligned activation masks.
"""

import os
import ctypes
import numpy as np
from PIL import Image
import pygame
from pygame.locals import *

# OpenGL Constants
GL_DEPTH_TEST = 0x0B71
GL_COLOR_BUFFER_BIT = 0x00004000
GL_DEPTH_BUFFER_BIT = 0x00000100
GL_LIGHTING = 0x0B50
GL_LIGHT0 = 0x4000
GL_LIGHT1 = 0x4001
GL_LIGHT2 = 0x4002
GL_DIFFUSE = 0x1201
GL_SPECULAR = 0x1202
GL_AMBIENT = 0x1200
GL_POSITION = 0x1203
GL_COLOR_MATERIAL = 0x0B57
GL_PROJECTION = 0x1701
GL_MODELVIEW = 0x1700
GL_SMOOTH = 0x1D01
GL_NORMALIZE = 0x0BA1
GL_VERTEX_ARRAY = 0x8074
GL_NORMAL_ARRAY = 0x8075
GL_FLOAT = 0x1406
GL_UNSIGNED_INT = 0x1405
GL_TRIANGLES = 0x0004
GL_RGBA = 0x1908
GL_UNSIGNED_BYTE = 0x1401
GL_FRONT_AND_BACK = 0x0408
GL_AMBIENT_AND_DIFFUSE = 0x1602
GL_SHININESS = 0x1601
GL_BLEND = 0x0BE2
GL_SRC_ALPHA = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_CULL_FACE = 0x0B44

gl = ctypes.windll.opengl32

def perspective_matrix(fovy, aspect, z_near, z_far):
    """Compute 4x4 perspective projection matrix."""
    f = 1.0 / np.tan(np.radians(fovy) / 2.0)
    mat = np.zeros((4, 4), dtype=np.float32)
    mat[0, 0] = f / aspect
    mat[1, 1] = f
    mat[2, 2] = (z_far + z_near) / (z_near - z_far)
    mat[2, 3] = (2.0 * z_far * z_near) / (z_near - z_far)
    mat[3, 2] = -1.0
    return mat

def look_at_matrix(eye, target, up):
    """Compute 4x4 view matrix."""
    eye = np.array(eye, dtype=np.float32)
    target = np.array(target, dtype=np.float32)
    up = np.array(up, dtype=np.float32)
    
    forward = target - eye
    forward /= np.linalg.norm(forward)
    
    side = np.cross(forward, up)
    side /= np.linalg.norm(side)
    
    up_vec = np.cross(side, forward)
    
    mat = np.eye(4, dtype=np.float32)
    mat[0, :3] = side
    mat[1, :3] = up_vec
    mat[2, :3] = -forward
    mat[0, 3] = -np.dot(side, eye)
    mat[1, 3] = -np.dot(up_vec, eye)
    mat[2, 3] = np.dot(forward, eye)
    return mat

class StudioRenderer:
    def __init__(self, width=1024, height=1024):
        self.width = width
        self.height = height
        if not pygame.get_init():
            pygame.init()
        self.screen = pygame.display.set_mode((width, height), OPENGL | HIDDEN | DOUBLEBUF)
        self._init_gl()

    def _init_gl(self):
        gl.glViewport(0, 0, self.width, self.height)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glEnable(GL_NORMALIZE)
        gl.glShadeModel(GL_SMOOTH)
        
        # Blending for clean transparent backgrounds
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        
        # Color material tracking
        gl.glEnable(GL_COLOR_MATERIAL)
        gl.glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        
        # Transparent background clear color
        gl.glClearColor(ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0))

    def setup_lighting(self, key_dir=(1.2, 1.6, 1.4), fill_dir=(-1.4, 0.6, 0.9), rim_dir=(0.0, -1.2, -1.6)):
        """Configure 3-point scientific studio lighting."""
        gl.glEnable(GL_LIGHTING)
        
        # Key light: Strong, slightly warm directional light
        gl.glEnable(GL_LIGHT0)
        key_pos = (ctypes.c_float * 4)(key_dir[0], key_dir[1], key_dir[2], 0.0)
        key_diff = (ctypes.c_float * 4)(0.96, 0.94, 0.91, 1.0)
        key_spec = (ctypes.c_float * 4)(0.55, 0.55, 0.55, 1.0)
        gl.glLightfv(GL_LIGHT0, GL_POSITION, key_pos)
        gl.glLightfv(GL_LIGHT0, GL_DIFFUSE, key_diff)
        gl.glLightfv(GL_LIGHT0, GL_SPECULAR, key_spec)
        
        # Fill light: Softer, cool ambient bounce
        gl.glEnable(GL_LIGHT1)
        fill_pos = (ctypes.c_float * 4)(fill_dir[0], fill_dir[1], fill_dir[2], 0.0)
        fill_diff = (ctypes.c_float * 4)(0.48, 0.52, 0.58, 1.0)
        fill_spec = (ctypes.c_float * 4)(0.2, 0.2, 0.2, 1.0)
        gl.glLightfv(GL_LIGHT1, GL_POSITION, fill_pos)
        gl.glLightfv(GL_LIGHT1, GL_DIFFUSE, fill_diff)
        gl.glLightfv(GL_LIGHT1, GL_SPECULAR, fill_spec)
        
        # Rim light: Backlight accentuating anatomical contours
        gl.glEnable(GL_LIGHT2)
        rim_pos = (ctypes.c_float * 4)(rim_dir[0], rim_dir[1], rim_dir[2], 0.0)
        rim_diff = (ctypes.c_float * 4)(0.50, 0.54, 0.62, 1.0)
        rim_spec = (ctypes.c_float * 4)(0.4, 0.4, 0.4, 1.0)
        gl.glLightfv(GL_LIGHT2, GL_POSITION, rim_pos)
        gl.glLightfv(GL_LIGHT2, GL_DIFFUSE, rim_diff)
        gl.glLightfv(GL_LIGHT2, GL_SPECULAR, rim_spec)
        
        # Ambient light
        amb = (ctypes.c_float * 4)(0.35, 0.35, 0.37, 1.0)
        gl.glLightModelfv(0x0B53, amb) # GL_LIGHT_MODEL_AMBIENT

    def set_camera(self, eye, target, up=(0, 1, 0), fov=36.0, z_near=0.05, z_far=50.0):
        """Set up projection and view matrices."""
        aspect = self.width / float(self.height)
        proj = perspective_matrix(fov, aspect, z_near, z_far)
        view = look_at_matrix(eye, target, up)
        
        gl.glMatrixMode(GL_PROJECTION)
        gl.glLoadMatrixf(proj.T.copy().ctypes.data_as(ctypes.c_void_p))
        
        gl.glMatrixMode(GL_MODELVIEW)
        gl.glLoadMatrixf(view.T.copy().ctypes.data_as(ctypes.c_void_p))

    def clear(self):
        gl.glClearColor(ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0))
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

    def render_primitives(self, primitives_list, color=(0.85, 0.77, 0.72, 1.0), shininess=25.0):
        """Render a list of mesh primitives with given color and specular properties."""
        gl.glEnableClientState(GL_VERTEX_ARRAY)
        gl.glEnableClientState(GL_NORMAL_ARRAY)
        
        spec = (ctypes.c_float * 4)(0.25, 0.25, 0.25, 1.0)
        gl.glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, spec)
        gl.glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, ctypes.c_float(shininess))
        
        r, g, b, a = color if len(color) == 4 else (*color, 1.0)
        gl.glColor4f(ctypes.c_float(r), ctypes.c_float(g), ctypes.c_float(b), ctypes.c_float(a))
        
        for p in primitives_list:
            pos = p['positions']
            norm = p['normals']
            indices = p['indices']
            
            if pos is None or len(pos) == 0 or indices is None or len(indices) == 0:
                continue
                
            pos_c = np.ascontiguousarray(pos, dtype=np.float32)
            idx_c = np.ascontiguousarray(indices.flatten(), dtype=np.uint32)
            
            gl.glVertexPointer(3, GL_FLOAT, 0, pos_c.ctypes.data_as(ctypes.c_void_p))
            
            if norm is not None and len(norm) == len(pos):
                norm_c = np.ascontiguousarray(norm, dtype=np.float32)
                gl.glNormalPointer(GL_FLOAT, 0, norm_c.ctypes.data_as(ctypes.c_void_p))
            else:
                gl.glDisableClientState(GL_NORMAL_ARRAY)
                
            gl.glDrawElements(GL_TRIANGLES, len(idx_c), GL_UNSIGNED_INT, idx_c.ctypes.data_as(ctypes.c_void_p))
            
            if norm is None or len(norm) != len(pos):
                gl.glEnableClientState(GL_NORMAL_ARRAY)
                
        gl.glDisableClientState(GL_VERTEX_ARRAY)
        gl.glDisableClientState(GL_NORMAL_ARRAY)

    def render_scene(self, scene_items):
        """
        Render scene items with multi-material support.
        Each item: {'prim': primitive_dict, 'color': (r, g, b, a), 'shininess': float}
        """
        gl.glEnableClientState(GL_VERTEX_ARRAY)
        gl.glEnableClientState(GL_NORMAL_ARRAY)
        
        spec = (ctypes.c_float * 4)(0.30, 0.30, 0.30, 1.0)
        gl.glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, spec)
        
        current_color = None
        current_shininess = None
        
        for item in scene_items:
            p = item['prim']
            color = item.get('color', (0.85, 0.77, 0.72, 1.0))
            shininess = item.get('shininess', 25.0)
            
            if color != current_color:
                r, g, b, a = color if len(color) == 4 else (*color, 1.0)
                gl.glColor4f(ctypes.c_float(r), ctypes.c_float(g), ctypes.c_float(b), ctypes.c_float(a))
                current_color = color
                
            if shininess != current_shininess:
                gl.glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, ctypes.c_float(shininess))
                current_shininess = shininess
                
            pos = p['positions']
            norm = p['normals']
            indices = p['indices']
            
            if pos is None or len(pos) == 0 or indices is None or len(indices) == 0:
                continue
                
            pos_c = np.ascontiguousarray(pos, dtype=np.float32)
            idx_c = np.ascontiguousarray(indices.flatten(), dtype=np.uint32)
            
            gl.glVertexPointer(3, GL_FLOAT, 0, pos_c.ctypes.data_as(ctypes.c_void_p))
            
            if norm is not None and len(norm) == len(pos):
                norm_c = np.ascontiguousarray(norm, dtype=np.float32)
                gl.glNormalPointer(GL_FLOAT, 0, norm_c.ctypes.data_as(ctypes.c_void_p))
            else:
                gl.glDisableClientState(GL_NORMAL_ARRAY)
                
            gl.glDrawElements(GL_TRIANGLES, len(idx_c), GL_UNSIGNED_INT, idx_c.ctypes.data_as(ctypes.c_void_p))
            
            if norm is None or len(norm) != len(pos):
                gl.glEnableClientState(GL_NORMAL_ARRAY)
                
        gl.glDisableClientState(GL_VERTEX_ARRAY)
        gl.glDisableClientState(GL_NORMAL_ARRAY)

    def render_mask_primitives(self, target_prims, non_target_prims):
        """
        Render pure grayscale binary mask (pixel-aligned):
        Target primitives -> Pure White #FFFFFF (1.0, 1.0, 1.0, 1.0)
        Non-target primitives -> Pure Black #000000 (0.0, 0.0, 0.0, 1.0)
        Background -> Pure Black #000000 (0.0, 0.0, 0.0, 1.0)
        Lighting disabled to ensure flat pure colors with zero shading gradient.
        """
        gl.glDisable(GL_LIGHTING)
        gl.glClearColor(ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(1.0))
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        
        gl.glEnableClientState(GL_VERTEX_ARRAY)
        gl.glDisableClientState(GL_NORMAL_ARRAY)
        
        # 1. Render non-target primitives in pure black
        gl.glColor4f(ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(1.0))
        for p in non_target_prims:
            pos = p['positions']
            indices = p['indices']
            if pos is None or len(pos) == 0 or indices is None or len(indices) == 0:
                continue
            pos_c = np.ascontiguousarray(pos, dtype=np.float32)
            idx_c = np.ascontiguousarray(indices.flatten(), dtype=np.uint32)
            gl.glVertexPointer(3, GL_FLOAT, 0, pos_c.ctypes.data_as(ctypes.c_void_p))
            gl.glDrawElements(GL_TRIANGLES, len(idx_c), GL_UNSIGNED_INT, idx_c.ctypes.data_as(ctypes.c_void_p))
            
        # 2. Render target primitives in pure white
        gl.glColor4f(ctypes.c_float(1.0), ctypes.c_float(1.0), ctypes.c_float(1.0), ctypes.c_float(1.0))
        for p in target_prims:
            pos = p['positions']
            indices = p['indices']
            if pos is None or len(pos) == 0 or indices is None or len(indices) == 0:
                continue
            pos_c = np.ascontiguousarray(pos, dtype=np.float32)
            idx_c = np.ascontiguousarray(indices.flatten(), dtype=np.uint32)
            gl.glVertexPointer(3, GL_FLOAT, 0, pos_c.ctypes.data_as(ctypes.c_void_p))
            gl.glDrawElements(GL_TRIANGLES, len(idx_c), GL_UNSIGNED_INT, idx_c.ctypes.data_as(ctypes.c_void_p))
            
        gl.glDisableClientState(GL_VERTEX_ARRAY)
        # Restore lighting
        gl.glEnable(GL_LIGHTING)
        gl.glClearColor(ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0), ctypes.c_float(0.0))

    def capture_image(self, is_mask=False):
        """Read frame buffer into PIL Image."""
        buffer = (ctypes.c_ubyte * (self.width * self.height * 4))()
        gl.glReadPixels(0, 0, self.width, self.height, GL_RGBA, GL_UNSIGNED_BYTE, buffer)
        
        arr = np.frombuffer(buffer, dtype=np.uint8).reshape((self.height, self.width, 4))
        arr = np.flipud(arr)
        
        if is_mask:
            # Pure binary mask (0 or 255)
            gray = arr[:, :, 0]
            mask = np.where(gray > 128, 255, 0).astype(np.uint8)
            return Image.fromarray(mask, mode='L')
        else:
            return Image.fromarray(arr, mode='RGBA')

    def close(self):
        pygame.quit()
