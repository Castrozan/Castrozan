import unittest
from unittest.mock import patch

from github_pages import (
    TransientGitHubError,
    is_transient_github_page,
    open_github_page,
    wait_for_github_page,
)


UNICORN = {
    "url": "https://github.com/Castrozan/Castrozan/blob/sha/preview/scene/back.md",
    "title": "Unicorn! · GitHub",
    "ready": "complete",
    "text": (
        "We're having a really bad day.\n\n"
        "The Unicorns have taken over. We're doing our best to get them "
        "under control and get GitHub back up and running.\n\n"
        "Contact Support — GitHub Status — @githubstatus"
    ),
}

READY_STATE = {
    "url": "https://github.com/Castrozan/Castrozan/blob/sha/preview/scene/back.md",
    "title": "back.md · GitHub",
    "ready": "complete",
    "text": "Ambient Canvas",
}

NOT_FOUND = {
    "url": "https://github.com/Castrozan/Castrozan/blob/sha/missing.md",
    "title": "Page not found · GitHub",
    "ready": "complete",
    "text": "Find code, projects, and people on GitHub",
}


class ScriptedChrome:
    def __init__(self, pages):
        self.pages = list(pages)
        self.index = -1
        self.navigations = []

    def request(self, method, parameters=None):
        if method == "Page.navigate":
            self.navigations.append(parameters["url"])
            self.index += 1

    def evaluate(self, expression):
        page = self.pages[self.index]
        if "location.href" in expression:
            return UNICORN if page == "unicorn" else (
                NOT_FOUND if page == "missing" else READY_STATE
            )
        return page == "ready"


class GitHubPageTests(unittest.TestCase):
    def test_detects_github_unicorn_pages(self):
        self.assertTrue(is_transient_github_page(UNICORN))
        self.assertTrue(
            is_transient_github_page(
                {"title": "Whoa there!", "text": "You have exceeded a rate limit"}
            )
        )
        self.assertFalse(is_transient_github_page(READY_STATE))
        self.assertFalse(is_transient_github_page(NOT_FOUND))
        self.assertFalse(is_transient_github_page(None))

    def test_completed_unicorn_page_fails_immediately(self):
        chrome = ScriptedChrome(["unicorn"])
        chrome.request("Page.navigate", {"url": "https://github.com/example"})
        with (
            patch("github_pages.time.sleep") as sleep,
            self.assertRaises(TransientGitHubError) as raised,
        ):
            wait_for_github_page(
                chrome,
                "ready",
                "Published Markdown did not load",
                timeout=40,
            )
        self.assertIn("Unicorn!", str(raised.exception))
        sleep.assert_not_called()

    def test_retries_unicorn_pages_then_loads(self):
        chrome = ScriptedChrome(["unicorn", "unicorn", "ready"])
        with patch("github_pages.time.sleep") as sleep:
            open_github_page(
                chrome,
                "https://github.com/Castrozan/Castrozan/blob/sha/preview/scene/back.md",
                "ready",
                "Published Markdown did not load",
            )
        self.assertEqual(len(chrome.navigations), 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5, 10])

    def test_raises_after_retrying_persistent_unicorn_pages(self):
        chrome = ScriptedChrome(["unicorn"] * 6)
        with (
            patch("github_pages.time.sleep") as sleep,
            self.assertRaises(RuntimeError) as raised,
        ):
            open_github_page(
                chrome,
                "https://github.com/Castrozan/Castrozan/blob/sha/preview/scene/back.md",
                "ready",
                "Published Markdown did not load",
            )
        self.assertIn("Unicorn!", str(raised.exception))
        self.assertEqual(len(chrome.navigations), 6)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list], [5, 10, 20, 40, 40]
        )

    def test_does_not_retry_non_transient_failures(self):
        chrome = ScriptedChrome(["missing"])
        with (
            patch("github_pages.time.monotonic", side_effect=[0, 41]),
            patch("github_pages.time.sleep") as sleep,
            self.assertRaises(RuntimeError) as raised,
        ):
            open_github_page(
                chrome,
                "https://github.com/Castrozan/Castrozan/blob/sha/missing.md",
                "ready",
                "Published Markdown did not load",
                timeout=40,
            )
        self.assertIn("Page not found", str(raised.exception))
        self.assertNotIsInstance(raised.exception, TransientGitHubError)
        self.assertEqual(len(chrome.navigations), 1)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
