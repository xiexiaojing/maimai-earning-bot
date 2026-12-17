#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登录态检查 + 扫码续登。

脉脉的会话通常 24 小时就失效（cookie 看着没过期也没用，服务端到点不认）。
在没有屏幕的机器上，续登只能靠把二维码截图送到手机上扫。
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path


from .config import HOME_URL, LOGIN_URL, QR_PUBLIC_DIR, QR_PUBLIC_URL, require_profile_id, require_real_name
from .notify import notify
from .session import MAIMAI_HEADFUL, PROFILE_ROOT, REAL_UA, profile_lock

log = logging.getLogger("maimai_bot.login")

QR_TTL = 110          # 二维码大约两分钟过期
POLL = 5
MAX_ROUNDS = 3


def logged_in(page) -> bool:
    """判据用**你自己的主页**：显示别人的推荐页会恒真，拿它判就是假绿。"""
    dstu = require_profile_id()
    real = require_real_name()
    page.goto(f"https://maimai.cn/profile/detail?dstu={dstu}",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    txt = page.evaluate("document.body.innerText") or ""
    return ("/platform/login" not in page.url) and (real in txt) and ("未登录" not in txt)


def _qr_canvas(page):
    try:
        el = page.locator("canvas").first
        if el.count() and el.is_visible():
            box = el.bounding_box()
            if box and box["width"] > 90 and box["height"] > 90:
                return el
    except Exception:
        pass
    return None


def shoot_qr(page, shot: Path) -> str:
    """登录页默认停在手机号+验证码那一屏，要点右上角图标才切到扫码。"""
    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(5000)
    if _qr_canvas(page) is None:
        try:
            sw = page.locator("div.p-login-switch.qrcode").first
            if sw.count() and sw.is_visible():
                sw.click()
                page.wait_for_timeout(4000)
        except Exception as e:
            log.warning("点不动「切到扫码」：%s", str(e)[:80])
    el = _qr_canvas(page)
    if el is not None:
        el.screenshot(path=str(shot))
        return "二维码"
    page.screenshot(path=str(shot), full_page=False)
    return "整页兜底"


def publish_qr(shot: Path) -> str:
    """把二维码放到能被手机打开的地址，返回 URL。

    钉钉自定义机器人只能发文本，所以要一个 http 地址。目录名建议带随机串，
    别让人猜得到。没配就返回空串，调用方退回只发文字。
    """
    if not QR_PUBLIC_DIR or not QR_PUBLIC_URL:
        return ""
    try:
        dest = Path(QR_PUBLIC_DIR)
        dest.mkdir(parents=True, exist_ok=True)
        name = time.strftime("qr-%Y%m%d-%H%M%S.png")
        (dest / name).write_bytes(shot.read_bytes())
        for old in sorted(dest.glob("qr-*.png"))[:-3]:
            try:
                old.unlink()
            except OSError:
                pass
        return f"{QR_PUBLIC_URL}/{name}"
    except Exception as e:
        log.warning("二维码发布失败：%s", str(e)[:120])
        return ""


def renew(dry_run: bool = False) -> int:
    shot = PROFILE_ROOT / "maimai_login_qr.png"
    headless = not MAIMAI_HEADFUL
    from playwright.sync_api import sync_playwright
    with profile_lock("maimai", wait=600), sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_ROOT / "maimai"), headless=headless,
            viewport={"width": 1400, "height": 1000}, user_agent=REAL_UA)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            if logged_in(page):
                log.info("登录态还在，不用扫码")
                return 0
            for rnd in range(1, MAX_ROUNDS + 1):
                where = shoot_qr(page, shot)
                log.info("第 %d 轮二维码（%s）→ %s", rnd, where, shot)
                if dry_run:
                    return 0
                url = publish_qr(shot)
                msg = f"脉脉登录态过期，用手机扫码（第 {rnd}/{MAX_ROUNDS} 张，约两分钟失效）"
                notify("脉脉续登", msg, url)
                deadline = time.monotonic() + QR_TTL
                while time.monotonic() < deadline:
                    time.sleep(POLL)
                    if logged_in(page):
                        log.info("扫码成功")
                        notify("脉脉续登", "扫码成功，这台机器接着干活了")
                        return 0
            notify("脉脉续登", f"{MAX_ROUNDS} 张都没人扫，活动这轮停着")
            return 1
        finally:
            ctx.close()


def check() -> int:
    """只探登录态，不改任何东西。退出码 0＝已登录，2＝未登录。

    输出用固定措辞（"已登录" / "未登录"），chain.py 靠它判断，别改成别的说法。
    """
    from playwright.sync_api import sync_playwright
    with profile_lock("maimai", wait=300), sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_ROOT / "maimai"), headless=True,
            viewport={"width": 1400, "height": 1000}, user_agent=REAL_UA)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            ok = logged_in(page)
        finally:
            ctx.close()
    print("已登录" if ok else "未登录")
    return 0 if ok else 2


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只探登录态")
    ap.add_argument("--renew", action="store_true", help="登录态没了就扫码续登")
    ap.add_argument("--dry-run", action="store_true", help="只截二维码不发通知")
    args = ap.parse_args()
    if args.check:
        return check()
    return renew(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
