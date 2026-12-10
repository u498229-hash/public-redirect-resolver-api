import unittest

from app import _extract_client_redirect


class RedirectParserTests(unittest.TestCase):
    def test_ignores_commented_out_example_redirect(self):
        html = '''
        <html><body><script>
          /* URL change */
          // window.location.href = "https://example.com/final-page";
        </script></body></html>
        '''
        self.assertIsNone(_extract_client_redirect(html, "https://site.example/article/"))

    def test_ignores_block_commented_redirect(self):
        html = '''<script>
          /* window.location = "https://example.com/not-active"; */
        </script>'''
        self.assertIsNone(_extract_client_redirect(html, "https://site.example/"))

    def test_resolves_active_literal_assignment(self):
        html = '''<script>
          // this comment is ignored
          window.location.href = "/real-destination";
        </script>'''
        self.assertEqual(
            _extract_client_redirect(html, "https://site.example/start/"),
            ("https://site.example/real-destination", "js_location_assignment"),
        )

    def test_resolves_active_replace_with_absolute_url(self):
        html = '''<script>window.location.replace('https://destination.example/path');</script>'''
        self.assertEqual(
            _extract_client_redirect(html, "https://site.example/"),
            ("https://destination.example/path", "js_location_replace"),
        )

    def test_does_not_treat_double_slashes_in_string_as_comment(self):
        html = '''<script>const keep = "https://assets.example/file"; location.assign("https://destination.example/");</script>'''
        self.assertEqual(
            _extract_client_redirect(html, "https://site.example/"),
            ("https://destination.example/", "js_location_assign"),
        )

    def test_meta_refresh_still_works(self):
        html = '''<meta http-equiv="refresh" content="0; URL='/next'">'''
        self.assertEqual(
            _extract_client_redirect(html, "https://site.example/start"),
            ("https://site.example/next", "meta_refresh"),
        )


if __name__ == "__main__":
    unittest.main()
