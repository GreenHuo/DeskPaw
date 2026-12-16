"""Keep one desktop pet process per user configuration directory."""

from pathlib import Path

from PySide6.QtCore import QLockFile


def acquire_instance_lock(path: Path) -> QLockFile | None:
    """Return an owned lock, or None if another desktop application owns it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    # A pet can run for days. Only a dead owner, never the file's age, makes
    # its lock stale; Qt also recovers locks left by a crashed process.
    lock.setStaleLockTime(0)
    if lock.tryLock(0):
        return lock
    if lock.error() == QLockFile.LockError.LockFailedError:
        return None
    raise OSError(f"无法创建 DeskPaw 启动锁：{path}（{lock.error().name}）")
