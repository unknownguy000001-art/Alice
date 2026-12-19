"""The settings window (Mate Engine has one; Alice's is built from the settings file itself).

Every setting in app/defaults/settings.toml gets a row on its section's page, with the comment from the file as
its explanation. A change is written straight into ~/.config/alice/settings.toml (settings.set_value keeps the
file's layout and comments), so the file stays the source of truth and she applies it live, as when you edit
the file by hand.
"""
import json

from gi.repository import Gtk, GLib

from . import settings as cfg

# pages, in this order, with friendlier names
SECTIONS = [('avatar', 'Avatar'), ('clips', 'Clips'), ('look', 'Look'), ('interact', 'Interactions'), ('life', 'Life'), ('behavior', 'Behaviour'),
            ('dance', 'Dancing'), ('bigscreen', 'Big screen'), ('physics', 'Physics'), ('render', 'Frame rates'),
            ('hide', 'Hiding'), ('tray', 'Tray'), ('debug', 'Debug')]
# settings with a fixed set of values
CHOICES = {('life', 'power_mode'): ['auto', 'full', 'saver'], ('behavior', 'sleep_pose'): ['any', 'lie', 'curl'],
           ('avatar', 'style'): ['feminine', 'masculine'], ('interact', 'message_language'): ['en', 'ja'],
           ('avatar', 'climb_route'): ['', 'side', 'front'], ('avatar', 'pull_up'): ['', 'free', 'braced'],
           ('avatar', 'climb_down'): ['', 'clip', 'slide', 'drop', 'reverse']}


def _short(text, n=30):
    return text if len(text) <= n else text[:n - 1] + '…'


def _comments():
    """{(section, key): explanation} from the defaults file's comments."""
    out = {}
    for sec, keys in cfg._default_lines().items():
        for key, lines in keys:
            text = []
            for line in lines:
                if '#' in line:
                    text.append(line.split('#', 1)[1].strip())
            out[(sec, key)] = ' '.join(text)
    return out


