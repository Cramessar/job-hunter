"""Dark mode: colours follow the computer by default, and a remembered Light/Dark choice overrides them."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jobhunter import web  # noqa: E402


class ThemeTests(unittest.TestCase):
    def test_both_ways_of_turning_dark_on(self):
        css = web.CSS
        self.assertIn("@media (prefers-color-scheme:dark){:root:not([data-theme=light]){", css)
        self.assertIn(":root[data-theme=dark]{", css)
        self.assertIn("color-scheme:dark", css)
        self.assertIn(":root[data-theme=dark] #tourhole{", css)

    def test_every_colour_name_has_a_dark_value(self):
        names = lambda s: {kv.split(":")[0] for kv in s.split(";") if kv.startswith("--")}
        self.assertEqual(names(web.LIGHT), names(web.DARK))

    def test_menu_and_saved_choice_on_every_page(self):
        page = web.shell("Job Hunter", "<p>hi</p>", search=False)
        head = page.split("</head>")[0]
        self.assertIn("localStorage.getItem(K)", head)  # applied before the page is drawn
        self.assertIn('id="jh-theme"', page)


if __name__ == "__main__":
    unittest.main()
