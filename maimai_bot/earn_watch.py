#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓「赚钱活动」：翻脉脉小助手会话，命中活动关键词就提醒。

脉脉的小助手账号会不定时推活动——话题发帖给现金、评论抽红包、连续打卡分奖池。
这些活动有周期，错过就白错过，所以让脚本替你翻，命中就通知。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
from pathlib import Path


from .notify import notify
from .session import PROFILE_ROOT, REAL_UA, profile_lock

log = logging.getLogger("maimai_bot.earn_watch")

_DIR = Path(__file__).resolve().parent.parent
STATE = _DIR / "earn_state.json"
DETAIL = _DIR / "earn_latest.md"

CHAT_URL = "https://maimai.cn/chat?fr=community_pc"

# 发活动的账号名。这类名字每过一阵就会多一个（官方换着号办活动），
# 靠模糊匹配（「小助手」这种）一定会漏——只能逐个核实后加进来。
DEFAULT_WATCH_CHATS = (
    "活动运营官", "创作者小助手", "脉脉社区小助手",
    "社区创作者小助理", "脉脉社区管家",
)

MONEY_WORDS = ("现金", "奖励", "红包", "激励", "约稿", "奖金", "补贴",
               "元", "创作", "话题", "活动", "打卡", "征文")
# 单个「元」「活动」太泛，必须和真正的奖励词同现才算赚钱信息
STRONG = ("现金", "奖励", "红包", "激励", "约稿", "奖金", "补贴")
TOPIC_RE = re.compile(r"https?://[^\s一-龥]+")

WATCH_CHATS = DEFAULT_WATCH_CHATS


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            log.warning("state 文件读坏了，当空的处理")
    return {}


def save_state(state: dict):
    state["seen"] = sorted(state.get("seen", []))[-500:]
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _notified_today(state: dict, key: str) -> bool:
    import datetime
    return state.get(key) == datetime.date.today().isoformat()


def _mark_notified(state: dict, key: str):
    import datetime
    state[key] = datetime.date.today().isoformat()
    save_state(state)


def visible_leaf_text(scope):
    return scope.evaluate(r"""() => {
      const out = [];
      for (const e of document.querySelectorAll('*')) {
        if (e.children.length) continue;
        const t = (e.textContent || '').trim();
        if (!t) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) continue;
        out.push({x: Math.round(r.x), y: Math.round(r.y), t: t});
      }
      return out;
    }""")


def enter_chat(page) -> bool:
    """进聊天页。别猜 URL——脉脉对猜 URL 有 WAF，入口靠直接打开聊天地址后再判登录态。"""
    page.goto(CHAT_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(9000)
    return "/platform/login" not in page.url


def open_chat(page, name: str) -> bool:
    """在左栏点开名为 name 的会话。每次都重新找坐标，列表会按最新消息重排。"""
    pos = page.evaluate(r"""(name) => {
        for (const e of document.querySelectorAll('*')) {
            if (e.children.length) continue;
            if ((e.textContent || '').trim() !== name) continue;
            const r = e.getBoundingClientRect();
            if (r.width > 0 && r.x < 460) {
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }
        }
        return null;
    }""", name)
    if not pos:
        log.info("左栏没有「%s」，跳过", name)
        return False
    page.mouse.click(pos["x"], pos["y"])
    page.wait_for_timeout(6000)
    return True


def collect_messages(page):
    """右侧会话区的文本块。聊天面板可能在 iframe 里，主文档和所有 frame 都扫一遍。"""
    chunks = []
    for sc in [page] + [f for f in page.frames if f != page.main_frame]:
        try:
            items = visible_leaf_text(sc)
        except Exception:
            continue
        for it in items:
            if sc is page and it["x"] < 420:   # 左栏是会话列表，不是消息
                continue
            if len(it["t"]) < 8:
                continue
            chunks.append(it["t"])
    merged, buf = [], ""
    for c in chunks:
        buf = (buf + " " + c).strip()
        if len(buf) > 400:
            merged.append(buf)
            buf = ""
    if buf:
        merged.append(buf)
    return merged


def is_money(text: str) -> bool:
    return any(w in text for w in STRONG) and any(w in text for w in MONEY_WORDS)


def run(dump: bool = False) -> int:
    from playwright.sync_api import sync_playwright
    with profile_lock("maimai"), sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_ROOT / "maimai"), headless=True,
            viewport={"width": 1500, "height": 1100}, user_agent=REAL_UA)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not enter_chat(page):
            ctx.close()
            state = load_state()
            if not _notified_today(state, "login_notified"):
                notify("脉脉登录态过期", "赚钱信息抓不到了，跑一次登录续登")
                _mark_notified(state, "login_notified")
            return 2
        msgs = []
        for chat in WATCH_CHATS:
            if not open_chat(page, chat):
                continue
            got = collect_messages(page)
            log.info("「%s」抓到 %d 段", chat, len(got))
            msgs += ["【%s】%s" % (chat, g) for g in got]
        ctx.close()

    log.info("抓到 %d 段文本", len(msgs))
    if dump:
        for m in msgs:
            print("-" * 60)
            print(m[:600])
        return 0

    state = load_state()
    seen = set(state.get("seen", []))
    hits, fresh = [], []
    for m in msgs:
        if not is_money(m):
            continue
        fp = hashlib.sha1(m.encode("utf-8")).hexdigest()[:16]
        hits.append(m)
        if fp not in seen:
            fresh.append(m)
            seen.add(fp)
    if not fresh:
        log.info("命中 %d 段赚钱信息，都是看过的", len(hits))
        return 0

    state["seen"] = seen
    save_state(state)
    links = []
    for m in fresh:
        links += TOPIC_RE.findall(m)
    DETAIL.write_text("\n\n---\n\n".join(fresh), encoding="utf-8")
    head = " ".join(fresh[0].split())[:120]
    ch = notify("脉脉有新的赚钱活动",
                "%s（%d 条新消息，详情见 %s）" % (head, len(fresh), DETAIL.name),
                links[0] if links else "")
    log.info("已通知（%s）：%d 条新消息", ch, len(fresh))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", action="store_true", help="只打印，不通知不记账")
    ap.add_argument("--chat", action="append", help="额外盯一个账号名，可重复")
    args = ap.parse_args()
    if args.chat:
        WATCH_CHATS = tuple(args.chat)
    return run(dump=args.dump)


if __name__ == "__main__":
    sys.exit(main())