class SettingsWindow:
    def __init__(self, app, actions, log):
        self.a, self.log = actions, log
        self.win = Gtk.Window(application=app, title='Alice settings', default_width=760, default_height=600)
        self.win.connect('close-request', self._closed)
        self.notes = _comments()
        self.rows = {}
        self.building = False
        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True, vexpand=True)
        side = Gtk.StackSidebar(stack=stack)
        side.set_size_request(130, -1)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        box.append(side)
        box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        right.append(stack)
        self.status = Gtk.Label(xalign=0, margin_start=12, margin_end=12, margin_top=4, margin_bottom=6)
        self.status.add_css_class('dim-label')
        right.append(self.status)
        box.append(right)
        self.win.set_child(box)
        defaults = cfg._default_lines()
        for sec, title in SECTIONS:
            if sec in defaults:
                stack.add_titled(self._page(sec, [k for k, _l in defaults[sec]]), sec, title)
        self.refresh()
        self.say('Changes are saved to ~/.config/alice/settings.toml and apply at once.')

    def present(self):
        self.refresh()
        self.win.present()

    def _closed(self, _w):
        self.win.set_visible(False)
        return True                                   # keep it for next time

    def say(self, text):
        self.status.set_text(text)

    # --- one page per section ---
    def _page(self, sec, keys):
        grid = Gtk.Grid(column_spacing=16, row_spacing=4, margin_start=16, margin_end=16, margin_top=12, margin_bottom=12)
        for row, key in enumerate(keys):
            name = Gtk.Label(label=key.replace('_', ' '), xalign=0, valign=Gtk.Align.START, margin_top=6)
            name.add_css_class('heading')
            note = Gtk.Label(label=self.notes.get((sec, key), ''), xalign=0, wrap=True, max_width_chars=34,
                             width_chars=20, valign=Gtk.Align.START, hexpand=True)
            note.add_css_class('dim-label')
            ctl = self._control(sec, key)
            ctl.set_valign(Gtk.Align.START)
            ctl.set_margin_top(4)
            grid.attach(name, 0, row * 2, 1, 1)
            grid.attach(ctl, 1, row * 2, 1, 1)
            grid.attach(note, 0, row * 2 + 1, 2, 1)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        scroll.set_child(grid)
        return scroll

    def _value(self, sec, key):
        return self.a.settings.get(sec, {}).get(key)

    def _control(self, sec, key):
        v = self._value(sec, key)
        if (sec, key) == ('avatar', 'model'):
            paths = [p for p, _label in self.a.models()]
            labels = [label for _p, label in self.a.models()]
            dd = Gtk.DropDown.new_from_strings([_short(x) for x in labels] or ['(no models in models/)'])
            dd.connect('notify::selected', lambda d, _p: self._set(sec, key, paths[d.get_selected()]) if paths and d.get_selected() < len(paths) else None)
            self.rows[(sec, key)] = ('model', dd, paths)
            return dd
        if sec == 'clips' or (sec, key) in (('avatar', 'fly_clip'), ('avatar', 'climb_clip')):
            names = [''] + [label for label, ok in self.a.state_clips(key if sec == 'clips' else key.split('_')[0]) if ok]
            dd = Gtk.DropDown.new_from_strings(['automatic mix'] + [_short(x) for x in names[1:]])
            dd.connect('notify::selected', lambda d, _p: self._set(sec, key, names[d.get_selected()]))
            self.rows[(sec, key)] = ('choice', dd, names)
            return dd
        if (sec, key) in CHOICES:
            opts = CHOICES[(sec, key)]
            dd = Gtk.DropDown.new_from_strings(opts)
            dd.connect('notify::selected', lambda d, _p: self._set(sec, key, opts[d.get_selected()]))
            self.rows[(sec, key)] = ('choice', dd, opts)
            return dd
        if isinstance(v, bool):
            sw = Gtk.Switch(halign=Gtk.Align.START)
            sw.connect('notify::active', lambda s, _p: self._set(sec, key, s.get_active()))
            self.rows[(sec, key)] = ('bool', sw, None)
            return sw
        if isinstance(v, (int, float)):
            is_int = isinstance(v, int)
            adj = Gtk.Adjustment(lower=-100000, upper=100000, step_increment=1 if is_int else 0.05,
                                 page_increment=10 if is_int else 0.5)
            sp = Gtk.SpinButton(adjustment=adj, digits=0 if is_int else 3, numeric=True, width_chars=8)
            sp.connect('value-changed', lambda s: self._set(sec, key, int(s.get_value()) if is_int else round(s.get_value(), 3)))
            self.rows[(sec, key)] = ('int' if is_int else 'float', sp, None)
            return sp
        if isinstance(v, list):
            en = Gtk.Entry(hexpand=True, width_chars=16)
            en.set_tooltip_text('A list: comma-separated, or JSON like ["a", "b"]. Enter to save.')
            en.connect('activate', lambda e: self._set_list(sec, key, e))
            self.rows[(sec, key)] = ('list', en, None)
            return en
        en = Gtk.Entry(hexpand=True, width_chars=16)
        en.set_tooltip_text('Enter to save.')
        en.connect('activate', lambda e: self._set(sec, key, e.get_text()))
        self.rows[(sec, key)] = ('str', en, None)
        return en

    # --- file -> controls ---
    def refresh(self):
        self.building = True
        try:
            for (sec, key), (kind, w, extra) in self.rows.items():
                v = self._value(sec, key)
                if kind == 'bool':
                    w.set_active(bool(v))
                elif kind in ('int', 'float'):
                    w.set_value(float(v or 0))
                elif kind == 'list':
                    w.set_text(', '.join(str(x) for x in (v or [])))
                elif kind == 'str':
                    w.set_text(str(v or ''))
                elif kind == 'choice':
                    w.set_selected(extra.index(v) if v in extra else 0)
                elif kind == 'model':
                    rel = self.a.model_rel
                    if rel in extra:
                        w.set_selected(extra.index(rel))
        finally:
            self.building = False

    # --- controls -> file ---
    def _set(self, sec, key, value):
        if self.building or value == self._value(sec, key):
            return
        try:
            cfg.set_value(sec, key, value)
        except (OSError, KeyError, ValueError, TypeError) as e:
            self.say(f'Could not save {key}: {e}')
            self.log('error', where='settings-window', msg=str(e))
            return
        self.say(f'Saved: [{sec}] {key} = {json.dumps(value, ensure_ascii=False)}')
        self.log('evt', kind='setting', section=sec, key=key, value=value)
        GLib.idle_add(lambda: (self.a.reload_settings(), False)[1])

    def _set_list(self, sec, key, entry):
        text = entry.get_text().strip()
        try:
            value = json.loads(text) if text.startswith('[') else [x.strip() for x in text.split(',') if x.strip()]
            if not isinstance(value, list):
                raise ValueError('not a list')
            value = [str(x) for x in value]
        except ValueError as e:
            self.say(f'{key}: not a list ({e})')
            return
        self._set(sec, key, value)
