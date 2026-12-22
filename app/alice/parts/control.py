"""What she does on the computer: apps, music, windows, pranks; the stop key; the log of what she did. (parts/__init__.py says how a part works.)"""


class Part:
    def __init__(self, host):
        self.host = host
        self.settings()

    def settings(self):
        self.pranks = self.host.settings['control']['pranks']
