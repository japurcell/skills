import unittest

from theme_settings import ThemeSettings


class ThemeSettingsTests(unittest.TestCase):
    def test_selected_theme_is_remembered(self):
        settings = ThemeSettings()
        settings.select_theme("dark")
        self.assertEqual(settings.theme, "dark")
