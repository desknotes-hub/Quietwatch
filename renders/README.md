# Watcher renders

`tools/rogue3d.py` builds the figure in Blender (bpy, Cycles, CPU) and renders it here.

    LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
      /home/agent/.venv-3d/bin/python tools/rogue3d.py v3

One render is 60-100s at 760x980, 64 samples, denoised. `P` at the top of the script holds the dials:
hood drop, fog density, key and fill power, eye emission.

Runs on bpy 5.3.1 from PyPI. Blender's binary needs libSM and libX11, which this box does not have and
there is no root to install, so the .deb files are unpacked to /home/agent/3dlibs and that path is put
on LD_LIBRARY_PATH. Nothing outside /home/agent is touched.

v1, v2: geometry and lighting proof. The modelling is still crude: a cone for a cloak, a dome for a
hood, no shoulders or arms. The medium works; the model is the work.
