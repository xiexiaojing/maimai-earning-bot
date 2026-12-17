#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""脉脉的浏览器会话管理：profile 互斥锁、无头开关、用户代理。

原始代码里这些和「评论自动回复」那个大模块混在一起，这里剥出来单独一份，
让抓活动、发帖、盯梢这些脚本不用拖着一个 1200 行的庞然大物才能起一个浏览器。
"""
from __future__ import annotations

import fcntl
import os
import time
from pathlib import Path

PROFILE_ROOT = Path(os.getenv("MAIMAI_PROFILE_ROOT") or (Path.home() / ".maimai-bot-profiles"))
PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

# 真正的浏览器窗口开关。多数人跑服务器/定时任务，默认无头。
MAIMAI_HEADFUL = os.getenv("MAIMAI_HEADFUL", "0").lower() not in ("0", "false", "no", "")

REAL_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


class ProfileBusy(RuntimeError):
    """浏览器 profile 被另一个进程占着。

    **这不是登录失效**。脉脉用的是 persistent profile，同一个目录同一时刻只能被
    一个进程打开；第二个进程撞上时的现象是「未登录」，极容易被误判成会话过期。
    """


def profile_lock(platform: str = "maimai", wait: float = 0):
    """占用某个平台的浏览器 profile。用法：with profile_lock(): ...

    拿不到锁抛 ProfileBusy；`wait` 是最多等多少秒（定时任务用默认的 0，
    撞上就跳过，下一轮自然补）。注意：macOS/Linux 有效，Windows 上 fcntl 不可用。
    """
    lock_path = PROFILE_ROOT / f".{platform}.lock"

    class _Lock:
        def __enter__(self):
            self.fh = open(lock_path, "w")
            deadline = time.time() + max(0.0, wait)
            while True:
                try:
                    fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.time() >= deadline:
                        self.fh.close()
                        raise ProfileBusy(
                            f"{platform} 的浏览器 profile 正被另一个进程占用。"
                            f"这不是登录失效——同一个 profile 同一时刻只能开一次。"
                        )
                    time.sleep(3)
            self.fh.write(str(os.getpid()))
            self.fh.flush()
            return self

        def __exit__(self, *a):
            fcntl.flock(self.fh, fcntl.LOCK_UN)
            self.fh.close()
            return False

    return _Lock()
