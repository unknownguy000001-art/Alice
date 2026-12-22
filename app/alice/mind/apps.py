"""What common programs are, by the class of their window, so that "kitty" is a terminal to her and not a cat. Only the app you are
in is ever described to the model (docs/decisions.md); a private one never gets this far.

Also here: what may be told of a window's title or a song. On top of your private list (senses.py) nothing is told of mail and
messages, neither the program nor a page of them in a browser."""
import os, re

from . import store

KINDS = {
    'a terminal': 'kitty foot footclient alacritty ghostty konsole wezterm xterm gnome-terminal ptyxis terminator tilix st urxvt rio warp',
    'a web browser': 'firefox chromium chrome google-chrome brave brave-browser zen zen-browser librewolf vivaldi opera edge microsoft-edge epiphany falkon qutebrowser floorp',
    'a code editor': 'code codium vscodium code-oss cursor zed sublime_text jetbrains-idea jetbrains-pycharm jetbrains-webstorm neovide emacs kate gedit gnome-text-editor mousepad',
    'a chat app': 'discord vesktop webcord legcord telegram telegramdesktop signal element slack whatsapp zapzap teams teams-for-linux fluffychat',
    'a music app': 'spotify youtube-music rhythmbox strawberry elisa amberol lollypop feishin tidal-hifi',
    'a video player': 'mpv vlc celluloid haruna totem smplayer jellyfin',
    'a file manager': 'nautilus dolphin thunar nemo pcmanfm pcmanfm-qt yazi files',
    'a notes app': 'obsidian logseq joplin notion anki',
    'a drawing or design app': 'gimp krita inkscape blender figma-linux aseprite vroidstudio darktable',
    'an office app': 'libreoffice libreoffice-writer libreoffice-calc libreoffice-impress onlyoffice wps soffice',
    'a PDF or book reader': 'evince okular zathura papers foliate calibre',
    'a mail app': 'thunderbird geary evolution betterbird',
    'a game launcher': 'steam lutris heroic bottles prismlauncher',
    'a recording or streaming app': 'obs obs-studio kooha audacity ardour',
    'a settings app': 'pavucontrol blueman-manager nm-connection-editor gnome-control-center systemsettings nwg-look',
}
_KIND = {name: kind for kind, names in KINDS.items() for name in names.split()}


def kind(cls):
    """'a terminal' for 'kitty', also for 'org.kde.konsole'; None if we don't know it"""
    c = (cls or '').strip().lower().removesuffix('.desktop').removesuffix('.exe')
    return _KIND.get(c) or _KIND.get(c.rsplit('.', 1)[-1]) or _KIND.get(c.replace(' ', '-'))


MINE = ('a chat app', 'a mail app')               # yours alone: neither their name nor their title is told
_LETTERS = re.compile(r"\b(gmail|inbox|posteingang|outlook|proton ?mail|tuta(nota)?|roundcube|webmail|e-?mails?|whatsapp|telegram|messenger|signal|discord|slack|messages|nachrichten|direct message|log ?in|sign ?in|anmelden|password|passwort|2fa|online-?banking|sparkasse|volksbank|n26|revolut|wallet)\b", re.I)
_BROWSER = re.compile(r"\s+[-—–|]\s+(mozilla firefox|firefox|google chrome|chromium|brave|zen( browser)?|librewolf|vivaldi|opera|microsoft.? edge|visual studio code|vscodium|code - oss)\s*$", re.I)


def yours(cls, title=''):
    """mail and messages: a program for them, or a page"""
    return kind(cls) in MINE or bool(_LETTERS.search(title or ''))


def plain(title, most=80):
    """a window's title or a song as it may be told: short, on one line, without your user name, addresses or long numbers; '' if it
    is better left out"""
    t = re.sub(r'[\x00-\x1f\x7f<>\[\]{}"“”]+', ' ', title or '')
    if _LETTERS.search(t) or store.SECRET.search(t):
        return ''
    t = _BROWSER.sub('', t.replace(os.path.expanduser('~'), '~'))
    user = os.path.basename(os.path.expanduser('~'))
    t = re.sub(r'\S+@\S+', ' ', t)               # (an address; user@host in a terminal)
    t = re.sub(rf'\b{re.escape(user)}\b', ' ', t) if user else t
    t = re.sub(r'\b[\w-]*\d{6,}[\w-]*\b|https?://\S+', ' ', t)
    t = re.sub(r'\s+', ' ', re.sub(r'^\s*\(\d+\)', '', t)).strip(' :-—|')
    return t if len(t) <= most else t[:most].rsplit(' ', 1)[0] + '...'
