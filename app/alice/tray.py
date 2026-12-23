"""Tray icon: a StatusNotifierItem with a com.canonical.dbusmenu menu, on Gio's D-Bus API.
GTK4 has no tray API; Noctalia's bar is a StatusNotifierWatcher host.

Tray(actions) where actions has: toggle_visible(), toggle_pause(), reset(), open_settings(),
reload_settings(), quit(), do(activity), fly_clips() -> [(label, available)], fly_clip (the picked
label), pick_fly(label), state_clips(state) / pick_clip(state, label, do) for the other clip menus, and the
properties visible / paused for the labels."""
import math, os
import cairo
from gi.repository import Gio, GLib

SNI_XML = '''<node>
<interface name="org.kde.StatusNotifierItem">
  <property name="Category" type="s" access="read"/>
  <property name="Id" type="s" access="read"/>
  <property name="Title" type="s" access="read"/>
  <property name="Status" type="s" access="read"/>
  <property name="WindowId" type="i" access="read"/>
  <property name="IconName" type="s" access="read"/>
  <property name="IconPixmap" type="a(iiay)" access="read"/>
  <property name="OverlayIconName" type="s" access="read"/>
  <property name="AttentionIconName" type="s" access="read"/>
  <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
  <property name="ItemIsMenu" type="b" access="read"/>
  <property name="Menu" type="o" access="read"/>
  <method name="ContextMenu"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
  <method name="Activate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
  <method name="SecondaryActivate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
  <method name="Scroll"><arg name="delta" type="i" direction="in"/><arg name="orientation" type="s" direction="in"/></method>
  <signal name="NewTitle"/>
  <signal name="NewIcon"/>
  <signal name="NewToolTip"/>
  <signal name="NewStatus"><arg name="status" type="s"/></signal>
</interface>
</node>'''

MENU_XML = '''<node>
<interface name="com.canonical.dbusmenu">
  <property name="Version" type="u" access="read"/>
  <property name="TextDirection" type="s" access="read"/>
  <property name="Status" type="s" access="read"/>
  <property name="IconThemePath" type="as" access="read"/>
  <method name="GetLayout">
    <arg type="i" name="parentId" direction="in"/><arg type="i" name="recursionDepth" direction="in"/>
    <arg type="as" name="propertyNames" direction="in"/>
    <arg type="u" name="revision" direction="out"/><arg type="(ia{sv}av)" name="layout" direction="out"/>
  </method>
  <method name="GetGroupProperties">
    <arg type="ai" name="ids" direction="in"/><arg type="as" name="propertyNames" direction="in"/>
    <arg type="a(ia{sv})" name="properties" direction="out"/>
  </method>
  <method name="GetProperty">
    <arg type="i" name="id" direction="in"/><arg type="s" name="name" direction="in"/><arg type="v" name="value" direction="out"/>
  </method>
  <method name="Event">
    <arg type="i" name="id" direction="in"/><arg type="s" name="eventId" direction="in"/>
    <arg type="v" name="data" direction="in"/><arg type="u" name="timestamp" direction="in"/>
  </method>
  <method name="EventGroup"><arg type="a(isvu)" name="events" direction="in"/><arg type="ai" name="idErrors" direction="out"/></method>
  <method name="AboutToShow"><arg type="i" name="id" direction="in"/><arg type="b" name="needUpdate" direction="out"/></method>
  <method name="AboutToShowGroup">
    <arg type="ai" name="ids" direction="in"/><arg type="ai" name="updatesNeeded" direction="out"/><arg type="ai" name="idErrors" direction="out"/>
  </method>
  <signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})" name="updatedProps"/><arg type="a(ias)" name="removedProps"/></signal>
  <signal name="LayoutUpdated"><arg type="u" name="revision"/><arg type="i" name="parent"/></signal>
  <signal name="ItemActivationRequested"><arg type="i" name="id"/><arg type="u" name="timestamp"/></signal>
</interface>
</node>'''

WATCHER = 'org.kde.StatusNotifierWatcher'


