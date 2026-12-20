#!/usr/bin/env python3
"""A lamp post for the left column.

The site is a night street and the left column had nothing standing in it. This is one object, mostly
silhouette: a slim post, a curved arm, a small head with a weak warm bulb. Rendered with film
transparency so it can sit over the city image as a foreground element.

Kept deliberately crude and dark: at 60-70% page height and against a black background, only the edge
reads, which is the same trick that made the old figure work.
"""
import math
import os
import sys
import time

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "renders")
os.makedirs(OUT, exist_ok=True)

W, H = 900, 1800
SAMPLES = 48
TAG = os.environ.get("TAG", "lamp1")


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, color, rough=0.6, metal=0.0, emit=None, power=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = power
    return m


def cylinder(name, radius, depth, loc, rot=(0, 0, 0), segs=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=segs, radius=radius, depth=depth, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = rot
    return ob


def main():
    reset()
    iron = mat("iron", (0.012, 0.014, 0.018), rough=0.55, metal=0.7)
    darker = mat("darker", (0.006, 0.007, 0.009), rough=0.7, metal=0.4)
    glass = mat("glass", (0.02, 0.02, 0.022), rough=0.25, emit=(1.0, 0.74, 0.44), power=9.0)

    # the post: base, shaft, collar
    cylinder("base", 0.30, 0.22, (0, 0, 0.11), segs=32).data.materials.append(darker)
    shaft = cylinder("shaft", 0.085, 6.4, (0, 0, 3.3), segs=28)
    shaft.data.materials.append(iron)
    for z in (1.1, 2.6, 4.1):
        cylinder("collar%.0f" % (z * 10), 0.105, 0.07, (0, 0, z), segs=24).data.materials.append(darker)

    # the arm: a quarter bend made of short segments, sweeping out and up
    pts = []
    for i in range(13):
        t = i / 12.0
        a = t * math.pi * 0.62
        r = 1.5
        pts.append((r * (1 - math.cos(a)), 0, 6.4 + r * math.sin(a) * 0.55))
    for i in range(len(pts) - 1):
        (x1, _, z1), (x2, _, z2) = pts[i], pts[i + 1]
        dx, dz = x2 - x1, z2 - z1
        length = math.hypot(dx, dz)
        seg = cylinder("arm%d" % i, 0.062, length, ((x1 + x2) / 2, 0, (z1 + z2) / 2), segs=14)
        seg.rotation_euler = (0, math.atan2(dx, dz), 0)
        seg.data.materials.append(iron)

    # the head: a shallow cone with a glass underside, hanging from the end of the arm
    tipx, tipz = pts[-1][0], pts[-1][2]
    bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=0.46, radius2=0.14, depth=0.30,
                                    location=(tipx, 0, tipz - 0.16))
    head = bpy.context.object
    head.data.materials.append(darker)
    cyl = cylinder("bulb", 0.30, 0.03, (tipx, 0, tipz - 0.33), segs=28)
    cyl.data.materials.append(glass)

    # a faint spill from the bulb, so the metal above it catches something
    bpy.ops.object.light_add(type="POINT", location=(tipx, 0, tipz - 0.42))
    bulb_light = bpy.context.object
    bulb_light.data.energy = 26.0
    bulb_light.data.color = (1.0, 0.78, 0.5)
    bulb_light.data.shadow_soft_size = 0.35

    # a cold rim from behind left, the only thing that will describe the silhouette
    bpy.ops.object.light_add(type="AREA", location=(-4.2, 3.0, 5.4))
    rim = bpy.context.object
    rim.data.energy = 900
    rim.data.size = 5.0
    rim.data.color = (0.55, 0.72, 1.0)
    rim.rotation_euler = (math.radians(62), 0, math.radians(-128))

    # nearly no sky: the object should be a hole with an edge
    world = bpy.data.worlds.new("W")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.010, 0.014, 0.020, 1)
    bg.inputs[1].default_value = 0.35

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Filmic"
    sc.view_settings.look = "Medium High Contrast"
    sc.view_settings.exposure = -0.2

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.7, 0, 5.0))
    target = bpy.context.object
    bpy.ops.object.camera_add(location=(-2.0, -15.0, 5.2))
    cam = bpy.context.object
    cam.data.lens = int(os.environ.get("LENS", "52"))
    con = cam.constraints.new(type="TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    sc.camera = cam

    sc.render.filepath = os.path.join(OUT, "lamp-%s.png" % TAG)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("rendered", sc.render.filepath, "in %.0fs" % (time.time() - t))


if __name__ == "__main__":
    main()
