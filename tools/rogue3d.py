#!/usr/bin/env python3
"""The watcher, in three dimensions.

Vectors ran out at "flat shapes with eyes". This builds an actual hooded figure out of geometry and
lights it with a moon, a street, and a volume of fog, so cloth gets real folds, real falloff and real
silhouette. Cycles on the CPU, no GPU needed.

Run:  LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
      /home/agent/.venv-3d/bin/python tools/rogue3d.py

Writes renders/watcher-vNN.png and prints the render time.
"""
import math
import os
import sys
import time

import bpy
import bmesh
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "renders")
os.makedirs(OUT, exist_ok=True)

P = dict(
    tag=sys.argv[1] if len(sys.argv) > 1 else "v1",
    res=(760, 980),
    samples=64,
    hood_drop=0.0,      # lower the hood brow, so the face falls deeper into shadow
    fog=0.032,
    key=340.0,
    fill=26.0,
    eye=14.0,
)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = P["samples"]
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = P["res"]
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Filmic"
    sc.view_settings.look = "Medium High Contrast"
    return sc


def fabric(name, base=(0.012, 0.014, 0.018, 1), sheen=0.6, rough=0.86, bump=0.35, scale=48):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    bsdf = n["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = base
    bsdf.inputs["Roughness"].default_value = rough
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = 0.4
    # a woven bump, so cloth catches the rim light in a broken way instead of a plastic sweep
    tex = n.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 6
    tex.inputs["Roughness"].default_value = 0.62
    bmp = n.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    m.node_tree.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
    m.node_tree.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def cloth_object(name, build, mat, subdiv=2, displace=0.02, noise_scale=3.2):
    """build() returns a bmesh. Then we thicken it, smooth it and roughen it like cloth."""
    me = bpy.data.meshes.new(name)
    build.to_mesh(me)
    build.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)

    sol = ob.modifiers.new("solid", "SOLIDIFY")
    sol.thickness = 0.02
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.levels = subdiv
    sub.render_levels = subdiv
    tex = bpy.data.textures.new(name + "_cloth", "CLOUDS")
    tex.noise_scale = noise_scale
    tex.noise_depth = 4
    dsp = ob.modifiers.new("dsp", "DISPLACE")
    dsp.texture = tex
    dsp.strength = displace
    dsp.mid_level = 0.5
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def build_hood(drop=0.0):
    """A hood is a cone of cloth over a head. We make a sphere, cut the face away, and pull the
    front edge forward into a brow, which is what actually reads as a hood rather than a helmet."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=0.46)
    for v in bm.verts:
        v.co.x *= 0.96
        v.co.y *= 1.06
        v.co.z *= 1.16
    front = -0.02
    kill = []
    for f in bm.faces:
        c = f.calc_center_median()
        # open the face: everything on the front, between the brow and the chin
        if c.y < front - 0.10 and (-0.30 + drop) < c.z < 0.30:
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    # pull the hood's lower edge out, so it sits on the shoulders instead of floating
    for v in bm.verts:
        if v.co.z < -0.1:
            v.co.x *= 1.12 + (-v.co.z) * 0.5
            v.co.y *= 1.05
    bpy.ops.object.select_all(action="DESELECT")
    return bm


def build_cloak():
    """A cone of cloth from the shoulders to the bottom of frame, with a collar roll at the top."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=0.92, radius2=0.58, depth=1.62)
    for v in bm.verts:
        v.co.z += 0.81
        v.co.y *= 1.18
        # push the back out: a cloak hangs off the back of the shoulders
        if v.co.y > 0:
            v.co.y *= 1.12
    bpy.ops.object.select_all(action="DESELECT")
    return bm


def build_body():
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=24, radius=0.42)
    for v in bm.verts:
        v.co.x *= 1.28
        v.co.z *= 0.86
    bpy.ops.object.select_all(action="DESELECT")
    return bm


def main():
    sc = reset()

    cloak_mat = fabric("cloak")
    hood_mat = fabric("hood", base=(0.013, 0.015, 0.02, 1), sheen=0.7, bump=0.45)
    void = fabric("void", base=(0.001, 0.001, 0.002, 1), sheen=0.0, rough=1.0, bump=0.0)

    body = cloth_object("body", build_body(), cloak_mat, subdiv=1, displace=0.01)
    body.location = (0, 0, 1.15)

    cloak = cloth_object("cloak", build_cloak(), cloak_mat, subdiv=2, displace=0.035)
    cloak.location = (0, 0, 0.0)

    hood = cloth_object("hood", build_hood(P["hood_drop"]), hood_mat, subdiv=2, displace=0.022)
    hood.location = (0, 0.02, 1.62)

    # the face: a black form the light cannot find
    fv = bpy.data.meshes.new("face")
    b = bmesh.new()
    bmesh.ops.create_uvsphere(b, u_segments=24, v_segments=16, radius=0.265)
    b.to_mesh(fv)
    b.free()
    face = bpy.data.objects.new("face", fv)
    sc.collection.objects.link(face)
    face.data.materials.append(void)
    face.location = (0, 0.06, 1.60)
    for p in face.data.polygons:
        p.use_smooth = True

    # eyes
    eye_mat = bpy.data.materials.new("eye")
    eye_mat.use_nodes = True
    nt = eye_mat.node_tree
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.52, 0.30, 1)
    em.inputs["Strength"].default_value = P["eye"]
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    for i, x in enumerate((-0.105, 0.105)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.034, location=(x, -0.335, 1.610 + i * 0.004))
        e = bpy.context.object
        e.data.materials.append(eye_mat)
        bpy.ops.object.shade_smooth()

    # ---- light: a cold moon behind his right shoulder, a warm street below his left
    def area(loc, rot, power, color, size=3.0):
        d = bpy.data.lights.new("L", "AREA")
        d.energy = power
        d.color = color
        d.size = size
        o = bpy.data.objects.new("L", d)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = rot
        return o

    area((3.4, 3.0, 3.4), (math.radians(-52), math.radians(38), math.radians(28)),
         P["key"], (0.62, 0.76, 1.0), 4.0)
    area((-2.2, -1.4, 0.15), (math.radians(-108), math.radians(-30), 0),
         P["fill"], (1.0, 0.55, 0.34), 2.2)

    # ---- fog: a volume so the lower half of him goes soft, like the site
    fm = bpy.data.materials.new("fog")
    fm.use_nodes = True
    nt = fm.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = P["fog"]
    vol.inputs["Anisotropy"].default_value = 0.45
    vol.inputs["Color"].default_value = (0.55, 0.66, 0.78, 1)
    nt.links.new(vol.outputs["Volume"], nt.nodes["Material Output"].inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=14, location=(0, 0, 2.0))
    fogbox = bpy.context.object
    fogbox.data.materials.append(fm)

    # ---- camera: long lens, he is close to frame edge on the left in the site, so bias him right
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 100
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (0, -9.2, 1.42)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.camera = cam

    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.007, 0.012, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.world = world

    sc.render.filepath = os.path.join(OUT, f"watcher-{P['tag']}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {sc.render.filepath} in {time.time()-t:.1f}s")


if __name__ == "__main__":
    main()
