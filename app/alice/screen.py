"""What is on your screen, as a kind of thing (docs/screen.md): "a shopping page", "an error", "a scam", from the class and the title of the
window in front. No picture of the screen, no polling: senses.py passes on what Hyprland says. A private app or title never gets past
senses.private(): no kind, no line, no trace.

    classify(class, title)  -> (kind, the page without its site's and browser's name) or (None, '')
    Screen                  waits until you really look at it, counts pages you come back to, gives her body a card: the event 'screen'
                            {value: kind, at: window, card: {n, line, face, move, every, big, dull, night}}. The page (web/js/react.js) decides
                            whether she shows it and says so (shown); only then the line counts as said, and her mind may add its own.

What she says for each kind: app/defaults/screen.json. What was said today is kept (kinds and line numbers, never a title)."""
import json, os, random, re, time

from . import settings as cfg

LINES = os.path.join(cfg.ROOT, 'app', 'defaults', 'screen.json')
DWELL_MS, BIG_MS = 1200, 350     # this long on a page before it counts (tabs you only pass through don't); something big: at once
FEED_LONG = 8 * 60               # seconds in a social feed until it is too long
MANY = 10                        # windows
VISIT_S = 45                     # back at a page after at least this long: that is a visit of its own
WORK = {'code', 'terminal', 'github', 'office', 'error', 'homework'}
LATE = range(0, 5)               # o'clock: work is late work
PAGES = {'video', 'music', 'shopping', 'github', 'error', 'reading', 'travel', 'food', 'cute', 'page'}      # coming back to one is worth a word
NOT_CALLS = re.compile(r'easyeffects|noisetorch|rnnoise|cava|parec|pavucontrol|wireplumber|pipewire|obs', re.I)      # use the microphone without a call

BROWSERS = re.compile(r'(.*\.)?(firefox|zen|zen-browser|chromium|chrome|google-chrome|brave|brave-browser|librewolf|vivaldi(-stable)?|opera|edge|microsoft-edge|epiphany|falkon|qutebrowser|floorp|waterfox|thorium.*)', re.I)
_TAIL = re.compile(r'\s+[-–—|]\s+(mozilla firefox|firefox|zen browser|zen|google chrome|chromium|brave|vivaldi|librewolf|microsoft.edge|opera|floorp|waterfox|web|epiphany)(\s.*)?$', re.I)
_HEAD = re.compile(r'^(\s*(\(\d+\+?\)|\[\d+\]|[●•*✳◐◓◑◒⠀-⣿]))+\s*')            # "(3) ", a spinner, "not saved"


def _r(words):
    return re.compile(words, re.I)


# windows that are no browser: (kind, class, title or None), the first that fits
APPS = [(k, re.compile(rf'(.*\.)?({c})', re.I), _r(t) if t else None) for k, c, t in (
    ('trash', r'dolphin|nautilus|thunar|nemo|pcmanfm(-qt)?|caja|files', r'^(trash|rubbish bin|papierkorb|corbeille|papelera|cestino)\b'),
    ('files', r'dolphin|nautilus|thunar|nemo|pcmanfm(-qt)?|caja|files', None),
    ('error', r'kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|st|warp', r'\b(error|failed|traceback|panic(ked)?|segfault)\b'),
    ('update', r'kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|st|warp', r'^(sudo )?(pacman -S|yay|paru|dnf|apt|flatpak update|topgrade|cachy-update)'),
    ('monitor', r'kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|st|warp', r'^(btop|htop|top|nvtop|glances)\b'),
    ('code', r'kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|st|warp', r'^(nvim|vim?|hx|helix|nano|micro|emacs)\b|\bn?vim$'),
    ('terminal', r'kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|st|warp', None),
    ('error', r'code(-oss)?|codium|vscodium|cursor|zed|jetbrains-.*|neovide|sublime_text|emacs|kate', r'\b(traceback|exception)\b'),
    ('code', r'code(-oss)?|codium|vscodium|cursor|zed|jetbrains-.*|neovide|sublime_text|emacs|kate|godot.*|unityhub', None),
    ('game', r'steam_app_\d+|steam|lutris|heroic|gamescope|prismlauncher|minecraft.*|factorio|retroarch|dolphin-emu|ryujinx|.*\.exe', None),
    ('recording', r'obs|obs-studio|obsproject.studio|kooha|gpu-screen-recorder.*', None),
    ('art', r'krita|gimp.*|inkscape|blender|aseprite|figma-linux|vroidstudio|darktable|mypaint', None),
    ('homework', r'evince|okular|zathura|papers|xreader|foliate|.*pdf.*', r'home.?work|assignment|exercise|exam|lecture|worksheet|hausaufgabe|übung|klausur|devoir'),
    ('reading', r'evince|okular|zathura|papers|xreader|foliate|calibre.*|.*pdf.*', None),
    ('office', r'libreoffice.*|soffice|onlyoffice.*|desktopeditors|wps|et|wpp', None),
    ('settings', r'pavucontrol|pwvucontrol|blueman-manager|nm-connection-editor|gnome-control-center|settings|systemsettings|nwg-look|kvantummanager|qt[56]ct', None),
    ('movie', r'mpv|vlc|celluloid|haruna|totem|smplayer|jellyfin.*|stremio', None),
    ('music', r'spotify|youtube-music|rhythmbox|strawberry|elisa|amberol|lollypop|feishin|tidal-hifi', None),
    ('ai_chat', r'claude|chatgpt|lm-?studio|jan', None),
)]

