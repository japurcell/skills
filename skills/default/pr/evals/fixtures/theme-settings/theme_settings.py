class ThemeSettings:
    def __init__(self):
        self._theme = "light"

    @property
    def theme(self):
        return self._theme

    def select_theme(self, theme):
        self._theme = theme
