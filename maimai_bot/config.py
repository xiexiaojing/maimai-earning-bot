#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置：所有需要你本人账号信息的地方都从环境变量/.env 取，代码里不留实名和 ID。

必填：
    MAIMAI_REAL_NAME   你在脉脉上的实名。发帖、神评都要切到这个身份，不用匿名马甲。
    MAIMAI_PROFILE_ID  你自己主页 URL 里的 dstu 数字，用来判断「登录态还在不在」。

通知（二选一，都不填就只写日志）：
    DINGTALK_WEBHOOK   钉钉自定义机器人 webhook
    DINGTALK_KEYWORD   机器人安全关键字（钉钉要求正文含这个字才发得出）

可选：
    MAIMAI_PROFILE_ROOT  profile 放哪，默认 ~/.maimai-bot-profiles
    MAIMAI_HEADFUL       1 = 开可见浏览器窗口
    MAIMAI_QR_PUBLIC_DIR / MAIMAI_QR_PUBLIC_URL   登录二维码截图放到哪、对外地址
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

REAL_NAME = (os.getenv("MAIMAI_REAL_NAME") or "").strip()

PROFILE_ID = (os.getenv("MAIMAI_PROFILE_ID") or "").strip()

PROFILE_ROOT = Path(os.getenv("MAIMAI_PROFILE_ROOT") or (Path.home() / ".maimai-bot-profiles"))

HOME_URL = (f"https://maimai.cn/profile/detail?dstu={PROFILE_ID}"
            if PROFILE_ID else "https://maimai.cn")

LOGIN_URL = "https://maimai.cn/platform/login"

DINGTALK_WEBHOOK = (os.getenv("DINGTALK_WEBHOOK") or "").strip()
DINGTALK_KEYWORD = (os.getenv("DINGTALK_KEYWORD") or "").strip()

QR_PUBLIC_DIR = (os.getenv("MAIMAI_QR_PUBLIC_DIR") or "").strip()
QR_PUBLIC_URL = (os.getenv("MAIMAI_QR_PUBLIC_URL") or "").strip().rstrip("/")


def require_real_name() -> str:
    if not REAL_NAME:
        raise SystemExit(
            "没配 MAIMAI_REAL_NAME。发帖和神评必须用实名身份，"
            "请在 .env 里写上你在脉脉显示的完整姓名。"
        )
    return REAL_NAME


def require_profile_id() -> str:
    if not PROFILE_ID:
        raise SystemExit(
            "没配 MAIMAI_PROFILE_ID。打开你自己的脉脉主页，地址栏 dstu= 后面那串数字就是，"
            "填进 .env。没有它没法判断登录态还在不在。"
        )
    return PROFILE_ID
