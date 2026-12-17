"""Keep update tags, application metadata and the Windows installer in sync."""

import ast
import unittest
from pathlib import Path

from deskpaw import __version__


class ReleaseVersionTests(unittest.TestCase):
    def test_stable_version_fits_windows_version_fields(self):
        parts = __version__.split(".")
        self.assertEqual(len(parts), 3)
        for part in parts:
            self.assertRegex(part, r"^(0|[1-9][0-9]{0,4})$")
            self.assertLessEqual(int(part), 65535)

    def test_installer_and_executable_match_application_version(self):
        path = Path(__file__).resolve().parents[1] / "packaging" / "windows-version.txt"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        numbers, strings = {}, {}
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                continue
            if call.func.id == "FixedFileInfo":
                numbers = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
            elif call.func.id == "StringStruct":
                name, value = map(ast.literal_eval, call.args)
                strings[name] = value

        version = f"{__version__}.0"
        for key in ("filevers", "prodvers"):
            self.assertEqual(numbers[key], tuple(map(int, version.split("."))))
        for key in ("FileVersion", "ProductVersion"):
            self.assertEqual(strings[key], version)