def icon_pixmaps():
    """Draw the icon (a little face) at a few sizes as SNI ARGB32, network byte order."""
    out = []
    for n in (22, 32, 48):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, n, n)
        cr = cairo.Context(surf)
        cr.scale(n / 32, n / 32)
        cr.arc(16, 17, 13, 0, 2 * math.pi)                  # face
        cr.set_source_rgb(1.0, 0.86, 0.8); cr.fill_preserve()
        cr.set_source_rgb(0.35, 0.2, 0.25); cr.set_line_width(1.6); cr.stroke()
        cr.move_to(3.5, 16); cr.curve_to(4, 3, 28, 3, 28.5, 16)  # hair
        cr.curve_to(24, 9, 14, 8, 11, 13); cr.curve_to(9, 10, 6, 11, 3.5, 16)
        cr.set_source_rgb(0.93, 0.45, 0.62); cr.fill()
        for ex in (11.5, 20.5):                             # eyes
            cr.arc(ex, 18.5, 1.9, 0, 2 * math.pi)
        cr.set_source_rgb(0.25, 0.15, 0.3); cr.fill()
        cr.arc(16, 22, 3, 0.2 * math.pi, 0.8 * math.pi)     # smile
        cr.set_line_width(1.2); cr.stroke()
        surf.flush()
        data, stride = bytes(surf.get_data()), surf.get_stride()
        argb = bytearray(n * n * 4)
        for y in range(n):
            for x in range(n):
                i = y * stride + x * 4
                b, g, r, a = data[i], data[i + 1], data[i + 2], data[i + 3]   # cairo: premultiplied, little-endian
                if a:
                    r, g, b = min(255, r * 255 // a), min(255, g * 255 // a), min(255, b * 255 // a)
                j = (y * n + x) * 4
                argb[j:j + 4] = bytes((a, r, g, b))
        out.append((n, n, bytes(argb)))
    return out


def pixmaps_variant(pixmaps):
    """a(iiay), the bytes in one piece: GLib.Variant('a(iiay)', ...) boxes every byte, 0.2 s each time the bar asks."""
    ay = lambda b: GLib.Variant.new_from_bytes(GLib.VariantType.new('ay'), GLib.Bytes.new(b), True)
    return GLib.Variant.new_array(GLib.VariantType.new('(iiay)'), [
        GLib.Variant.new_tuple(GLib.Variant('i', w), GLib.Variant('i', h), ay(b)) for w, h, b in pixmaps])


# "Do" submenu: ask her to do something now (also used by tools/movetest.py)
DO = [(20, 'Walk around', 'stroll'), (21, 'Look around', 'gesture'), (22, 'Sit down', 'sit'), (23, 'Sleep', 'sleep'),
      (24, 'Wake up', 'wake'), (25, 'Jump to another window', 'jump'), (26, 'Climb a window', 'climb'),
      (37, 'Climb down', 'climbdown'), (38, 'Hold my hand', 'holdhand'),
      (27, 'Hang from the edge', 'hang'), (28, 'Fly around', 'fly'), (29, 'Go to my window', 'visit'),
      (30, 'Wave', 'greet'), (31, 'Do something cute', 'emote'), (32, 'Lean on a window edge', 'lean'),
      (33, 'Peek from behind an edge', 'peek'), (34, 'Sit on the screen bottom', 'dangle'), (35, 'Lie on a window', 'lie'),
      (36, 'Dance', 'dance')]
DO_IDS = {i: what for i, _l, what in DO}
FLY_BASE = 200          # Do > Fly > clip n: id FLY_BASE + 1 + n; FLY_BASE = "automatic"
MODEL_BASE = 300        # Model > n: id MODEL_BASE + n
CLIMB_BASE = 400        # Do > Climb > clip n: id CLIMB_BASE + 1 + n; CLIMB_BASE = default
# Do > Climb / Climb down: other choices (settings key, value, label), ids from CHOICE_BASE
CHOICE_BASE = 500
CHOICES = [('climb_route', '', 'Route: up a side or the front'), ('climb_route', 'side', 'Route: up a window side (side-on)'),
           ('climb_route', 'front', 'Route: up a window front (back to you)'),
           ('pull_up', '', 'Onto the top: automatic (braced on a window)'), ('pull_up', 'free', 'Onto the top: free-hang climb'),
           ('pull_up', 'braced', 'Onto the top: braced pull-up, crouch, stand'),
           ('climb_down', '', 'Way down: a mix'), ('climb_down', 'clip', 'Way down: climbing-down clip (Mixamo)'),
           ('climb_down', 'slide', 'Way down: slide, braking with her hands'), ('climb_down', 'drop', 'Way down: let go and land')]


# Do > ... submenus that only pick a clip (like Fly): the animation state whose labelled clips they list
# (animations.json; the choice is kept in [clips] of the settings), what she then does to show it, and the menu's
# title. Keyed by the Do entry they replace; the ones with no entry of their own ('+...') go at the end.
# ids: CLIP_BASE + 100 * n (automatic), + 1 + k (clip k), + 99 (the "now" line when it has no id of its own).
CLIP_BASE = 1000
TIMER_BASE = 700        # Timers > a timer of TIMER_MINUTES[n]: TIMER_BASE + n; + 50.. the rest of the Timers menu
TIMER_MINUTES = (1, 5, 10, 15, 25, 60)
CLIP_MENUS = [('stroll', 'walk', 'stroll', 'Walk'), ('sit', 'sit', 'dangle', 'Sit on an edge'), ('hang', 'hang', 'hang', 'Hang from an edge'),
              ('lean', 'lean', 'lean', 'Lean on a window edge'), ('gesture', 'gesture', 'gesture', 'Look around, fidget'),
              ('emote', 'emote', 'emote', 'Do something cute'), ('dance', 'dance', 'dance', 'Dance'),
              ('+idle', 'idle', 'stand', 'Stand idle'), ('+react', 'poke', 'react', 'React to a poke'),
              ('+sitfloor', 'sit_floor', 'sitfloor', 'Sit on the floor'), ('+held', 'held', '', 'Held (drag her to see it)')]


class Tray:
    def __init__(self, actions, log, register=True):
        """register=False: only the menu (the right-click menu on her uses it when the tray icon is off)."""
        self.a = actions
        self.log = log
        self.rev = 1
        self.bus = None
        self.registered = False           # the bar knows her icon
        self.name = f'org.kde.StatusNotifierItem-{os.getpid()}-1'
        self.pixmaps = pixmaps_variant(icon_pixmaps() if register else [])
        if register:
            Gio.bus_get(Gio.BusType.SESSION, None, self._on_bus)

    def menu_model(self, items=None):
        """The same menu as a Gio.MenuModel, for the right-click popover on her (actions: menu.pick(id))."""
        menu, section = Gio.Menu(), Gio.Menu()
        menu.append_section(None, section)
        for it in self.items() if items is None else items:
            p = it[1]
            if p.get('type') == 'separator':
                section = Gio.Menu(); menu.append_section(None, section)
                continue
            label = p.get('label', '')
            if p.get('toggle-state'):
                label = ('● ' if p.get('toggle-type') == 'radio' else '✓ ') + label
            if len(it) > 2:
                section.append_submenu(label, self.menu_model(it[2]))
                continue
            item = Gio.MenuItem.new(label, None)
            if p.get('enabled', True) is not False:
                item.set_action_and_target_value('menu.pick', GLib.Variant('i', it[0]))
            section.append_item(item)
        return menu

    # --- menu model ---
    def items(self):
        a = self.a
        return [
            *([(60, {'label': 'Bring her back (she crashed)'})] if a.off else []),
            *([(TIMER_BASE + 50, {'label': 'Stop the alarm'})] if a.timers.ringing else []),
            (1, {'label': 'Hide Alice' if a.visible else 'Show Alice'}),
            (2, {'label': 'Resume' if a.paused else 'Pause'}),
            (3, {'label': 'Reset position'}),
            (62, {'label': 'Stop everything'}),
            (18, {'label': 'Talk to her…'}),
            (9, {'label': 'Do', 'children-display': 'submenu'}, self.do_menu()),
            self.timer_menu(),
            self.model_menu(),
            (13, {'label': 'Chibi mode', 'toggle-type': 'checkmark', 'toggle-state': int(bool(a.settings['avatar'].get('chibi')))}),
            (14, {'label': 'Big screen', 'toggle-type': 'checkmark', 'toggle-state': int(a.big)}),
            (61, {'label': 'Mute her', 'toggle-type': 'checkmark', 'toggle-state': int(bool(a.settings['sound']['muted']))}),
            (15, {'label': 'Take a picture of her'}),
            (4, {'type': 'separator'}),
            (16, {'label': 'Settings…'}),
            (5, {'label': 'Open settings file'}),
            (17, {'label': 'Start with the desktop', 'toggle-type': 'checkmark', 'toggle-state': int(a.autostart)}),
            (6, {'label': 'Reload settings'}),
            (10, {'label': 'About and credits', 'children-display': 'submenu'}, [
                (i, {'label': label, 'enabled': i == 12}) for i, label in self.about()]),
            (7, {'type': 'separator'}),
            (8, {'label': 'Quit Alice'}),
        ]

    def timer_menu(self):
        """Timers: a timer of so many minutes, a focus session (or stop it), an alarm (on the panel: a time needs typing), cancel"""
        t, T = self.a.timers, self.a.settings['timers']
        f = t.focus_item()
        kids = [(TIMER_BASE + n, {'label': f'Timer: {m} minute{"s" if m > 1 else ""}'}) for n, m in enumerate(TIMER_MINUTES)]
        kids += [(TIMER_BASE + 40, {'type': 'separator'}),
                 (TIMER_BASE + 51, {'label': 'Stop the focus session'} if f else
                  {'label': f'Focus session ({T["focus_minutes"]:g}/{T["break_minutes"]:g} minutes)'}),
                 (TIMER_BASE + 52, {'label': 'Set an alarm…'}),
                 *([(TIMER_BASE + 53, {'label': f'Cancel all ({len(t.items)})'})] if t.items else [])]
        return (TIMER_BASE + 49, {'label': 'Timers', 'children-display': 'submenu'}, kids)

    def do_menu(self):
        own = {'fly': self.fly_menu, 'climb': self.climb_menu, 'climbdown': self.down_menu}
        kids = []
        for i, label, w in DO:
            kids.append(own[w]() if w in own else self.clip_menu(w, i, label) or (i, {'label': label}))
        extra = [m for m in (self.clip_menu(key) for key, *_r in CLIP_MENUS if key.startswith('+')) if m]
        return kids + ([(CLIP_BASE - 1, {'type': 'separator'})] + extra if extra else [])

    def clip_menu(self, key, do_id=None, do_label=None):
        """A clip menu (CLIP_MENUS): do it now, or pick the clip she does it with (kept, and shown at once)."""
        n = next((k for k, m in enumerate(CLIP_MENUS) if m[0] == key), None)
        if n is None:
            return None
        _key, state, do, title = CLIP_MENUS[n]
        clips = self.a.state_clips(state)
        if not clips:
            return None
        base, cur = CLIP_BASE + 100 * n, self.a.settings.get('clips', {}).get(state, '')
        kids = []
        if do:
            kids += [(do_id or base + 99, {'label': do_label or 'Show it now'}), (base + 98, {'type': 'separator'})]
        kids.append((base, {'label': 'Clip: automatic mix', 'toggle-type': 'radio', 'toggle-state': int(not cur)}))
        for k, (label, ok) in enumerate(clips[:90]):
            kids.append((base + 1 + k, {'label': label if ok else f'{label} (not downloaded)', 'enabled': ok,
                                        'toggle-type': 'radio', 'toggle-state': int(label == cur)}))
        return (base + 97, {'label': title, 'children-display': 'submenu'}, kids)

    def fly_menu(self):
        """Do > Fly: fly now, or pick the flying clip (she flies with it at once, and keeps it)."""
        cur = self.a.fly_clip
        kids = [(28, {'label': 'Fly around now'}), (FLY_BASE - 1, {'type': 'separator'}),
                (FLY_BASE, {'label': 'Clip: automatic mix', 'toggle-type': 'radio', 'toggle-state': int(not cur)})]
        for n, (label, ok) in enumerate(self.a.fly_clips()):
            kids.append((FLY_BASE + 1 + n, {'label': label if ok else f'{label} (not downloaded)', 'enabled': ok,
                                            'toggle-type': 'radio', 'toggle-state': int(label == cur)}))
        return (19, {'label': 'Fly', 'children-display': 'submenu'}, kids)

    def _choices(self, key):
        cur = self.a.settings['avatar'].get(key, '')
        out = []
        for n, (k, v, label) in enumerate(CHOICES):
            if k != key:
                continue
            ok = not (key == 'climb_down' and v == 'clip') or self.a.has_clip('climb_down')
            out.append((CHOICE_BASE + n, {'label': label if ok else f'{label} (not downloaded)', 'enabled': ok,
                                          'toggle-type': 'radio', 'toggle-state': int(v == cur)}))
        return out

    def climb_menu(self):
        """Do > Climb: climb now, or pick the climbing clip, the route, and how she gets onto the top (each choice
        is kept, and she climbs with it at once)."""
        cur = self.a.settings['avatar'].get('climb_clip', '')
        kids = [(26, {'label': 'Climb a window now'}), (CLIMB_BASE + 90, {'type': 'separator'}),
                (CLIMB_BASE, {'label': 'Clip: default', 'toggle-type': 'radio', 'toggle-state': int(not cur)})]
        for n, (label, ok) in enumerate(self.a.state_clips('climb')):
            kids.append((CLIMB_BASE + 1 + n, {'label': label if ok else f'{label} (not downloaded)', 'enabled': ok,
                                              'toggle-type': 'radio', 'toggle-state': int(label == cur)}))
        kids.append((CLIMB_BASE + 91, {'type': 'separator'}))
        kids += self._choices('climb_route') + [(CLIMB_BASE + 92, {'type': 'separator'})] + self._choices('pull_up')
        return (39, {'label': 'Climb', 'children-display': 'submenu'}, kids)

    def down_menu(self):
        """Do > Climb down: get down a wall now, or pick how (kept; she does it at once)."""
        kids = [(37, {'label': 'Climb down now'}), (CLIMB_BASE + 93, {'type': 'separator'})] + self._choices('climb_down')
        return (45, {'label': 'Climb down', 'children-display': 'submenu'}, kids)

    def model_menu(self):
        """Model: every .vrm in models/ (yours, the samples, Mate Engine's avatars); she switches at once."""
        cur = self.a.model_rel
        kids = [(MODEL_BASE + n, {'label': label, 'toggle-type': 'radio', 'toggle-state': int(path == cur)})
                for n, (path, label) in enumerate(self.a.models()[:99])]
        return (18, {'label': 'Model', 'children-display': 'submenu'}, kids or [(MODEL_BASE + 99, {'label': 'No models in models/', 'enabled': False})])

    def about(self):
        # Credits shown in the menu; the full list is assets/animations/CREDITS.md ("Open credits")
        rows = [(40, 'Alice, a desktop companion (MIT licence)')]
        if self.a.mate_engine_clips():
            rows.append((41, 'Animations from Mate Engine by Shiny (personal, non-commercial use)'))
        if self.a.mate_engine_avatars():
            rows.append((44, 'Avatars from Mate Engine: Zome (Yorshka), Lazuli (Elychiffon), Aldina (よるしか船長)'))
        rows += [(42, 'Animations: Mixamo, VRoid Project, Booth creators'),
                 (43, 'three.js, three-vrm (pixiv), ShaderMotion axes (lox9973)'),
                 (12, 'Open credits')]
        return rows

    def activate(self, item_id):
        fn = {1: self.a.toggle_visible, 2: self.a.toggle_pause, 3: self.a.reset, 5: self.a.open_settings,
              6: self.a.reload_settings, 8: self.a.quit, 12: self.a.open_credits,
              13: lambda: self.a.toggle_setting('avatar', 'chibi'), 14: self.a.toggle_big, 16: self.a.open_panel, 18: lambda: self.a.do('chat'),
              61: lambda: self.a.toggle_setting('sound', 'muted'), 62: lambda: self.a.do('stop'),
              17: self.a.toggle_autostart, 60: lambda: self.a.come_back(asked=True),
              15: self.a.take_picture}.get(item_id)
        if TIMER_BASE <= item_id < TIMER_BASE + len(TIMER_MINUTES):
            m = TIMER_MINUTES[item_id - TIMER_BASE]
            fn = lambda: self.a.do(f'timer minutes={m}')  # noqa: E731
        elif item_id in (TIMER_BASE + 50, TIMER_BASE + 51, TIMER_BASE + 52, TIMER_BASE + 53):
            fn = {TIMER_BASE + 50: lambda: self.a.do('dismiss'),
                  TIMER_BASE + 51: lambda: self.a.do('cancel focus' if self.a.timers.focus_item() else 'focus'),
                  TIMER_BASE + 52: lambda: self.a.open_panel('timers'),
                  TIMER_BASE + 53: lambda: self.a.do('cancel all')}[item_id]
        if item_id in DO_IDS:
            fn = lambda what=DO_IDS[item_id]: self.a.do(what)  # noqa: E731
        elif MODEL_BASE <= item_id < MODEL_BASE + 99:
            ms = self.a.models()
            if item_id - MODEL_BASE < len(ms):
                path = ms[item_id - MODEL_BASE][0]
                fn = lambda: self.a.pick_model(path)  # noqa: E731
        elif FLY_BASE <= item_id < FLY_BASE + 100:
            clips = self.a.fly_clips()
            n = item_id - FLY_BASE - 1
            label = '' if n < 0 else clips[n][0] if n < len(clips) else None
            if label is not None:
                fn = lambda: self.a.pick_fly(label)  # noqa: E731
        elif CLIMB_BASE <= item_id < CLIMB_BASE + 90:
            clips = self.a.state_clips('climb')
            n = item_id - CLIMB_BASE - 1
            label = '' if n < 0 else clips[n][0] if n < len(clips) else None
            if label is not None:
                fn = lambda: self.a.pick_choice('climb_clip', label, 'climb')  # noqa: E731
        elif CHOICE_BASE <= item_id < CHOICE_BASE + len(CHOICES):
            k, v, _label = CHOICES[item_id - CHOICE_BASE]
            fn = lambda: self.a.pick_choice(k, v, 'climbdown' if k == 'climb_down' else 'climb')  # noqa: E731
        elif CLIP_BASE <= item_id < CLIP_BASE + 100 * len(CLIP_MENUS):
            _key, state, do, _title = CLIP_MENUS[(item_id - CLIP_BASE) // 100]
            n, clips = (item_id - CLIP_BASE) % 100 - 1, self.a.state_clips(state)
            if n == 98:
                fn = lambda: self.a.do(do)  # noqa: E731
            else:
                label = '' if n < 0 else clips[n][0] if n < len(clips) else None
                if label is not None:
                    fn = lambda: self.a.pick_clip(state, label, do)  # noqa: E731
        if fn:
            GLib.idle_add(lambda: (fn(), False)[1])

    def changed(self):
        """Labels changed: tell the host to re-read the menu."""
        self.rev += 1
        if self.bus:
            self.bus.emit_signal(None, '/MenuBar', 'com.canonical.dbusmenu', 'LayoutUpdated',
                                 GLib.Variant('(ui)', (self.rev, 0)))

    @staticmethod
    def _props(d):
        return {k: GLib.Variant('b' if isinstance(v, bool) else 'i' if isinstance(v, int) else 's', v) for k, v in d.items()}

    def _walk(self, items=None):
        for it in self.items() if items is None else items:
            yield it
            yield from self._walk(it[2] if len(it) > 2 else [])

    def _flat(self):
        return {it[0]: it[1] for it in self._walk()}

    def _layout(self, parent=0):
        def node(it):
            kids = [node(c) for c in (it[2] if len(it) > 2 else [])]
            return GLib.Variant('(ia{sv}av)', (it[0], self._props(it[1]), kids))
        sub = next((it for it in self._walk() if it[0] == parent and len(it) > 2), None)
        if sub:
            root = (sub[0], self._props(sub[1]), [node(c) for c in sub[2]])
        else:
            root = (0, {'children-display': GLib.Variant('s', 'submenu')}, [node(it) for it in self.items()])
        return GLib.Variant('(u(ia{sv}av))', (self.rev, root))

    # --- D-Bus plumbing ---
    def _on_bus(self, _src, res):
        try:
            self.bus = Gio.bus_get_finish(res)
        except GLib.Error as e:
            self.log('error', where='tray', msg=str(e)); return
        sni = Gio.DBusNodeInfo.new_for_xml(SNI_XML).interfaces[0]
        menu = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self.bus.register_object('/StatusNotifierItem', sni, self._sni_call, self._sni_get, None)
        self.bus.register_object('/MenuBar', menu, self._menu_call, self._menu_get, None)
        Gio.bus_own_name_on_connection(self.bus, self.name, Gio.BusNameOwnerFlags.NONE, None, None)
        Gio.bus_watch_name_on_connection(self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self._watcher_up,
                                         lambda *_a: setattr(self, 'registered', False))

    def _watcher_up(self, conn, _name, _owner):
        # (Re-)register whenever the watcher appears, e.g. after the bar restarts.
        conn.call(WATCHER, '/StatusNotifierWatcher', WATCHER, 'RegisterStatusNotifierItem',
                  GLib.Variant('(s)', (self.name,)), None, Gio.DBusCallFlags.NONE, -1, None, self._registered)

    def _registered(self, conn, res):
        try:
            conn.call_finish(res)
            self.registered = True
            self.log('evt', kind='tray', registered=True)
        except GLib.Error as e:
            self.log('error', where='tray-register', msg=str(e))

    def _sni_get(self, _c, _s, _p, _i, prop):
        if prop == 'IconPixmap':
            return self.pixmaps
        v = {
            'Category': ('s', 'ApplicationStatus'), 'Id': ('s', 'alice'), 'Title': ('s', 'Alice'),
            'Status': ('s', 'Active'), 'WindowId': ('i', 0), 'IconName': ('s', ''),
            'OverlayIconName': ('s', ''), 'AttentionIconName': ('s', ''),
            'ToolTip': ('(sa(iiay)ss)', ('', [], 'Alice', 'Paused' if self.a.paused else 'Desktop companion')),
            'ItemIsMenu': ('b', False), 'Menu': ('o', '/MenuBar'),
        }.get(prop)
        return GLib.Variant(*v) if v else None

    def _sni_call(self, _c, _s, _p, _i, method, _params, inv):
        if method == 'Activate':
            self.activate(1)
        inv.return_value(None)

    def _menu_get(self, _c, _s, _p, _i, prop):
        v = {'Version': ('u', 3), 'TextDirection': ('s', 'ltr'), 'Status': ('s', 'normal'),
             'IconThemePath': ('as', [])}.get(prop)
        return GLib.Variant(*v) if v else None

    def _menu_call(self, _c, _s, _p, _i, method, params, inv):
        if method == 'GetLayout':
            inv.return_value(self._layout(params.unpack()[0]))
        elif method == 'GetGroupProperties':
            ids = params.unpack()[0]
            items = self._flat()
            props = [(i, self._props(items[i])) for i in ids if i in items]
            if 0 in ids or not ids:
                props.insert(0, (0, {'children-display': GLib.Variant('s', 'submenu')}))
            inv.return_value(GLib.Variant('(a(ia{sv}))', (props,)))
        elif method == 'GetProperty':
            i, name = params.unpack()
            val = self._flat().get(i, {}).get(name, '')
            inv.return_value(GLib.Variant('(v)', (GLib.Variant('s', val),)))
        elif method == 'Event':
            i, event, _data, _ts = params.unpack()
            if event == 'clicked':
                self.activate(i)
            inv.return_value(None)
        elif method == 'EventGroup':
            for i, event, _data, _ts in params.unpack()[0]:
                if event == 'clicked':
                    self.activate(i)
            inv.return_value(GLib.Variant('(ai)', ([],)))
        elif method == 'AboutToShow':
            inv.return_value(GLib.Variant('(b)', (False,)))
        elif method == 'AboutToShowGroup':
            inv.return_value(GLib.Variant('(aiai)', ([], [])))
        else:
            inv.return_value(None)