SCAM = _r(r"you('ve| have)? won\b|\bcongratulations\b.*\b(win|won|winner|selected|prize|visitor|reward)|claim (your|my)? ?(free )?(prize|reward|gift|iphone|bonus)|free (iphone|robux|v-?bucks|gift ?cards?)|"
          r"(virus(es)?|malware|trojan)\b.*\b(detected|found|infected)|your (computer|pc|device|system|phone) (is|has been|may be) (infected|blocked|locked|at risk|compromised)|"
          r"(call|contact) (microsoft|windows|apple) support|double your (bitcoin|btc|money|crypto|eth)|\d+x your (bitcoin|money|crypto)|your account (has been|is|will be) (suspended|locked|limited)|"
          r"deceptive site ahead|suspected phishing|dangerous site|reported attack page|you are the .*visitor|make \$?\d+.* (a|per) day from home|hot singles")
AI_GIRLS = _r(r"\b(ai|virtual|anime|digital)[ -]?(girl|girls|girlfriend|girlfriends|gf|waifu|wife|companion|companions)\b|\bwaifus?\b|neuro-?sama|\breplika\b|character\.?ai\b|\bdesktop (mate|girlfriend|waifu)\b|\bv-?tubers?\b.*\b(cute|girl|debut)\b")
ERROR = _r(r"\b(\w+(error|exception)|error (code|message|in|when|while|\w*\d+)|traceback|segfault|segmentation fault|stack ?trace|kernel panic|undefined is not|cannot read propert\w+|not working|won't (start|boot|compile))\b|\b(40[034]|50[0234])\b.*\b(not found|forbidden|bad|gateway|unavailable|error)\b|page not found|"
           r"problem loading page|server not found|unable to connect|stack ?overflow|build failed|run failed")
