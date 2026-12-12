# -*- coding: utf-8 -*-
"""版本化 JSON 存储的写互斥锁（P4 对抗审计修复的共享工具）。

修复模式：两个写者同时"读 v_n → 写 v_n+1"，后者 replace() 覆盖前者
（丢更新窗口）。O_EXCL 独占锁文件串行化临界区；持锁者崩溃时超时强收，
不永久死锁。跨平台（仅依赖 os.O_CREAT|O_EXCL）。
"""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path

__all__ = ["store_lock"]

_LOCK_TIMEOUT_S = 10.0


@contextmanager
def store_lock(root: Path, lock_name: str = ".write.lock",
               timeout_s: float = _LOCK_TIMEOUT_S):
    """目录级写锁。用法：

        with store_lock(store_root):
            cur = store.latest_version()
            ... write v_{cur+1} ...
    """
    root.mkdir(parents=True, exist_ok=True)
    lock = root / lock_name
    deadline = time.time() + timeout_s
    fd = None
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.time() > deadline:
                try:
                    lock.unlink()      # 超时强收：崩溃残留锁不永久死锁
                except OSError:
                    pass
                deadline = time.time() + timeout_s
                continue
            time.sleep(0.02)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            lock.unlink()
        except OSError:
            pass
