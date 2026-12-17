#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""当期话题清单：手工指定 id + 官方接口取真名。

**为什么要有手工清单**：话题不一定都从官方私信推。2026-12-17 实测，
1024 AI人才节那一批话题官方私信里一条都没有，只在 App 的活动页里能看到；
活动页的 H5 接口又不认网页端登录态，网页上抓不到。所以别去猜 URL、
别去逆向接口——**每期从 App 里看一眼，把话题 id 贴进来就行**。

**真名从哪来**：`GET maimai.cn/maiya/api/public/get-topics?etids=<id,id,...>`
返回 `{"data":[{"id":..., "name":..., "circle_type":...}]}`，那个 `name`
就是「添加话题」搜索框要搜的那个。所以清单里只填 id 就够。

**注意**：页面里的 fetch 会被 CORS 挡（"Failed to fetch"），要用
`page.request.get()`——它走浏览器自己的网络栈，不受 CORS 管，且自动带 cookie。
"""
from __future__ import annotations

import json
import logging
import urllib.parse
from pathlib import Path

log = logging.getLogger("maimai_bot.topics")

_DIR = Path(__file__).resolve().parent.parent
MANUAL_FILE = _DIR / "topics.json"

TOPICS_API = "https://maimai.cn/maiya/api/public/get-topics"


def manual() -> list[dict]:
    """读手工清单。格式：{"topics":[{"topic_id":"...","title":"可选"}]}"""
    try:
        d = json.loads(MANUAL_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        log.info("没有手工清单文件（%s），跳过", MANUAL_FILE)
        return []
    except Exception as e:
        log.warning("手工清单读不了：%s", str(e)[:100])
        return []
    out = []
    for item in (d.get("topics") or []):
        if isinstance(item, str):
            out.append({"topic_id": "", "title": item.strip()})
            continue
        tid = (item.get("topic_id") or "").strip()
        title = (item.get("title") or "").strip()
        if tid or title:
            out.append({"topic_id": tid, "title": title})
    return out


def names_from_api(page, topic_ids: list[str]) -> dict:
    """批量把 id 换成真名。拿不到就返回空 dict（调用方自己开页读）。"""
    ids = [i for i in topic_ids if i]
    if not ids:
        return {}
    try:
        url = TOPICS_API + "?etids=" + urllib.parse.quote(",".join(ids))
        resp = page.request.get(url, timeout=30000)
        data = json.loads(resp.text())
    except Exception as e:
        log.warning("get-topics 失败：%s", str(e)[:120])
        return {}
    out = {}
    for x in (data.get("data") or []):
        tid = (x.get("id") or "").strip()
        name = (x.get("name") or "").strip()
        if tid and name:
            out[tid] = name
    log.info("get-topics 取回 %d 个话题真名", len(out))
    return out


def resolve(page, extra_titles: list[str] | None = None) -> list[tuple[str, str]]:
    """算出本轮可用的话题，返回 [(topic_id, 真名)]。

    来源：手工清单 + 手工给的标题。手工指定的标题优先（她手写的比接口权威）；
    没写标题的用接口补。
    """
    items = manual()
    ids = [i["topic_id"] for i in items if i["topic_id"]]
    api_names = names_from_api(page, ids) if ids else {}
    out = []
    for it in items:
        tid = it["topic_id"]
        title = it["title"] or api_names.get(tid, "")
        if title:
            out.append((tid, title))
    for t in (extra_titles or []):
        out.append(("", t))
    return out
