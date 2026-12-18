import unittest

from core.win_input import _is_supported_game_title


class SupportedGameTitleTests(unittest.TestCase):
    def test_accepts_lunar_client_window_title(self):
        self.assertTrue(_is_supported_game_title("Lunar Client (1.8.9-4c763b4/master)"))

    def test_accepts_minecraft_and_lwjgl_titles(self):
        self.assertTrue(_is_supported_game_title("Minecraft 1.8.9"))
        self.assertTrue(_is_supported_game_title("LWJGL"))

    def test_rejects_unrelated_windows(self):
        self.assertFalse(_is_supported_game_title("AutoTellyBridge"))
        self.assertFalse(_is_supported_game_title("Chrome"))


if __name__ == "__main__":
    unittest.main()
