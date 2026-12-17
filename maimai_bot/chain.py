#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑一轮：登录态预检 → 抓活动 → 发帖 → 日检。

云上/服务器用 cron 或 systemd timer 定时拉起这个脚本就行。

**两件在服务器上才暴露出来的事**（2026-12-17 首次上云时踩的）：

1. **整条链必须互斥**。一轮要跑几分钟（抓活动要开浏览器翻几个会话），下一轮被
   timer 拉起来时，两个进程抢同一个浏览器 profile——第二进程的现象是
   「profile 被占用」然后静默跳过，**看起来是绿的，其实一个字都没干**。
   所以入口先拿一把整链锁，抢不到就退出，下一轮自然会再拉。
2. **登录态要预检**。脉脉的会话只活 24 小时左右，云上没人能坐在机器前扫码，
   所以开跑前先探一次；掉了就先把二维码推给你扫，续上了再跑后面的轮次。
   不预检的话，八轮全撞登录页，只会刷八条一样的失败通知。
"""
from __future__ import annotations

import fcntl
import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("maimai_bot.chain")

PY = sys.executable
_DIR = Path(__file__).resolve().parent.parent
LOCK = _DIR / ".chain.lock"


def _mod(name: str) -> list[str]:
    return [PY, "-m", f"maimai_bot.{name}"]


STEPS = [
    ("抓活动", _mod("earn_watch")),
    ("发活动帖", _mod("topic_post")),
    ("日检", _mod("activity_watch")),
]


def _login_alive() -> bool | None:
    """探一次登录态。True/False 是结论；None 是「探不出来，按还能用继续」。

    探不出来（网络抖、页面改版）时**不要**当成失效——那会让整条链停摆，
    而它只是没探到而已。
    """
    try:
        r = subprocess.run([PY, "-m", "maimai_bot.login", "--check"],
                           cwd=str(_DIR), timeout=300,
                           capture_output=True, text=True)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        low = out.lower()
        if "已登录" in out or "登录态有效" in out:
            return True
        if "未登录" in out or "失效" in out or "expired" in low:
            return False
        print(f"[预检] 判不出来，按登录态可用继续跑：{out[-200:]}", flush=True)
        return None
    except Exception as e:
        print(f"[预检] 探测本身出错，按可用继续跑：{e}", flush=True)
        return None


def _renew_login() -> bool:
    """登录态没了就走扫码续登（二维码推钉钉/飞书），等她扫。"""
    print("\n===== [登录续登] =====", flush=True)
    try:
        r = subprocess.run([PY, "-m", "maimai_bot.login", "--renew"],
                           cwd=str(_DIR), timeout=1800)
        print(f"[登录续登] exit={r.returncode}", flush=True)
        return r.returncode == 0
    except Exception as e:
        print(f"[登录续登] 失败：{e}", flush=True)
        return False


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    rc = 0

    # 整链互斥：抢不到锁就退出，别跟上一轮抢同一个浏览器 profile。
    lock_fh = open(LOCK, "w")
    try:
        fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("[互斥] 上一轮还在跑，本轮直接退出（下一轮会再拉）", flush=True)
        return 0
    lock_fh.write(str(os.getpid()))
    lock_fh.flush()

    # 登录态预检。**必须在整链锁里面**：探测本身要开浏览器。
    if _login_alive() is False:
        if not _renew_login():
            print("[预检] 续登没成功，本轮跳过", flush=True)
            return 1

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
