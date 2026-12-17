#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发活动话题帖。

脉脉的官方话题活动会给内容发帖子的人现金/流量奖励。关键规矩（都是踩出来的）：

- **必须真挂上话题**，否则不统计、等于白发。挂不上就不发。
- **正文要像人写的**：不要太长、不要 AI 腔、不要长破折号。
- **发布成功只认接口回执里的 id**，发布框清空是乐观更新，不算数。
- **只发本行话题**：活动话题里常有硬件/资本题，硬套会逼模型编造经历。

正文谁来写？这里用一个可插拔的 `writer(prompt) -> str`，默认读 `.env` 里的
OpenAI 兼容接口（DeepSeek / 豆包 / 通义等都可以）。你没配模型就只能手动贴正文。
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import re
import sys
import time
from pathlib import Path


from .config import require_real_name
from .notify import notify
from . import topics as topics_mod
from .session import MAIMAI_HEADFUL, PROFILE_ROOT, ProfileBusy, REAL_UA, profile_lock

log = logging.getLogger("maimai_bot.topic_post")

_DIR = Path(__file__).resolve().parent.parent
STATE = _DIR / "topic_post_state.json"

HOME_FEED = "https://maimai.cn/community/home/recommended"
MIN_BODY, MAX_BODY = 200, 700     # 汉字数

# 活动话题里的「非本行」题：硬件、芯片、资本并购这类，写了只会逼模型编经历。
OFF_TURF = ("芯片", "英伟达", "显卡", "机器人", "融资", "估值", "并购", "股价",
            "上市", "财报", "大模型发布", "降价", "劝离职", "奖金劝")
HOME_TURF = ("后端", "前端", "算法", "程序员", "开发", "架构", "面试", "裁员",
             "求职", "找工作", "离职", "职场", "技术", "代码", "数据库", "性能")


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(s: dict):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def posted_today(s: dict) -> bool:
    import datetime
    return s.get("last_post_date") == datetime.date.today().isoformat()


def mark_posted(s: dict):
    import datetime
    s["last_post_date"] = datetime.date.today().isoformat()
    save_state(s)


def in_send_window() -> bool:
    """只在 09:00–21:00 发。半夜发的帖没人看，而这类活动按阅读量给钱。"""
    h = datetime.datetime.now().hour
    return 9 <= h < 21


def write_body(topic: str, writer=None) -> str:
    """让模型写一段正文。默认走 .env 里配的 OpenAI 兼容接口。"""
    prompt = (
        f"以第一人称写一条脉脉动态，参加官方话题「{topic}」。\n"
        "要求：\n"
        "- 200 到 500 个汉字，别更长\n"
        "- 像一个真实的技术从业者在讲自己的经历和看法，不要编造具体公司、薪资、数字\n"
        "- 不要用长破折号、不要用半角双引号、不要带井号标签\n"
        "- 不要出现「作为一名」「让我们」这类腔调\n"
        "- 只输出正文，不要标题、不要解释\n"
    )
    if writer is not None:
        return writer(prompt)
    return _default_writer(prompt)


