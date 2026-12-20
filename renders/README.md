# Renders

Frames are not tracked. The two images the site actually loads are in `assets/` (`lamp2.webp`, `city.webp`);
everything this folder holds is an intermediate and is gitignored. Re-render when the geometry changes.

Blender comes from bpy on PyPI and its binary needs libSM and libX11, which this box does not have and there is
no root to install, so the .deb files are unpacked under `/home/agent/3dlibs`. Nothing outside `/home/agent` is
touched.

```
LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
  /home/agent/.venv-3d/bin/python tools/lamppost.py
```

- `tools/lamppost.py` renders the lamp post (`lamp2.webp` came from it). The dials are the `P` dict at the top:
  pole height, arm reach, bulb emission, fog.
- `tools/city3d.py` renders the night city backdrop behind the sheet.
- `tools/make_city.py`, `tools/make_night.py` build the cheap SVG and webp versions used before the 3D pass.

The figure scripts (`rogue3d*.py`, `make_rogue.py`) are retired. The character was dropped on 2026-12-20; the
lamp is the only object on the page. They are left in `tools/` because nothing else broke, not as a plan.
