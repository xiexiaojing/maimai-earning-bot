#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通知：优先钉钉机器人，没配就写日志，绝不因为通知失败拖垮主流程。"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import urllib.request
from pathlib import Path

from .config import DINGTALK_KEYWORD, DINGTALK_WEBHOOK

log = logging.getLogger("maimai_bot.notify")

_DIR = Path(__file__).resolve().parent.parent
_FALLBACK = _DIR / "notify_fallback.log"
_DEDUPE = _DIR / ".notify_dedupe.json"
_DEDUPE_WINDOW = 60


def _dedup_ok(key: str) -> bool:
    try:
        data = json.loads(_DEDUPE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    now = time.time()
    data = {k: v for k, v in data.items() if now - v < _DEDUPE_WINDOW}
    if key in data:
        return False
    data[key] = now
    try:
        _DEDUPE.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass
    return True


def _dingtalk(text: str) -> bool:
    if not DINGTALK_WEBHOOK:
        return False
    content = str(text).strip()
    # 机器人有关键字校验，正文里没有关键字会被拒（errcode=310000）
    if DINGTALK_KEYWORD and DINGTALK_KEYWORD not in content:
        content = f"[{DINGTALK_KEYWORD}] {content}"
    content = content[:1800]
    if not _dedup_ok(hashlib.md5(content.encode("utf-8")).hexdigest()):
        return True
    body = {"msgtype": "text", "text": {"content": content}}
    try:
        req = urllib.request.Request(
            DINGTALK_WEBHOOK,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=10) as r:
            out = r.read().decode("utf-8", "replace")
        return re.search(r'"errcode"\s*:\s*0', out) is not None
    except Exception as e:
        log.warning("钉钉发送失败（不影响主流程）：%s", str(e)[:120])
        return False


def notify(title: str, message: str, url: str = "") -> str:
    """发一条提醒，返回实际用到的通道名。"""
    text = f"{title}｜{message}" + (f" {url}" if url else "")
    if _dingtalk(text):
        return "dingtalk"
    with open(_FALLBACK, "a", encoding="utf-8") as f:
        f.write(text + "\n")
    log.info("没配钉钉或发送失败，已写本地日志：%s", _FALLBACK)
    return "logfile"
