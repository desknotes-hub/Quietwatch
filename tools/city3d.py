#!/usr/bin/env python3
"""A night city in Blender: boxes, windows, fog, moon.

Nothing organic, so nothing to get wrong: the whole image is instanced blocks with a procedural
window shader, a volumetric haze, and a low moon. Renders as a wide panorama so it can be used
as a still backdrop exactly like city.webp is now.

    RES=960,300 SAMPLES=32 LD_LIBRARY_PATH=... python tools/city3d.py c1
    RES=3600,1200 SAMPLES=96 ... python tools/city3d.py city2
"""
import math
import os
import random
import sys
import time

import bpy
import bmesh
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "renders")
os.makedirs(OUT, exist_ok=True)

TAG = sys.argv[1] if len(sys.argv) > 1 else "c1"
RES = tuple(int(x) for x in os.environ.get("RES", "3600,1200").split(","))
SAMPLES = int(os.environ.get("SAMPLES", 96))
SEED = int(os.environ.get("SEED", 7))
FOG = float(os.environ.get("FOG", 0.0085))


def window_mat(name, tint=(1.0, 0.74, 0.48), density=0.42):
    """Dark facade with a grid of windows, some lit. All in object space, so it scales per block."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = nt.nodes["Material Output"]

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    # window grid: 3.4m wide, 3.6m tall in object units, scaled by object
    def fract(axis, scale):
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = scale
        fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"
        nt.links.new(sep.outputs[axis], mul.inputs[0])
        nt.links.new(mul.outputs[0], fr.inputs[0])
        return fr

    u, v = fract("X", 0.42), fract("Z", 0.34)

    def band(fr, lo, hi):
        a = nt.nodes.new("ShaderNodeMath"); a.operation = "GREATER_THAN"; a.inputs[1].default_value = lo
        b = nt.nodes.new("ShaderNodeMath"); b.operation = "LESS_THAN"; b.inputs[1].default_value = hi
        nt.links.new(fr.outputs[0], a.inputs[0]); nt.links.new(fr.outputs[0], b.inputs[0])
        m2 = nt.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
        nt.links.new(a.outputs[0], m2.inputs[0]); nt.links.new(b.outputs[0], m2.inputs[1])
        return m2

    win = nt.nodes.new("ShaderNodeMath"); win.operation = "MULTIPLY"
    nt.links.new(band(u, 0.22, 0.80).outputs[0], win.inputs[0])
    nt.links.new(band(v, 0.26, 0.74).outputs[0], win.inputs[1])

    # which windows are lit: a hash of the cell index
    cellx = nt.nodes.new("ShaderNodeMath"); cellx.operation = "FLOOR"
    mulx = nt.nodes.new("ShaderNodeMath"); mulx.operation = "MULTIPLY"; mulx.inputs[1].default_value = 0.42
    nt.links.new(sep.outputs["X"], mulx.inputs[0]); nt.links.new(mulx.outputs[0], cellx.inputs[0])
    cellz = nt.nodes.new("ShaderNodeMath"); cellz.operation = "FLOOR"
    mulz = nt.nodes.new("ShaderNodeMath"); mulz.operation = "MULTIPLY"; mulz.inputs[1].default_value = 0.34
    nt.links.new(sep.outputs["Z"], mulz.inputs[0]); nt.links.new(mulz.outputs[0], cellz.inputs[0])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(cellx.outputs[0], comb.inputs["X"])
    nt.links.new(cellz.outputs[0], comb.inputs["Y"])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(comb.outputs[0], wn.inputs["Vector"])

    lit = nt.nodes.new("ShaderNodeMath"); lit.operation = "GREATER_THAN"
    lit.inputs[1].default_value = 1.0 - density
    nt.links.new(wn.outputs["Value"], lit.inputs[0])

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nsep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], nsep.inputs[0])
    nabs = nt.nodes.new("ShaderNodeMath"); nabs.operation = "ABSOLUTE"
    nt.links.new(nsep.outputs["Z"], nabs.inputs[0])
    wallf = nt.nodes.new("ShaderNodeMath"); wallf.operation = "LESS_THAN"; wallf.inputs[1].default_value = 0.5
    nt.links.new(nabs.outputs[0], wallf.inputs[0])

    wm = nt.nodes.new("ShaderNodeMath"); wm.operation = "MULTIPLY"
    nt.links.new(win.outputs[0], wm.inputs[0]); nt.links.new(wallf.outputs[0], wm.inputs[1])

    litw = nt.nodes.new("ShaderNodeMath"); litw.operation = "MULTIPLY"
    nt.links.new(wm.outputs[0], litw.inputs[0]); nt.links.new(lit.outputs[0], litw.inputs[1])

    # some windows are cold, most are warm
    cool = nt.nodes.new("ShaderNodeMath"); cool.operation = "GREATER_THAN"; cool.inputs[1].default_value = 0.86
    nt.links.new(wn.outputs["Value"], cool.inputs[0])
    warm_rgb = nt.nodes.new("ShaderNodeRGB"); warm_rgb.outputs[0].default_value = (*tint, 1)
    cool_rgb = nt.nodes.new("ShaderNodeRGB"); cool_rgb.outputs[0].default_value = (0.62, 0.78, 1.0, 1)
    pick = nt.nodes.new("ShaderNodeMix"); pick.data_type = "RGBA"
    nt.links.new(cool.outputs[0], pick.inputs[0])
    nt.links.new(warm_rgb.outputs[0], pick.inputs[6])
    nt.links.new(cool_rgb.outputs[0], pick.inputs[7])

    emit = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(pick.outputs[2], emit.inputs["Color"])
    strength = nt.nodes.new("ShaderNodeMath"); strength.operation = "MULTIPLY"; strength.inputs[1].default_value = 2.1
    nt.links.new(litw.outputs[0], strength.inputs[0])
    nt.links.new(strength.outputs[0], emit.inputs["Strength"])

    wall = nt.nodes.new("ShaderNodeBsdfPrincipled")
    wall.inputs["Base Color"].default_value = (0.012, 0.016, 0.022, 1)
    wall.inputs["Roughness"].default_value = 0.9
    if "Specular IOR Level" in wall.inputs:
        wall.inputs["Specular IOR Level"].default_value = 0.15

    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(wall.outputs[0], add.inputs[0])
    nt.links.new(emit.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return m


def main():
    random.seed(SEED)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.view_settings.view_transform = "Filmic"
    sc.view_settings.look = "High Contrast"

    mats = [
        window_mat("fac_a", (1.0, 0.72, 0.44), 0.20),
        window_mat("fac_b", (1.0, 0.80, 0.58), 0.10),
        window_mat("fac_c", (0.92, 0.66, 0.42), 0.30),
        window_mat("fac_d", (1.0, 0.76, 0.50), 0.045),
        window_mat("fac_e", (0.66, 0.82, 1.0), 0.16),
        window_mat("fac_f", (1.0, 0.70, 0.40), 0.42),
    ]

    def block(x, y, w, d, h, mat):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= w
            v.co.y *= d
            v.co.z *= h
        ob = bpy.data.objects.new("b", bpy.data.meshes.new("b"))
        bm.to_mesh(ob.data)
        bm.free()
        sc.collection.objects.link(ob)
        ob.location = (x, y, h * 0.5)
        ob.data.materials.append(mat)
        return ob

    # three depth bands. far ones are many and cheap, near ones are sparse and tall
    bands = [
        dict(y=(150, 300), count=130, h=(24, 96), w=(10, 30), tint=0),
        dict(y=(70, 150), count=80, h=(18, 70), w=(9, 24), tint=1),
        dict(y=(18, 70), count=40, h=(10, 46), w=(10, 28), tint=2),
    ]
    for b in bands:
        for _ in range(b["count"]):
            x = random.uniform(-260, 260)
            y = random.uniform(*b["y"])
            w = random.uniform(*b["w"])
            h = random.uniform(*b["h"]) * (1.0 if abs(x) < 120 else 0.8)
            mat = mats[b["tint"]] if random.random() < 0.6 else random.choice(mats)
            block(x, y, w, random.uniform(*b["w"]) * 0.8, h, mat)

    # landmarks: fewer, taller, lit harder, so the eye has somewhere to land
    for lx in (-196, -128, -54, 38, 118, 188, 246):
        h = random.uniform(86, 132)
        block(lx + random.uniform(-12, 12), random.uniform(150, 230),
              random.uniform(16, 26), random.uniform(14, 22), h, mats[5])

    # ground
    bpy.ops.mesh.primitive_plane_add(size=900, location=(0, 90, 0))
    g = bpy.context.object
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.008, 0.010, 0.014, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.75
    g.data.materials.append(gm)

    # the moon
    bpy.ops.mesh.primitive_uv_sphere_add(radius=13, location=(104, 320, 148))
    moon = bpy.context.object
    mm = bpy.data.materials.new("moon")
    mm.use_nodes = True
    nt = mm.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.86, 0.92, 1.0, 1)
    em.inputs["Strength"].default_value = 9.0
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    moon.data.materials.append(mm)
    bpy.ops.object.shade_smooth()

    light = bpy.data.lights.new("moon", "AREA")
    light.energy = 160000
    light.size = 320
    light.color = (0.55, 0.70, 1.0)
    lo = bpy.data.objects.new("moon", light)
    sc.collection.objects.link(lo)
    lo.location = (120, 470, 180)
    lo.rotation_euler = (Vector((0, 60, 0)) - Vector(lo.location)).to_track_quat("-Z", "Y").to_euler()

    # haze
    fm = bpy.data.materials.new("haze")
    fm.use_nodes = True
    fnt = fm.node_tree
    keep = next(n for n in fnt.nodes if n.type == "OUTPUT_MATERIAL").name
    for n in list(fnt.nodes):
        if n.name != keep:
            fnt.nodes.remove(n)
    out = fnt.nodes[keep]
    vol = fnt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = FOG
    vol.inputs["Anisotropy"].default_value = 0.35
    vol.inputs["Color"].default_value = (0.70, 0.79, 0.92, 1)
    fnt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 200, 130))
    fog = bpy.context.object
    fog.scale = (900, 600, 260)
    fog.data.materials.append(fm)

    sun = bpy.data.lights.new("sky", "SUN")
    sun.energy = 0.45
    sun.angle = math.radians(20)
    sun.color = (0.55, 0.68, 0.95)
    so = bpy.data.objects.new("sky", sun)
    sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(58), 0, math.radians(-28))

    # a low mist so the feet of the towers go soft
    m2 = bpy.data.materials.new("mist")
    m2.use_nodes = True
    nt2 = m2.node_tree
    keep2 = next(n for n in nt2.nodes if n.type == "OUTPUT_MATERIAL").name
    for n in list(nt2.nodes):
        if n.name != keep2:
            nt2.nodes.remove(n)
    out2 = nt2.nodes[keep2]
    v2 = nt2.nodes.new("ShaderNodeVolumePrincipled")
    v2.inputs["Density"].default_value = 0.030
    v2.inputs["Anisotropy"].default_value = 0.2
    v2.inputs["Color"].default_value = (0.72, 0.80, 0.92, 1)
    nt2.links.new(v2.outputs["Volume"], out2.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 180, 13))
    mist = bpy.context.object
    mist.scale = (900, 520, 26)
    mist.data.materials.append(m2)

    # camera: long lens, high up, looking down the street
    cd = bpy.data.cameras.new("cam")
    cd.lens = 40
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    cam.location = (0, -330, 58)
    cam.rotation_euler = (math.radians(89.4), 0, 0)
    sc.camera = cam

    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    wnt = world.node_tree
    bg = wnt.nodes["Background"]
    tcw = wnt.nodes.new("ShaderNodeTexCoord")
    sepw = wnt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = wnt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.44
    ramp.color_ramp.elements[0].color = (0.085, 0.105, 0.140, 1)
    ramp.color_ramp.elements[1].position = 0.70
    ramp.color_ramp.elements[1].color = (0.012, 0.018, 0.030, 1)
    wnt.links.new(tcw.outputs["Generated"], sepw.inputs[0])
    wnt.links.new(sepw.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs[0])
    bg.inputs[1].default_value = 1.0
    sc.world = world

    # a faint bloom so the lit windows carry
    comp = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    sc.compositing_node_group = comp
    comp.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = comp.nodes.new("CompositorNodeRLayers")
    gl = comp.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Fog Glow"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 1.4
    gl.inputs["Size"].default_value = 0.55
    gl.inputs["Strength"].default_value = 0.28
    try:
        sink = comp.nodes.new("CompositorNodeComposite").inputs["Image"]
    except RuntimeError:
        sink = comp.nodes.new("NodeGroupOutput").inputs[0]
    comp.links.new(rl.outputs["Image"], gl.inputs["Image"])
    comp.links.new(gl.outputs["Image"], sink)

    sc.render.filepath = os.path.join(OUT, f"city-{TAG}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {sc.render.filepath} in {time.time()-t:.1f}s")


if __name__ == "__main__":
    main()
