"""What common programs are, by the class of their window, so that "kitty" is a terminal to her and not a cat. Only the app you are
in is ever described to the model (docs/decisions.md); a private one never gets this far."""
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
