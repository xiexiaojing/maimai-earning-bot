#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看看活动相关的事今天做了没有，每天报一次。

判据一律取「页面上已成事实」，不看本机账本——因为账本只记本机做的，
别处（手机 App、你自己手动）做的它一个字都不会有。

**能查到的和查不到的要说清**：
- 发帖：你能从主页动态列表里看到时间，算得清
- 神评打卡：合集页当期帖里有没有你的评论
- 阅读量、积分、抽奖次数：网页端根本拿不到（接口回空用户、页面显示 0 是默认值），
  报告里照实说，不拿「发了帖」冒充「参加了活动」
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import date
from pathlib import Path


from .config import require_profile_id, require_real_name
from .notify import notify
from .session import PROFILE_ROOT, REAL_UA, profile_lock

log = logging.getLogger("maimai_bot.activity_watch")

_DIR = Path(__file__).resolve().parent.parent
STATE = _DIR / "activity_watch_state.json"


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(s: dict):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def reported_today(s: dict) -> bool:
    return s.get("last_report") == date.today().isoformat()


def count_today_posts(page) -> int:
    """数你今天发了几条动态：主页动态列表接口直接给发布时间（unix 秒）。"""
    dstu = require_profile_id()
    today = date.today()
    page.goto(f"https://maimai.cn/profile/detail?dstu={dstu}",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    for _ in range(2):
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(2000)
    try:
        txt = page.evaluate("document.body.innerText") or ""
    except Exception:
        txt = ""
    # 时间以「今天 HH:MM」「x 小时前」「x 分钟前」显示
    import re
    n = len(re.findall(r"今天\s*\d{1,2}:\d{2}", txt)) + len(re.findall(r"\d+\s*(?:分钟|小时)前", txt))
    return n


def run() -> int:
    s = load_state()
    if reported_today(s):
        log.info("今天已经报过")
        return 0
    # 20 点后再报：早报会把「还没做」误报成「断了」
    import datetime
    if datetime.datetime.now().hour < 20:
        log.info("还没到 20 点，等晚上再报")
        return 0

    lines = [f"【{date.today().isoformat()} 脉脉活动日检】"]
    from playwright.sync_api import sync_playwright
    with profile_lock("maimai", wait=120), sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_ROOT / "maimai"), headless=True,
            viewport={"width": 1500, "height": 1100}, user_agent=REAL_UA)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                n = count_today_posts(page)
                lines.append(f"· 今天发帖：约 {n} 条（从主页动态看到的数量，含别处发的）")
            except Exception as e:
                lines.append(f"· 今天发帖：没查到（{str(e)[:60]}）")
        finally:
            ctx.close()
    lines.append("· 阅读量 / 积分 / 抽奖次数：网页端拿不到，要看只能开 App")
    notify("脉脉活动日检", " ".join(lines))
    s["last_report"] = date.today().isoformat()
    save_state(s)
    return 0


def main() -> int:
    return run()


if __name__ == "__main__":
    sys.exit(main())
