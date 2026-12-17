#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑一轮：登录态预检 → 抓活动 → 发帖 → 日检。

云上/服务器用 cron 或 systemd timer 定时拉起这个脚本就行。
"""
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("maimai_bot.chain")

PY = sys.executable
_DIR = Path(__file__).resolve().parent.parent


def _mod(name: str) -> list[str]:
    return [PY, "-m", f"maimai_bot.{name}"]


STEPS = [
    ("抓活动", _mod("earn_watch")),
    ("发活动帖", _mod("topic_post")),
    ("日检", _mod("activity_watch")),
]


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    rc = 0
    for name, cmd in STEPS:
        print(f"\n===== [{name}] =====", flush=True)
        try:
            r = subprocess.run(cmd, cwd=str(_DIR), timeout=1800)
            print(f"[{name}] exit={r.returncode}", flush=True)
            rc = rc or r.returncode
        except subprocess.TimeoutExpired:
            print(f"[{name}] 超时 30 分钟，跳过", flush=True)
            rc = rc or 1
        except Exception as e:
            print(f"[{name}] 失败：{e}", flush=True)
            rc = rc or 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
