#!/usr/bin/env python3
"""Entry point. Sets up the process environment, then starts the GTK host (app/alice/host.py).

- gtk4-layer-shell must be loaded before libwayland-client, so we re-exec with LD_PRELOAD.
- render.gpu = "igpu" hides the NVIDIA driver from EGL/GLX/Vulkan so the overlay renders on the
  Intel iGPU and the RTX stays suspended for AI work.
Start her with ./alice (a systemd user unit), not from a terminal."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LIB = '/usr/lib/libgtk4-layer-shell.so'
IGPU_ENV = {
    '__EGL_VENDOR_LIBRARY_FILENAMES': '/usr/share/glvnd/egl_vendor.d/50_mesa.json',
    '__GLX_VENDOR_LIBRARY_NAME': 'mesa',
    'VK_DRIVER_FILES': '/usr/share/vulkan/icd.d/intel_icd.json',
}

if os.environ.get('ALICE_REEXEC') != '1':
    from alice import settings
    s, _ = settings.load()
    env = dict(os.environ, ALICE_REEXEC='1')
    env['LD_PRELOAD'] = (LIB + ' ' + env.get('LD_PRELOAD', '')).strip()
    if s['render']['gpu'] == 'igpu':
        for k, v in IGPU_ENV.items():
            env.setdefault(k, v)
    os.execve(sys.executable, [sys.executable] + sys.argv, env)

# Never catch SIGUSR1 (or other signals WebKit uses): its JavaScript engine pauses threads with SIGUSR1
# for garbage collection, and a handler of ours deadlocks the app (see host.own_control).
if os.environ.get('ALICE_PTRACE') == '1':     # debugging a hang: `gdb -p <pid> -batch -ex "thread apply all bt"`
    import ctypes
    ctypes.CDLL(None).prctl(0x59616d61, ctypes.c_ulong(-1), 0, 0, 0)   # PR_SET_PTRACER, PR_SET_PTRACER_ANY
from alice.host import main  # noqa: E402
main()