def _default_writer(prompt: str) -> str:
    base = (os.getenv("OPENAI_BASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    model = (os.getenv("OPENAI_MODEL") or "deepseek-chat").strip()
    if not base or not key:
        raise SystemExit("没配 OPENAI_BASE_URL / OPENAI_API_KEY，写不了正文。"
                         "配一个 OpenAI 兼容接口即可（DeepSeek、豆包、通义都行）。")
    import urllib.request
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=180) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""


def clean_body(text: str) -> str:
    t = " ".join(text.split())
    t = t.replace("——", "。").replace("--", "。").replace("#", "")
    t = t.replace("“", "").replace("”", "").replace('"', "")
    # 汉字之间的半角逗号换成全角（机械问题机械修）
    t = re.sub(r"(?<=[一-龥]),(?=[一-龥])", "，", t)
    return t.strip()


def body_ok(text: str) -> bool:
    n = len(re.findall(r"[一-龥]", text))
    if not (MIN_BODY <= n <= MAX_BODY):
        log.warning("正文汉字数 %d，不在 %d–%d 之间", n, MIN_BODY, MAX_BODY)
        return False
    for bad in ("作为一名", "让我们", "——", '"'):
        if bad in text:
            log.warning("正文含不该有的：%s", bad)
            return False
    return True


def is_home_turf(topic: str) -> bool:
    if any(w in topic for w in OFF_TURF):
        return False
    return any(w in topic for w in HOME_TURF)


def search_queries(topic: str) -> list[str]:
    """候选搜索词，从最精确到最宽松。

    **为什么不能直接拿话题名整句去搜**（2026-12-17 上云实测）：
    话题名带标点时（「做了十几年开发，被裁后怎么找工作？」）脉脉搜索面板里
    搜不到——它按词匹配，带问号的整句匹配不上。于是脚本判定「没选中话题」、
    拒绝发布，白白浪费一篇写好的稿子。所以先剥标点，再退到去掉前缀的短句。
    """
    base = (topic or "").strip()
    out = []
    if base:
        out.append(base)
        # 剥掉句末标点和所有标点后的纯文字
        stripped = re.sub(r"[？?！!，。,、；;：:\s]+$", "", base)
        if stripped and stripped != base:
            out.append(stripped)
        # 再剥中间的标点，取最长的一段
        parts = [p for p in re.split(r"[？?！!，。,、；;：:\s]+", stripped) if p]
        if parts:
            longest = max(parts, key=len)
            if longest not in out:
                out.append(longest)
    # 去重保序
    seen, uniq = set(), []
    for q in out:
        if q and q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq


def publish(page, topic: str, body: str) -> bool:
    """发一条带话题的帖子。成功判据只认发布接口回执里的 id。"""
    receipts = []
    page.on("response", lambda r: receipts.append(r) if "/community/api/common/publish" in r.url else None)
    page.goto(HOME_FEED, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)

    # 打开编辑器
    for label in ("发布动态", "发动态", "分享你的想法"):
        try:
            loc = page.get_by_text(label).first
            if loc.count() and loc.is_visible():
                loc.click()
                page.wait_for_timeout(3000)
                break
        except Exception:
            continue

    editor = page.locator("[contenteditable=true]").first
    editor.click()
    page.keyboard.type(body)
    page.wait_for_timeout(1500)

    # 挂话题：面板自己有搜索框，顶部导航也有同 placeholder 的，按 y 区分
    ok_topic = False
    for query in search_queries(topic):
        try:
            add = page.get_by_text("添加话题").first
            if add.count() and add.is_visible():
                add.click()
                page.wait_for_timeout(2000)
            inputs = page.locator("input[placeholder='搜索']")
            target = None
            for i in range(inputs.count()):
                box = inputs.nth(i).bounding_box()
                if box and box["y"] > 200:
                    target = inputs.nth(i)
                    break
            if target is None:
                break
            target.click()
            target.fill("")
            page.keyboard.type(query)
            page.wait_for_timeout(3000)
            rows = page.get_by_text(re.compile(r"\d+条帖子"))
            if rows.count():
                rows.first.hover()
                page.wait_for_timeout(800)
                box = rows.first.bounding_box()
                if box:
                    page.mouse.click(box["x"] - 30, box["y"] + box["height"] / 2)
                    page.wait_for_timeout(2500)
                    ok_topic = True
                    log.info("用搜索词「%s」选中了话题", query)
                    break
            log.info("搜索词「%s」没搜到话题，换下一个候选", query)
            # 关掉面板再试下一个
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)
        except Exception as e:
            log.warning("挂话题异常（搜索词「%s」）：%s", query, str(e)[:120])

    if not ok_topic:
        log.error("没挂上话题，不发（发到话题外面等于白发）")
        return False

    try:
        page.get_by_text("发布", exact=True).first.click()
    except Exception as e:
        log.error("点发布失败：%s", str(e)[:120])
        return False
    page.wait_for_timeout(6000)

    for r in receipts:
        try:
            data = r.json()
        except Exception:
            continue
        pid = data.get("id") or (data.get("data") or {}).get("id")
        if pid:
            log.info("发布成功，id=%s", pid)
            return True
    log.error("没拿到发布回执 id，按失败处理")
    return False


def run(dry_run: bool = False, topics: list[str] | None = None) -> int:
    """发一条活动话题帖。

    话题来源：手工清单（topics.json，只填 id）+ 命令行 --topic。
    真名由官方 get-topics 接口补（见 topics.py 的说明）。
    """
    state = load_state()
    if posted_today(state):
        log.info("今天已经发过了，退出")
        return 0
    if not in_send_window():
        log.info("不在 09:00–21:00，晚点再发")
        return 0

    from playwright.sync_api import sync_playwright
    with profile_lock("maimai", wait=120), sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_ROOT / "maimai"),
            headless=not MAIMAI_HEADFUL,
            viewport={"width": 1500, "height": 1100}, user_agent=REAL_UA)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            if "/platform/login" in (page.goto(HOME_FEED) and page.url or ""):
                notify("脉脉活动帖", "登录态过期，这轮没发")
                return 2

            # 话题：清单 + 命令行。清单里的 id 由接口换成真名。
            candidates = topics_mod.resolve(page, extra_titles=topics)
            onbeat = [(tid, name) for tid, name in candidates if is_home_turf(name)]
            if not onbeat:
                log.info("这期没有本行话题，今天不发")
                return 0
            topic = onbeat[0][1]
            log.info("本轮话题：%s", topic)

            body = clean_body(write_body(topic))
            if not body_ok(body):
                notify("脉脉活动帖", f"话题「{topic}」正文没过硬闸，今天没发")
                return 1
            if dry_run:
                log.info("dry-run，正文：\n%s", body)
                return 0

            require_real_name()
            if not publish(page, topic, body):
                notify("脉脉活动帖", f"话题「{topic}」没发出去")
                return 1
        finally:
            ctx.close()

    mark_posted(state)
    notify("脉脉活动帖", f"已在话题「{topic}」下发了一条")
    return 0


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", action="append", help="本期可选话题，可重复")
    ap.add_argument("--dry-run", action="store_true", help="只写正文并打印，不发布")
    args = ap.parse_args()
    return run(dry_run=args.dry_run, topics=args.topic)


if __name__ == "__main__":
    sys.exit(main())
