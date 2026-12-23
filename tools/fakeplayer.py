#!/usr/bin/env python3
"""A media player for the tests that plays nothing: it only says on the session bus (MPRIS) that it plays a song.
No sound, no window.

    python3 tools/fakeplayer.py NAME        then lines on stdin:  play TITLE | pause | stop | quit

It owns org.mpris.MediaPlayer2.NAME and sends PropertiesChanged like a real player (metadata, then the status)."""
import sys
from gi.repository import Gio, GLib

XML = '''<node>
<interface name="org.mpris.MediaPlayer2"><property name="Identity" type="s" access="read"/></interface>
<interface name="org.mpris.MediaPlayer2.Player">
  <method name="Play"/><method name="Pause"/><method name="Next"/><method name="Previous"/>
  <property name="PlaybackStatus" type="s" access="read"/><property name="Metadata" type="a{sv}" access="read"/>
</interface></node>'''
PATH, PLAYER = '/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player'


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'alicetest'
    state = {'status': 'Stopped', 'title': '', 'n': 0}
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    info = Gio.DBusNodeInfo.new_for_xml(XML)

    def meta():
        return GLib.Variant('a{sv}', {'mpris:trackid': GLib.Variant('o', f'/alice/test/track{state["n"]}'),
                                      'xesam:title': GLib.Variant('s', state['title']),
                                      'xesam:artist': GLib.Variant('as', [state['title'] + ' (artist)'] if state['title'] else [])})

    def get(_c, _s, _p, iface, prop):
        if iface == PLAYER:
            return GLib.Variant('s', state['status']) if prop == 'PlaybackStatus' else meta()
        return GLib.Variant('s', 'Alice test player')

    def call(_c, _s, _p, _i, method, _a, inv):       # (told by her: parts/control.py)
        inv.return_value(None)
        if method in ('Next', 'Previous'):
            state['title'], state['n'] = f'{method} song', state['n'] + 1
            changed(Metadata=meta())
        else:
            state['status'] = 'Playing' if method == 'Play' else 'Paused'
            changed(PlaybackStatus=GLib.Variant('s', state['status']))
        print('told', method, flush=True)
    for i in info.interfaces:
        bus.register_object(PATH, i, call, get, None)
    Gio.bus_own_name_on_connection(bus, 'org.mpris.MediaPlayer2.' + name, Gio.BusNameOwnerFlags.NONE, None, None)

    def changed(**props):
        bus.emit_signal(None, PATH, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                        GLib.Variant('(sa{sv}as)', (PLAYER, props, [])))

    def line(src, _cond):
        text = src.readline()
        if not text:
            loop.quit(); return False
        cmd, _, arg = text.strip().partition(' ')
        if cmd == 'play':
            if arg and arg != state['title']:
                state['title'], state['n'] = arg, state['n'] + 1
                changed(Metadata=meta())
            if state['status'] != 'Playing':
                state['status'] = 'Playing'
                changed(PlaybackStatus=GLib.Variant('s', 'Playing'))
        elif cmd in ('pause', 'stop'):
            state['status'] = 'Paused' if cmd == 'pause' else 'Stopped'
            changed(PlaybackStatus=GLib.Variant('s', state['status']))
        elif cmd == 'quit':
            loop.quit(); return False
        print('ok', flush=True)
        return True
    GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, line)
    print('ready', flush=True)
    loop.run()


if __name__ == '__main__':
    main()
