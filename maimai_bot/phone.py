#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""手机端发帖：用 ADB 控安卓机，在脉脉 App 里发一条动态。

**为什么必须走手机**：脉脉的「成长任务」「抽奖」「点赞」只在 App 里计数，
网页版看不见也不认。这些动作只能用真机做。

**输入法占用是硬约束**（2026-12-17 踩的）：ADBKeyBoard 一旦设成默认输入法，
机主自己就打不了字了——她当场就问「我键盘用不了了」。所以这里
**先记住当前输入法，用完立刻还回去**，绝不写死「还原成搜狗」。
还回去失败会打红色日志并在通知里说，不会静默吞掉。

**坐标按比例算，不按像素写死**：不同机器的 `wm size` 不一样，写死坐标换台机就废。
比例是 1080×2340 上量出来的，见 `UI`。

用法：
    MAIMAI_PHONE_SERIAL=<序列号> .venv/bin/python -m maimai_bot.phone --text "正文"
    .venv/bin/python -m maimai_bot.phone --text-file body.txt --dry-run
"""
from __future__ import annotations

import argparse
import base64
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .notify import notify

log = logging.getLogger("maimai_bot.phone")

PKG = "com.taou.maimai"

# ADBKeyBoard 的输入法 id。没装的话中文打不进去，会直接报错让你装，
# 不会退化成「只打 ASCII」然后发出一条半截帖子。
ADB_IME = os.getenv("MAIMAI_ADB_IME") or "com.android.adbkeyboard/.AdbIME"

# 界面元素位置，按屏幕宽高的比例存。基准是 1080×2340。
# 这台机、这版 App 量出来的；App 大版本改了要重测。
UI = {
    "plus_button": (0.889, 0.073),   # 社区页右上角「+」
    "editor_box": (0.500, 0.163),    # 发帖页正文输入框
    "publish_btn": (0.903, 0.070),   # 发帖页右上角「发布」
    "community_tab": (0.141, 0.876),  # 底部最左「社区」
}

MIN_BODY_LEN = 30


class PhoneError(RuntimeError):
    """手机这一侧做不下去，消息本身要能直接告诉机主怎么办。"""


# ---------------------------------------------------------------- adb 封装

def _adb_bin() -> str:
    return os.getenv("MAIMAI_ADB") or shutil.which("adb") or "adb"


def _run(*args: str, timeout: float = 30) -> str:
    r = subprocess.run([_adb_bin(), *args], capture_output=True, text=True,
                       timeout=timeout)
    return (r.stdout or "") + (r.stderr or "")


@dataclass
class Node:
    text: str
    desc: str
    rid: str
    cls: str
    clickable: bool
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def center(self) -> tuple[int, int]:
        return (self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2


class Phone:
    def __init__(self, serial: str = ""):
        self.serial = serial or (os.getenv("MAIMAI_PHONE_SERIAL") or "").strip()
        self._base = ["-s", self.serial] if self.serial else []
        self._size: tuple[int, int] | None = None

    def _adb(self, *args: str, timeout: float = 30) -> str:
        return _run(*self._base, *args, timeout=timeout)

    def devices(self) -> list[str]:
        out = _run("devices")
        return [l.split()[0] for l in out.splitlines()[1:] if "\tdevice" in l]

    def resolve(self) -> str:
        """定下来用哪台机。

        多设备时**必须**指定序列号：adb 自己会报 "more than one device/emulator"，
        但那个错误在脚本里看起来像「设备没连上」，所以这里给出明确指引。
        """
        found = self.devices()
        if not found:
            raise PhoneError("没有连上安卓手机。检查 USB 线、USB 调试开关、`adb devices`。")
        if self.serial:
            if self.serial not in found:
                raise PhoneError(
                    f"指定的 MAIMAI_PHONE_SERIAL={self.serial} 不在已连接设备里：{found}")
            return self.serial
        if len(found) > 1:
            raise PhoneError(
                "连着不止一台设备，必须指定 MAIMAI_PHONE_SERIAL。可选：" + ", ".join(found))
        self.serial = found[0]
        self._base = ["-s", self.serial]
        return self.serial

    # ---- 屏幕与状态 ----
    def screen_size(self) -> tuple[int, int]:
        if self._size:
            return self._size
        out = self._adb("shell", "wm", "size")
        m = re.search(r"(\d+)x(\d+)", out)
        if not m:
            raise PhoneError(f"读不到屏幕分辨率：{out[:120]}")
        self._size = (int(m.group(1)), int(m.group(2)))
        return self._size

    def point(self, key: str) -> tuple[int, int]:
        w, h = self.screen_size()
        fx, fy = UI[key]
        return int(w * fx), int(h * fy)

    def is_sleeping(self) -> bool:
        out = self._adb("shell", "dumpsys", "activity", "activities")
        return "isSleeping=true" in out

    def is_locked(self) -> bool:
        out = self._adb("shell", "dumpsys", "window")
        return "mShowingLockscreen=true" in out or "mDreamingLockscreen=true" in out

    def wake(self) -> None:
        self._adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
        time.sleep(0.8)
        w, h = self.screen_size()
        self.swipe(w // 2, int(h * 0.77), w // 2, int(h * 0.26), 200)
        time.sleep(0.8)

    def ensure_awake(self) -> None:
        if not self.is_sleeping():
            return
        log.info("手机灭屏，唤醒")
        self.wake()
        if self.is_locked():
            raise PhoneError(
                "手机锁屏了，脚本没有密码解不开。请先手动解锁；"
                "如果想让脚本能自己跑，可以把锁屏改成「无」或「滑动」。")

    def current_activity(self) -> str:
        """当前前台 Activity。

        **用 `dumpsys activity activities` 的 ResumedActivity，不要用 mCurrentFocus**
        （2026-12-17 踩的）：小米 Android 10 的输出里根本没有 mCurrentFocus 那一行，
        正则永远匹配空，于是每一步导航都「看起来没反应」。
        """
        out = self._adb("shell", "dumpsys", "activity", "activities")
        m = re.search(r"ResumedActivity:\s*ActivityRecord\{\S+ u\d+ ([\w.]+)/([\w.$]+)",
                      out)
        if m:
            return f"{m.group(1)}/{m.group(2)}"
        out2 = self._adb("shell", "dumpsys", "window")
        m2 = re.search(r"mCurrentFocus=Window\{\S+ \S+ (\S+)/(\S+)\}", out2)
        return f"{m2.group(1)}/{m2.group(2)}" if m2 else ""

    # ---- 截图 ----
    def screenshot(self, dest: str) -> str:
        remote = "/sdcard/_shot.png"
        self._adb("shell", "screencap", "-p", remote)
        self._adb("pull", remote, dest)
        return dest

    # ---- 元素树 ----
    def dump_xml(self) -> str:
        self._adb("shell", "uiautomator", "dump", "/sdcard/_ui.xml")
        return self._adb("shell", "cat", "/sdcard/_ui.xml")

    def nodes(self) -> list[Node]:
        xml = self.dump_xml()
        out = []
        for m in re.finditer(r"<node[^>]*>", xml):
            tag = m.group(0)

            def attr(name: str) -> str:
                a = re.search(rf'{name}="([^"]*)"', tag)
                return a.group(1) if a else ""

            b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
            if not b:
                continue
            x1, y1, x2, y2 = map(int, b.groups())
            out.append(Node(
                text=attr("text"), desc=attr("content-desc"),
                rid=attr("resource-id"), cls=attr("class"),
                clickable=attr("clickable") == "true",
                x1=x1, y1=y1, x2=x2, y2=y2))
        return out

    def texts(self) -> list[str]:
        return [n.text for n in self.nodes() if n.text]

    def find(self, label: str, *, exact: bool = False) -> Node | None:
        for n in self.nodes():
            hay = n.text or n.desc
            if not hay:
                continue
            if (hay == label) if exact else (label in hay):
                return n
        return None

    # ---- 操作 ----
    def tap(self, x: int, y: int) -> None:
        self._adb("shell", "input", "tap", str(x), str(y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self._adb("shell", "input", "swipe", str(x1), str(y1),
                  str(x2), str(y2), str(ms))

    def back(self) -> None:
        self._adb("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(1)

    def open_app(self, pkg: str = PKG) -> None:
        self._adb("shell", "monkey", "-p", pkg,
                  "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(3)

    def input_b64(self, text: str) -> bool:
        """通过 ADBKeyBoard 打中文（含标点、emoji）。

        `input text` 只认 ASCII，中文发过去是空。ADBKeyBoard 走广播收 base64，
        不受字符集限制。
        """
        b64 = base64.b64encode(text.encode("utf-8")).decode()
        out = self._adb("shell", "am", "broadcast", "-a", "ADB_INPUT_B64",
                        "--es", "msg", b64)
        return "Broadcast completed" in out

    # ---- 输入法 ----
    def current_ime(self) -> str:
        return self._adb("shell", "settings", "get", "secure",
                         "default_input_method").strip()

    def set_ime(self, ime: str) -> bool:
        out = self._adb("shell", "ime", "set", ime)
        return "selected" in out


class Keyboard:
    """临时切到 ADBKeyBoard，用完还给机主原来的输入法。

    **绝不能写死还原目标**：原版代码写死「还原成搜狗」，换台机就把别人的输入法
    改掉了。这里进之前读一次当前值，出的时候原样写回去。
    """

    def __init__(self, phone: Phone):
        self.p = phone
        self.previous = ""
        self.switched = False

    def __enter__(self) -> "Keyboard":
        self.previous = self.p.current_ime()
        if not self.p.set_ime(ADB_IME):
            raise PhoneError(
                f"切不到 ADBKeyBoard（{ADB_IME}）。中文输入要靠它，"
                f"请在手机上装 ADBKeyBoard 并确认 `adb shell ime list -s` 里有它。")
        self.switched = True
        time.sleep(0.8)
        return self

    def __exit__(self, *a) -> bool:
        # **不管上一步成没成，必须还回去**
        if not self.switched:
            return False
        target = self.previous
        if not target or target == ADB_IME:
            log.error("还原不了输入法：切之前读到的默认输入法是 %r。请手动在设置里选回你的输入法。",
                      target)
            return False
        if self.p.set_ime(target):
            log.info("输入法已还回去：%s", target)
        else:
            log.error("切回 %s 失败！请手动在设置里选回你的输入法。", target)
        return False


# ---------------------------------------------------------------- 发帖流程

def post(text: str, *, dry_run: bool = False, keep_screenshot: str = "") -> int:
    """发一条动态。返回退出码：0 成功、1 失败、2 输入有问题。"""
    text = text.strip()
    if len(text) < MIN_BODY_LEN:
        log.error("正文只有 %d 字，脉脉会当灌水，不发", len(text))
        return 2

    p = Phone()
    try:
        serial = p.resolve()
        log.info("用设备 %s，屏幕 %s", serial, "x".join(map(str, p.screen_size())))
        p.ensure_awake()

        log.info("启动脉脉")
        p.open_app()
        act = p.current_activity()
        if "maimai" not in act:
            raise PhoneError(f"脉脉没起来，当前前台是 {act or '（读不到）'}")

        # 必须在社区页（底部最左那个 tab）才能看到「+」
        if not p.find("社区", exact=True):
            p.tap(*p.point("community_tab"))
            time.sleep(2)

        log.info("点「+」进发帖页")
        p.tap(*p.point("plus_button"))
        time.sleep(4)
        act = p.current_activity()
        if "feed" not in act.lower():
            raise PhoneError(f"没进发帖页（当前 {act}）——App 界面可能改版了")

        log.info("点输入框")
        p.tap(*p.point("editor_box"))
        time.sleep(1.5)

        log.info("打正文（%d 字）", len(text))
        with Keyboard(p):
            if not p.input_b64(text):
                raise PhoneError("中文没打进去：ADBKeyBoard 没收到广播")
            time.sleep(1.5)

        # 验证字真的进了输入框，别点发布发出个空帖
        page = " ".join(p.texts())
        if text[:12] not in page:
            shot = keep_screenshot or str(Path.home() / "maimai_post_failed.png")
            p.screenshot(shot)
            raise PhoneError(
                f"输入框里没看到正文开头「{text[:12]}」，截图：{shot}")

        if dry_run:
            shot = keep_screenshot or str(Path.home() / "maimai_post_dryrun.png")
            p.screenshot(shot)
            log.info("--dry-run：停在这一步，没点发布。截图：%s", shot)
            return 0

        log.info("点发布")
        p.tap(*p.point("publish_btn"))
        time.sleep(5)

        act = p.current_activity()
        if "feed" in act.lower():
            shot = keep_screenshot or str(Path.home() / "maimai_post_after.png")
            p.screenshot(shot)
            raise PhoneError(f"还停在编辑页，可能没发出去。截图：{shot}")
        log.info("已发布（前台已离开编辑页：%s）", act)
        return 0
    except PhoneError as e:
        log.error("%s", e)
        return 1


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default="")
    ap.add_argument("--text-file", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--screenshot", default="")
    ap.add_argument("--no-notify", action="store_true")
    args = ap.parse_args()

    body = args.text
    if args.text_file:
        body = Path(args.text_file).read_text(encoding="utf-8")
    if not body.strip():
        log.error("没给正文（--text 或 --text-file）")
        return 2

    rc = post(body, dry_run=args.dry_run, keep_screenshot=args.screenshot)
    if not args.no_notify:
        notify("手机发帖", "成功" if rc == 0 else f"失败（退出码 {rc}）")
    return rc


if __name__ == "__main__":
    sys.exit(main())