# a page in a browser, by its site: (kind, title); the first that fits
SITES = [(k, _r(t)) for k, t in (
    ('search', r"[-–|] (google search|google suche|recherche google|bing|kagi search|brave search|startpage.*|ecosia.*|qwant)$|at duckduckgo$|^(duckduckgo|google|startpage)\b"),
    ('github', r"\bgithub\b|\bgitlab\b|\bcodeberg\b|· (pull request|issue|discussion) #\d+|\bpull request #\d+"),
    ('ai_chat', r"^(chatgpt|claude|gemini|google gemini|perplexity|deepseek|grok|mistral|le chat|copilot|microsoft copilot)( [-–|:].*)?$|[-–|/·] (chatgpt|claude|gemini|google gemini|perplexity|deepseek.*|grok|copilot|hugging ?chat)$"),
    ('feed', r"/ x$|^x$|\b(instagram|tiktok|reddit|facebook|tumblr|threads|bluesky|mastodon|9gag|pinterest|twitter)\b|: r/\w+|^r/\w+|#shorts\b"),
    ('anime', r"\b(crunchyroll|aniwatch|hianime|9anime|gogoanime|myanimelist|anilist|animepahe|aniworld|hidive)\b|\banime\b|\b(amv|sub(bed)? episode)\b"),
    ('movie', r"\b(netflix|disney\+|prime video|hulu|hbo max|\bmax\b.*stream|paramount\+|apple tv|plex|jellyfin|twitch|arte\.?tv|crave|mubi)\b"),
    ('shopping', r"\b(amazon|ebay|aliexpress|etsy|temu|shein|zalando|otto|mediamarkt|ikea|walmart|best ?buy|newegg|alternate|geizhals|idealo|kleinanzeigen|vinted|humble bundle|asos|booth)\b|\b(shopping (cart|basket|bag)|add to cart|warenkorb|panier|checkout|wishlist|on steam)\b|\bbuy\b.*\bonline\b"),
    ('food', r"\b(recipes?|rezepte?|recettes?|lieferando|uber ?eats|doordash|deliveroo|just ?eat|wolt|domino'?s|pizza|ramen|cookpad|chefkoch|allrecipes)\b"),
    ('travel', r"\b(booking\.com|airbnb|skyscanner|google flights|kayak|expedia|tripadvisor|hostelworld|flixbus|trainline|deutsche bahn|flights?|flüge|vols|hotels?)\b"),
    ('homework', r"\b(moodle|canvas|khan academy|duolingo|quizlet|google classroom|coursera|udemy|edx|brilliant|anki|wolfram|homework|assignment|worksheet|hausaufgaben?|exam)\b"),
    ('office', r"[-–] (google (docs|sheets|slides)|microsoft (word|excel|powerpoint).*)$|\b(notion|overleaf)\b"),
    ('settings', r"^(settings|preferences|einstellungen|paramètres|about:config|about:preferences|add-ons manager|extensions)\b"),
    ('error', ERROR.pattern),
    ('reading', r"\.pdf\b|\bwikipedia\b|\barxiv\b|\bmedium\b|\barchwiki\b|\bmanual\b|\bdocumentation\b|\bdocs\b"),
)]
VIDEO_SITE = _r(r"[-–|] (youtube|vimeo|niconico|bilibili|dailymotion|odysee|invidious|piped)$")
# what a video is about
VIDEOS = [(k, _r(t)) for k, t in (
    ('anime', r"\banime\b|\bamv\b|\bepisode \d+\b.*\b(sub|dub)|\b(op|opening|ending) \d*\b.*\b(full|creditless)\b"),
    ('music', r"\b(official|lyrics?|music) (music )?(video|audio|visualizer)\b|\blyrics?\b|\bm/?v\b|\b(full album|playlist|lo-?fi|soundtrack|ost|remix|live session|piano|nightcore|karaoke|cover)\b"),
    ('cute', r"\b(cats?|kittens?|pupp(y|ies)|dogs?|hamsters?|bunn(y|ies)|otters?|capybaras?|red pandas?|hedgehogs?|ducklings?)\b"),
    ('error', r"\b(fix|solve[ds]?|how to fix)\b.*\b(error|crash|not working|issue)\b"),
    ('homework', r"\b(lecture|crash course|explained|full course|tutorial|exam|maths?|calculus|physics|chemistry)\b"),
    ('food', r"\b(recipes?|cooking|how to cook|ramen|street food|mukbang|baking)\b"),
)]
CUTE = _r(r"\b(cute|adorable|funny)\b.*\b(cats?|kittens?|pupp(y|ies)|dogs?|animals?|hamsters?|bunn(y|ies))\b")
CALL = _r(r"^meet\b.*\b[a-z]{3}-[a-z]{4}-[a-z]{3}\b|^meet [-–]|\b(zoom meeting|zoom workplace|jitsi meet|webex|microsoft teams|whereby)\b|^(discord|telegram) call\b")
CALL_APPS = _r(r'(.*\.)?(zoom|teams-for-linux|teams|webex|jitsi.*|mumble|skypeforlinux)')
CLAUDE_TITLE = _r(r'^\s*[✳◐◓◑◒⠀-⣿]\s|\bclaude\b')


def clean(title):
    return _HEAD.sub('', title or '').strip()


def classify(cls, title):
    """(kind, page): kind None when there is nothing to say about it"""
    if not BROWSERS.fullmatch(cls or ''):
        t = clean(title)
        for kind, c, words in APPS:
            if c.fullmatch(cls or '') and (words is None or words.search(t)):
                return (None, '') if kind == 'terminal' and CLAUDE_TITLE.search(title or '') else (kind, t)        # (Claude Code: parts/claude.py)
        return None, ''
    t = clean(title)
    t = clean(_TAIL.sub('', t))
    if not t or _TAIL.fullmatch(' - ' + t) or re.fullmatch(r'(new tab|new private tab|neuer tab|nouvel onglet|about:blank|untitled|youtube)', t, re.I):
        return None, ''
    if VIDEO_SITE.search(t):
        t = VIDEO_SITE.sub('', t)
        return ('jealous' if AI_GIRLS.search(t) else 'feed' if '#shorts' in t.lower() else next((k for k, w in VIDEOS if w.search(t)), 'video')), t
    site = next((k for k, w in SITES if w.search(t)), None)
    if SCAM.search(t) and site not in ('search', 'github', 'ai_chat', 'feed', 'reading'):      # (reading about scams is none)
        return 'scam', t
    if AI_GIRLS.search(t) and site != 'github':
        return 'jealous', t
    if site == 'search' and ERROR.search(t):
        return 'error', t
    if CUTE.search(t):
        return 'cute', t
    return site or 'page', t                                   # ('page': nothing to say, unless you keep coming back)


