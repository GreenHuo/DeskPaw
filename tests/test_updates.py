"""Offline tests for release discovery, redirect policy and download integrity."""

import hashlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from deskpaw.services import updates

API = "https://api.github.com/repos/GreenHuo/DeskPaw/releases/latest"
URL = "https://github.com/GreenHuo/DeskPaw/releases/download/v0.10.0/DeskPaw-Setup-x64.exe"
CONTENT = b"MZ" + bytes(160_000)
RELEASE = updates.Release(
    "0.10.0", "小八更新啦", len(CONTENT), hashlib.sha256(CONTENT).hexdigest(), URL
)


def metadata(**changes):
    return dict(
        {
            "tag_name": "v0.10.0",
            "body": RELEASE.notes,
            "draft": False,
            "prerelease": False,
            "assets": [
                {"name": "DeskPaw-Windows-x64.zip"},
                {
                    "name": "DeskPaw-Setup-x64.exe",
                    "state": "uploaded",
                    "size": RELEASE.size,
                    "digest": f"sha256:{RELEASE.sha256}",
                    "browser_download_url": URL,
                },
            ],
        },
        **changes,
    )


class UpdateCheckTests(unittest.TestCase):
    def setUp(self):
        opener = patch.object(updates, "build_opener")
        self.open = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def check(self, data, version="0.9.9"):
        self.open.return_value = io.BytesIO(json.dumps(data).encode())
        return updates.check_for_update(version)

    def test_only_newer_stable_numeric_versions_use_exact_installer(self):
        self.assertEqual(self.check(metadata()), RELEASE)
        request = self.open.call_args.args[0]
        self.assertEqual(request.full_url, API)
        self.assertTrue(request.get_header("User-agent"))
        self.assertGreater(self.open.call_args.kwargs["timeout"], 0)
        for current in ["0.10.0", "0.11.0", "1.0.0"]:
            self.assertIsNone(self.check(metadata(), current))
        for invalid in ("0.10.0", "v0.10", "v0.10.0-rc.1", "v0.10.0/file", "v0.010.0", None):
            self.assertIsNone(self.check(metadata(tag_name=invalid)))
        self.assertIsNone(self.check(metadata(draft=True)))
        self.assertIsNone(self.check(metadata(prerelease=True)))
        self.assertEqual(self.check(metadata(body=None)).notes, "")

    def test_invalid_or_missing_installer_never_proposed(self):
        for attributes in (
            {"name": "other.exe"},
            {"state": "starter"},
            {"size": 0},
            {"size": True},
            {"size": 512 * 1024 * 1024 + 1},
            {"digest": None},
            {"digest": RELEASE.sha256},
            {"digest": "sha256:" + "x" * 64},
            {"browser_download_url": URL.replace("v0.10.0", "v0.1.0")},
            {"browser_download_url": URL.replace("GreenHuo", "someone")},
            {"browser_download_url": URL.replace("https:", "http:")},
        ):
            data = metadata()
            data["assets"][1].update(attributes)
            with self.subTest(attributes=attributes), self.assertRaises(updates.UpdateError):
                self.check(data)
        with self.assertRaises(updates.UpdateError):
            self.check(metadata(assets=[]))

    def test_unavailable_and_malformed_responses(self):
        self.open.side_effect = HTTPError(API, 404, "", {}, None)
        self.assertIsNone(updates.check_for_update("0.9.0"))
        for error in (HTTPError(API, 403, "", {}, None), TimeoutError()):
            self.open.side_effect = error
            with self.assertRaises(updates.UpdateError):
                updates.check_for_update("0.9.0")
        self.open.side_effect = None
        for body in (b"bad JSON", b"null", b"x" * (updates.MAX_METADATA + 1)):
            self.open.return_value = io.BytesIO(body)
            with self.assertRaises(updates.UpdateError):
                updates.check_for_update("0.9.0")

    def test_redirects_are_restricted_to_https_github_assets(self):
        redirects = updates._AssetRedirects()
        allowed = "https://release-assets.githubusercontent.com/github-production-release-asset/1"
        req = redirects.redirect_request(Request(URL), io.BytesIO(), 302, "", {}, allowed)
        self.assertEqual(req.full_url, allowed)
        for source, target in (
            (API, allowed),
            (URL, "http://release-assets.githubusercontent.com/file"),
            (URL, "https://release-assets.githubusercontent.com.evil.example/file"),
            (URL, "https://evil.example@objects.githubusercontent.com/file"),
            (URL, "https://objects.githubusercontent.com:123/file"),
            (URL, "file:///tmp/app.exe"),
        ):
            with self.subTest(target=target), self.assertRaises(updates.UpdateError):
                redirects.redirect_request(Request(source), io.BytesIO(), 302, "", {}, target)


class UpdateDownloadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "DeskPaw-Setup-x64.exe"
        self.progress = []
        request = patch.object(updates, "_request")
        self.request = request.start()
        self.addCleanup(request.stop)

    def download(self, data=CONTENT, release=RELEASE, cancelled=lambda: False):
        self.request.return_value = io.BytesIO(data)
        updates.download_update(release, self.path, self.progress.append, cancelled)

    def test_progress_reaches_100_after_verification(self):
        self.download()
        self.request.assert_called_once_with(URL)
        self.assertEqual(self.path.read_bytes(), CONTENT)
        self.assertEqual(self.progress, sorted(set(self.progress)))
        self.assertEqual(self.progress[0], 0)
        self.assertGreater(len(self.progress), 2)
        self.assertEqual(self.progress[-1], 100)

    def test_cancel_before_and_during_transfer(self):
        with self.assertRaises(updates.UpdateCancelled):
            self.download(cancelled=lambda: True)
        self.request.assert_not_called()
        with self.assertRaises(updates.UpdateCancelled):
            self.download(cancelled=lambda: any(self.progress))
        self.assertFalse(self.path.exists())
        self.assertNotIn(100, self.progress)

    def test_truncated_oversized_or_tampered_files_are_removed(self):
        for data in (CONTENT[:-1], CONTENT + b"X", b"XX" + CONTENT[2:]):
            with self.assertRaises(updates.UpdateError):
                self.download(data)
            self.assertFalse(self.path.exists())
            self.assertNotIn(100, self.progress)

    def test_raw_release_cannot_bypass_validation(self):
        for change in (
            {"url": "https://example.com/app.exe"},
            {"version": "0.10.0/../nightly"},
            {"sha256": "abc"},
            {"size": -1},
        ):
            with self.assertRaises(updates.UpdateError):
                self.download(release=replace(RELEASE, **change))
        self.request.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_network_failure_and_existing_file(self):
        self.request.side_effect = TimeoutError()
        with self.assertRaises(updates.UpdateError):
            self.download()
        self.assertFalse(self.path.exists())
        self.request.side_effect = None
        self.path.write_bytes(b"existing file")
        with self.assertRaises(updates.UpdateError):
            self.download()
        self.assertEqual(self.path.read_bytes(), b"existing file")

    def test_cancellation_during_blocked_read_cleans_partial_file(self):
        interrupted = False

        class BrokenStream(io.BytesIO):
            def read1(self, size):
                nonlocal interrupted
                if self.tell():
                    interrupted = True
                    raise TimeoutError
                return super().read1(size)

        self.request.return_value = BrokenStream(CONTENT)
        with self.assertRaises(updates.UpdateCancelled):
            updates.download_update(RELEASE, self.path, self.progress.append, lambda: interrupted)
        self.assertTrue(any(self.progress))
        self.assertFalse(self.path.exists())
