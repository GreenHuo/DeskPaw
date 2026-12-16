"""Create an offline browser preview of the DeskPaw Cubism model."""

import base64
import hashlib
import json
import sys
import urllib.request
import webbrowser
from pathlib import Path

from deskpaw.core.resources import asset_path

CORE_URL = "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js"
CORE_SHA256 = "25ae938cb4fe282ce189b357bcc97e603d1e1f7ec78bf04150d401c23cdc792f"


def build_preview(destination: Path, cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    core_path = cache / "deskpaw-cubismcore.min.js"
    core = core_path.read_bytes() if core_path.is_file() else b""
    if hashlib.sha256(core).hexdigest() != CORE_SHA256:
        with urllib.request.urlopen(CORE_URL, timeout=30) as response:
            core = response.read()
        if hashlib.sha256(core).hexdigest() != CORE_SHA256:
            raise ValueError("下载的 Cubism Core 与试验版验证的版本不一致")
        core_path.write_bytes(core)
    assets = asset_path("live2d")
    manifest = json.loads((assets / "DeskPaw.model3.json").read_text())
    refs = manifest["FileReferences"]

    def encode(filename: str) -> str:
        return base64.b64encode((assets / filename).read_bytes()).decode("ascii")

    page = (assets / "preview.html").read_text(encoding="utf-8")
    page = page.replace("/*CUBISM_CORE*/", core.decode("utf-8"))
    page = page.replace("__MOC__", encode(refs["Moc"]))
    page = page.replace("__TEXTURE__", encode(refs["Textures"][0]))
    destination.write_text(page, encoding="utf-8")


def main() -> int:
    from PySide6.QtCore import QStandardPaths

    cache = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
    cache = cache / "DeskPaw" / "live2d"
    bundled = Path(sys.prefix) / "share/deskpaw"
    try:
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / "DeskPaw.html"
        build_preview(path, bundled if (bundled / "deskpaw-cubismcore.min.js").is_file() else cache)
        if not webbrowser.open(path.as_uri()):
            print(path)
        return 0
    except (OSError, ValueError) as exc:
        print(f"Live2D 预览启动失败：{exc}", file=sys.stderr)
        return 1
