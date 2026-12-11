import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class FinalUrlResponseTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch("app._resolve", return_value={"final_url": "https://destination.example/path?x=1"})
    def test_get_returns_only_final_url_as_plain_text(self, _resolve):
        response = self.client.get("/bypass", params={"url": "https://short.example/code"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "https://destination.example/path?x=1")
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))

    @patch("app._resolve", return_value={"final_url": "https://destination.example/path?x=1"})
    def test_post_returns_only_final_url_as_plain_text(self, _resolve):
        response = self.client.post("/bypass", json={"url": "https://short.example/code"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "https://destination.example/path?x=1")
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))


if __name__ == "__main__":
    unittest.main()
