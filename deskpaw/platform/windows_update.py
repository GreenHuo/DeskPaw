"""Hand a verified Windows update to the per-user DeskPaw installer."""

from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

from deskpaw.services.updates import INSTALLER, Release, UpdateError

_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GreenHuo.DeskPaw_is1"


def packaged_windows() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def _cache() -> Path:
    root = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(root) / "DeskPaw" / "Updates"


def new_installer_path() -> Path:
    cache = _cache()
    cache.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="update-", dir=cache)) / INSTALLER


def clear_old_installers() -> None:
    """Only remove our own known filename, never arbitrary contents or linked directories."""
    with suppress(OSError):
        for folder in _cache().glob("update-*"):
            with suppress(OSError):
                if folder.is_symlink() or folder.resolve().parent != _cache().resolve():
                    continue
                (folder / INSTALLER).unlink(missing_ok=True)
                folder.rmdir()


def _is_installed(directory: Path) -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _UNINSTALL) as key:
            location, _ = winreg.QueryValueEx(key, "InstallLocation")
        return bool(location) and Path(location).resolve() == directory.resolve()
    except FileNotFoundError:
        return False


def _command(installer: Path, executable: Path) -> list[str]:
    if executable.name.lower() != "deskpaw.exe" or executable.is_symlink():
        raise UpdateError("请使用原文件名 DeskPaw.exe 启动，再尝试更新。")
    directory = executable.parent
    mode = "installed" if _is_installed(directory) else "portable"
    return [
        str(installer),
        "/SILENT",
        "/NORESTART",
        "/NOCLOSEAPPLICATIONS",
        "/NORESTARTAPPLICATIONS",
        f"/DIR={directory}",
        f"/DESKPAWUPDATE={mode}",
        "/DESKPAWRELAUNCH=1",
    ]


def launch_update(installer: Path, release: Release) -> None:
    """Recheck the bytes after the user has chosen when to restart."""
    if not packaged_windows():
        raise UpdateError("仅 Windows 打包版支持安装更新。")
    if (
        installer.name != INSTALLER
        or installer.is_symlink()
        or installer.parent.resolve().parent != _cache().resolve()
        or not installer.parent.name.startswith("update-")
        or installer.stat().st_size != release.size
    ):
        raise UpdateError("更新文件已变动，请重新下载。")
    with installer.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != release.sha256:
            raise UpdateError("更新文件校验失败，请重新下载。")

    args = _command(installer, Path(sys.executable))
    # PyInstaller's DLL search directory must not leak into the external installer.
    set_dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
    if not set_dll_directory(None):
        raise UpdateError("无法准备安装环境，请稍后重试。")
    try:
        subprocess.Popen(
            args,
            cwd=installer.parent,
            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
        )
    finally:
        set_dll_directory(sys._MEIPASS)