class Screen:
    def __init__(self, senses):
        self.s = senses
        self.key, self.n = None, 0                             # what is in front now; which look this is
        self.kind, self.since, self.at, self.page = None, 0, None, ''
        self.visits, self.long_said = {}, False                # page -> [times, last seen]
        self.mic = False                                       # an app uses the microphone: a call
        self.volume = None; self.asking = set(); self.down = None
        self.cards, self.last_move, self.late_at, self.last = {}, {}, -1e9, None
        self.on_claude = lambda: None                          # a window with Claude Code's sign in its title (parts/claude.py)
        self.said, self.day, self.test_move = {}, '', None
        try:
            with open(LINES, encoding='utf-8') as f:
                self.cards = json.load(f)['kinds']
        except (OSError, ValueError, KeyError) as e:
            self.trouble = f'screen.json: {type(e).__name__}'
        else:
            self.trouble = None

    # --- what is in front (senses.py calls it when the focus or its title changes) ---
    def changed(self):
        a = self.s.active
        w = self.s.known.get(a)
        hidden = not w or self.s.private(*w)
        if not hidden and CLAUDE_TITLE.match(w[1]):
            self.on_claude()
        kind, page = (None, '') if hidden else classify(*w)
        key = (a, kind, re.sub(r'\d+', '#', page))             # (a title that counts is still the same page)
        if key == self.key:
            return
        self.key = key; self.n += 1
        if kind != self.kind or a != self.at:
            self.kind, self.since, self.at, self.long_said = kind, self.s.clock(), a, False
        self.page = page
        if kind:
            self.s.later(BIG_MS if self.cards.get(kind, {}).get('big') else DWELL_MS, lambda n=self.n: self.look(n))

    def look(self, n):
        """still there: you are really looking at it"""
        w = self.s.known.get(self.at)
        if n != self.n or not self.s.S['apps'] or not w or self.s.private(*w):
            return
        t, kind = self.s.clock(), self.kind
        if kind in PAGES and self.page:
            v = self.visits.setdefault(self.page, [0, -1e9])
            if t - v[1] > VISIT_S:
                v[0] += 1
            v[1] = t
            if len(self.visits) > 300:
                del self.visits[min(self.visits, key=lambda p: self.visits[p][1])]
            if v[0] >= 3:
                v[0] = 0
                kind = 'again'
        elif kind in WORK and time.localtime(t).tm_hour in LATE and t - self.late_at > 2700:
            kind = 'late_work'
        self.tell(kind, self.at, w[1])

    def tell(self, kind, at=None, title=''):
        from .senses import Private
        card = self.card(kind)
        if card:
            self.last = (kind, at, title)
            self.s.note('screen', kind, 0.6, card=card, call=self.in_call(), **({'at': at} if at else {}), **({'title': Private(title)} if title else {}))

    def tick(self):
        """every 15 s"""
        if self.kind == 'feed' and not self.long_said and self.s.clock() - max(self.since, self.s.back_at) > FEED_LONG and not (self.s.gone and self.s.gone['on']):
            self.long_said = True
            self.tell('feed_long', self.at, (self.s.known.get(self.at) or ('', ''))[1])

    def opened(self):
        if len(self.s.known) >= MANY:
            self.tell('many_windows')

    def in_call(self):
        w = self.s.known.get(self.s.active) or ('', '')
        return self.mic or bool(CALL_APPS.fullmatch(w[0]) or CALL.search(clean(w[1])))

    # --- what she says ---
    def _today(self):
        day = time.strftime('%F', time.localtime(self.s.clock() - 4 * 3600))      # (her day ends at 4 in the morning)
        if day != self.day:
            self.day, self.said = day, {}
            try:
                with open(os.path.join(cfg.DATA_DIR, 'said.json'), encoding='utf-8') as f:
                    d = json.load(f)
                if d.get('day') == day:
                    self.said = {k: [n for n in v if isinstance(n, int)] for k, v in d['said'].items()}
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                pass

    def card(self, kind, minutes=0):
        """{n, line, face, move, ...}: a line she has not said today; when all were said, any but the last one"""
        k = self.cards.get(kind)
        if not k:
            return None
        self._today()
        said, lines = self.said.get(kind, []), k['lines']
        fits = max((l.get('from', 0) for l in lines if l.get('from', 0) <= minutes), default=0)
        can = [i for i, l in enumerate(lines) if l.get('from', 0) == fits]
        n = random.choice([i for i in can if i not in said] or [i for i in can if i != (said or [None])[-1]] or can)
        moves = [m for m in k['moves'] if m != self.last_move.get(kind)] or k['moves']
        move = self.last_move[kind] = random.choice(moves)
        move = self.test_move or move
        l = lines[n]
        return {'kind': kind, 'n': n, 'line': {x: l[x] for x in ('en', 'ja', 'how')}, 'face': l.get('face') or k['face'], 'move': move,
                'every': k['every'], **{x: True for x in ('big', 'dull', 'night') if k.get(x)}}

    def shown(self, mind, kind='', n=0):
        """her body has shown it: the line is said for today, and her mind may think of something clever to add"""
        if kind not in self.cards or not isinstance(n, int):
            return
        self._today()
        self.said[kind] = [x for x in self.said.get(kind, []) if x != n] + [n]
        if len(self.said[kind]) >= len(self.cards[kind]['lines']):
            self.said[kind] = [n]
        if kind == 'late_work':
            self.late_at = self.s.clock()
        try:
            os.makedirs(cfg.DATA_DIR, mode=0o700, exist_ok=True)
            p = os.path.join(cfg.DATA_DIR, 'said.json')
            with open(p + '.new', 'w', encoding='utf-8') as f:
                json.dump({'day': self.day, 'said': self.said}, f)
            os.replace(p + '.new', p)
        except OSError:
            pass
        if self.last and self.last[0] == kind and hasattr(mind, 'remark'):
            w = self.s.known.get(self.last[1]) if self.last[1] else None
            if not w or not self.s.private(*w):                # (it may have become a private page meanwhile)
                mind.remark(kind, self.last[2] if w and w[1] == self.last[2] else '')

    # --- downloads, the volume, the microphone: told by the system, never asked for over and over ---
    def start(self):
        from gi.repository import GLib
        d = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        if d and os.path.isdir(d):
            self.watch(d)
        self.audio('on sink #'); self.audio('source-output')

    def watch(self, folder):
        """a browser gives a finished download its real name: 'x.part' becomes 'x'. Only that it happened is noticed, not what it is"""
        from gi.repository import Gio

        def changed(_m, f, other, what):
            if what == Gio.FileMonitorEvent.RENAMED and f and other and f.get_basename().endswith(('.part', '.crdownload', '.download')) and not other.get_basename().endswith(('.part', '.crdownload')) and self.s.S['apps']:
                self.tell('downloaded')
        self.down = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.down.connect('changed', changed)

    def audio(self, line):
        """a line of `pactl subscribe` (host.py): the speakers' volume, or who uses the microphone, may be different now"""
        what = 'mic' if 'source-output' in line else 'volume' if 'on sink #' in line else None
        if not what or what in self.asking:
            return
        self.asking.add(what)
        self.s.later(400, lambda: (self.asking.discard(what), self._mic() if what == 'mic' else self._volume()))

    @staticmethod
    def _run(args, then):
        from gi.repository import Gio, GLib

        def done(p, res):
            try:
                then(p.communicate_utf8_finish(res)[1] or '')
            except (GLib.Error, ValueError, TypeError, KeyError):
                pass
        try:
            Gio.Subprocess.new(args, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE).communicate_utf8_async(None, None, done)
        except GLib.Error:
            pass

    def _volume(self):
        def got(text):
            v = [int(x) for x in re.findall(r'(\d+)%', text)]
            if v:
                was, self.volume = self.volume, max(v)
                if was is not None and was < 95 and self.volume >= 100:
                    self.tell('loud')
        self._run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'], got)

    def _mic(self):
        def got(text):
            users = [o for o in json.loads(text or '[]') if not o.get('corked') and not NOT_CALLS.search(' '.join(str(o.get('properties', {}).get(k, '')) for k in ('application.process.binary', 'application.name', 'node.name')))]
            if not users:
                self.mic = False; return

            def sources(short):
                names = {x.split('\t')[0]: x.split('\t')[1] for x in short.splitlines() if '\t' in x}
                self.mic = any(not names.get(str(o.get('source')), '.monitor').endswith('.monitor') for o in users)
            self._run(['pactl', 'list', 'short', 'sources'], sources)
        self._run(['pactl', '-f', 'json', 'list', 'source-outputs'], got)
