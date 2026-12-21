#!/usr/bin/env python3
"""Render animation clips on VRM models into PNG contact sheets (one per model), to check poses by eye.

    python3 tools/clipsheet.py job.json [out_dir]

job.json: {"models": [{"label", "url"}], "clips": [{"label", "url", "from"?, "to"?, "n"?, "times"?}],
           "cell": [w, h], "yaw": radians, "spring": bool, "out": "name"}
With "video": {"fps", "seconds"} it writes a film instead (NAME.mp4, needs ffmpeg): a row per clip, playing side by side with
their travel, and floor marks every 10 cm (a clip may have "yaw", "x" and "marks": [[seconds, text, highlight], ...]).
Paths in `url` may be plain file paths (relative to the repo root) or file:// URLs.

Runs app/web/sheet.html in WebKitGTK on a small layer surface on the BOTTOM layer (under your windows,
no input, no keyboard), so it doesn't take focus. Uses the Intel iGPU like the app."""
import base64, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = '/usr/lib/libgtk4-layer-shell.so'
if os.environ.get('CLIPSHEET_REEXEC') != '1':
    env = dict(os.environ, CLIPSHEET_REEXEC='1', LD_PRELOAD=(LIB + ' ' + os.environ.get('LD_PRELOAD', '')).strip(),
               __EGL_VENDOR_LIBRARY_FILENAMES='/usr/share/glvnd/egl_vendor.d/50_mesa.json',
               __GLX_VENDOR_LIBRARY_NAME='mesa', VK_DRIVER_FILES='/usr/share/vulkan/icd.d/intel_icd.json')
    os.execve(sys.executable, [sys.executable] + sys.argv, env)

import urllib.parse  # noqa: E402
import gi  # noqa: E402
gi.require_version('Gtk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gio, Gtk, GLib, Gtk4LayerShell as LS, WebKit  # noqa: E402
import cairo  # noqa: E402


def as_url(u):
    if u.startswith('file://'):
        return u
    p = u if os.path.isabs(u) else os.path.join(ROOT, u)
    return 'file://' + urllib.parse.quote(os.path.abspath(p))


def main():
    job = json.load(open(sys.argv[1]))
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'spike', 'results', 'sheets')
    os.makedirs(out, exist_ok=True)
    for m in job['models']:
        m['url'] = as_url(m['url'])
    for c in job['clips']:
        c['url'] = as_url(c['url'])
    app = Gtk.Application(application_id='dev.alice.clipsheet', flags=Gio.ApplicationFlags.NON_UNIQUE)      # (several at once)
    status = {'code': 1}

    def activate(a):
        win = Gtk.ApplicationWindow(application=a, decorated=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'alice-clipsheet')
        LS.set_layer(win, LS.Layer.BOTTOM)
        LS.set_anchor(win, LS.Edge.TOP, True)
        LS.set_anchor(win, LS.Edge.LEFT, True)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        win.set_default_size(*job.get('cell', [160, 220]))
        ucm = WebKit.UserContentManager()
        ucm.register_script_message_handler('alice', None)

        def on_msg(_u, value):
            msg = json.loads(value.to_string())
            if msg['type'] == 'png':
                path = os.path.join(out, msg['name'].replace('/', '_') + '.png')
                with open(path, 'wb') as f:
                    f.write(base64.b64decode(msg['data'].split(',', 1)[1]))
                print(path, flush=True)
            elif msg['type'] == 'frame':
                if 'ff' not in status:
                    path = os.path.join(out, job.get('out', 'film') + '.mp4')
                    print(path, flush=True)
                    status['ff'] = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', str(job['video']['fps']),
                                                     '-i', '-', '-c:v', 'libx264', '-crf', '19', '-pix_fmt', 'yuv420p', '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', path], stdin=subprocess.PIPE)
                status['ff'].stdin.write(base64.b64decode(msg['data'].split(',', 1)[1]))
            elif msg['type'] == 'error':
                print('page error:', msg['msg'], file=sys.stderr, flush=True)
            elif msg['type'] == 'done':
                status['code'] = 0
                if 'ff' in status:
                    status['ff'].stdin.close(); status['code'] = status['ff'].wait()
                a.quit()
        ucm.connect('script-message-received::alice', on_msg)
        web = WebKit.WebView(user_content_manager=ucm)
        s = web.get_settings()
        s.set_allow_file_access_from_file_urls(True)
        s.set_enable_webgl(True)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        win.set_child(web)
        win.connect('map', lambda w: w.get_surface().set_input_region(cairo.Region()))
        web.load_uri('file://' + os.path.join(ROOT, 'app', 'web', 'sheet.html') + '?' +
                     urllib.parse.urlencode({'job': json.dumps(job)}))
        win.present()
        GLib.timeout_add_seconds(int(job.get('timeout', 180)), lambda: (print('timeout', file=sys.stderr), a.quit()))
    app.connect('activate', activate)
    app.run([])
    sys.exit(status['code'])


if __name__ == '__main__':
    main()
