"""Discover and verify stable Windows installers from DeskPaw's GitHub releases."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPOSITORY = "GreenHuo/DeskPaw"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
INSTALLER = "DeskPaw-Setup-x64.exe"
MAX_SIZE = 512 * 1024 * 1024
MAX_METADATA = 1024 * 1024
_ASSET_HOSTS = {
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
}
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")


class UpdateError(RuntimeError):
    """An error safe to display to the user."""


class UpdateCancelled(UpdateError):
    """A download was cancelled by the user."""


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    size: int
    sha256: str
    url: str


class _AssetRedirects(HTTPRedirectHandler):
    """Allow GitHub's installer redirect, never redirects of the metadata API."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if req.full_url == LATEST or target.scheme != "https" or target.netloc not in _ASSET_HOSTS:
            fp.close()
            raise UpdateError("更新地址重定向到了不受信任的服务器")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url: str):
    headers = {"User-Agent": "DeskPaw-Updater"}
    if url == LATEST:
        headers["Accept"] = "application/vnd.github+json"
    return build_opener(_AssetRedirects()).open(
        Request(url, headers=headers), timeout=10 if url == LATEST else 30
    )


def _validate(release: Release) -> None:
    if (
        not isinstance(release.version, str)
        or not _VERSION.fullmatch(release.version)
        or release.url
        != f"https://github.com/{REPOSITORY}/releases/download/v{release.version}/{INSTALLER}"
    ):
        raise UpdateError("安装包地址与 DeskPaw 官方版本不符")
    if type(release.size) is not int or not 0 < release.size <= MAX_SIZE:
        raise UpdateError("安装包大小无效")
    if not isinstance(release.sha256, str) or not re.fullmatch("[0-9a-f]{64}", release.sha256):
        raise UpdateError("安装包缺少有效的 SHA-256 校验值")


def check_for_update(current_version: str) -> Release | None:
    """Return a newer, stable release. A repository without releases returns 404."""
    if not _VERSION.fullmatch(current_version):
        raise UpdateError("当前版本号格式无效")
    try:
        with _request(LATEST) as response:
            body = response.read(MAX_METADATA + 1)
        if len(body) > MAX_METADATA:
            raise UpdateError("更新信息过大")
        data = json.loads(body)
    except HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return None
        raise UpdateError(f"无法获取更新信息（HTTP {exc.code}），请稍后重试") from exc
    except (HTTPException, OSError) as exc:
        raise UpdateError("无法连接 GitHub，请检查网络后重试") from exc
    except (ValueError, RecursionError) as exc:
        raise UpdateError("无法读取更新信息") from exc

    if not isinstance(data, dict):
        raise UpdateError("更新信息格式无效")
    tag = data.get("tag_name")
    if (
        data.get("draft") is not False
        or data.get("prerelease") is not False
        or not isinstance(tag, str)
        or not tag.startswith("v")
        or not _VERSION.fullmatch(tag[1:])
    ):
        return None
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, current_version.split("."))):
        return None

    assets = data.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("更新信息缺少安装包列表")
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == INSTALLER]
    if len(matches) != 1 or matches[0].get("state") != "uploaded":
        raise UpdateError("新版 Windows 安装包尚未就绪，请稍后重试")
    asset = matches[0]
    digest = asset.get("digest")
    notes = data.get("body")
    release = Release(
        version,
        notes.strip() if isinstance(notes, str) else "",
        asset.get("size"),
        digest[7:].lower() if isinstance(digest, str) and digest.startswith("sha256:") else "",
        asset.get("browser_download_url"),
    )
    _validate(release)
    return release


def download_update(
    release: Release,
    destination: Path,
    progress: Callable[[int], None],
    cancelled: Callable[[], bool],
) -> None:
    """Write to an unused path in the caller's private staging directory."""

    def ensure_active() -> None:
        if cancelled():
            raise UpdateCancelled("已取消下载")

    _validate(release)
    digest = hashlib.sha256()
    received = percent = 0
    created = complete = False
    ensure_active()
    try:
        with _request(release.url) as response, destination.open("xb") as output:
            created = True
            progress(0)
            while True:
                ensure_active()
                chunk = response.read1(64 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > release.size:
                    raise UpdateError("安装包超过预期大小")
                digest.update(chunk)
                output.write(chunk)
                current = min(99, received * 100 // release.size)
                if current != percent:
                    progress(current)
                    percent = current
        ensure_active()
        if received != release.size or digest.hexdigest() != release.sha256:
            raise UpdateError("安装包校验失败，请重新下载")
        progress(100)
        complete = True
    except HTTPError as exc:
        exc.close()
        ensure_active()
        raise UpdateError(f"无法下载安装包（HTTP {exc.code}），请稍后重试") from exc
    except (OSError, HTTPException, ValueError) as exc:
        ensure_active()
        raise UpdateError("下载失败，请检查网络和磁盘空间后重试") from exc
    finally:
        if created and not complete:
            with suppress(OSError):
                destination.unlink()
