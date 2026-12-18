"""手机发帖：不碰真机也能测的部分——坐标换算、设备选择、输入法还原。

**为什么不用 mock adb 跑整套流程**：流程里真正容易错的是「读状态 → 判断 → 报什么错」，
用假 adb 输出能覆盖；而点击本身对不对只能真机验，不假装测过。
"""
import os

import pytest

from maimai_bot.phone import Keyboard, Phone, PhoneError, UI


class FakePhone(Phone):
    """把 _adb 换成按命令前缀返回预设文本，从而不碰真机。"""

    def __init__(self, replies: dict[str, str], size=(1080, 2340), ime="ime.good/.Board"):
        super().__init__(serial="TESTSERIAL")
        self.replies = replies
        self._size = size
        self.ime = ime
        self.set_calls: list[str] = []

    def _adb(self, *args, timeout=30):
        cmd = " ".join(args)
        if cmd.startswith("shell ime set"):
            self.set_calls.append(args[-1])
            if args[-1] in ("ime.good/.Board", self.ime,
                            "com.android.adbkeyboard/.AdbIME"):
                return "Input method " + args[-1] + " selected"
            return "Error: no such input method"
        if cmd.startswith("shell settings get secure default_input_method"):
            return self.ime + "\n"
        for prefix, out in self.replies.items():
            if cmd.startswith(prefix):
                return out
        return ""


def test_points_scale_with_screen():
    p = FakePhone({}, size=(1080, 2340))
    assert p.point("plus_button") == (int(1080 * UI["plus_button"][0]),
                                      int(2340 * UI["plus_button"][1]))

    # 换分辨率，同比例点应落在同一相对位置，而不是原像素
    p2 = FakePhone({}, size=(1440, 3120))
    assert p2.point("plus_button") == (int(1440 * UI["plus_button"][0]),
                                       int(3120 * UI["plus_button"][1]))


def test_screen_size_parses_wm_size():
    p = FakePhone({"shell wm size": "Physical size: 1080x2340\n"})
    p._size = None
    assert p.screen_size() == (1080, 2340)


def test_screen_size_error_is_actionable():
    p = FakePhone({"shell wm size": "garbage\n"})
    p._size = None
    with pytest.raises(PhoneError) as e:
        p.screen_size()
    assert "分辨率" in str(e.value)


def test_no_device_message_tells_what_to_check():
    p = Phone(serial="")
    p.devices = lambda: []
    with pytest.raises(PhoneError) as e:
        p.resolve()
    msg = str(e.value)
    assert "adb devices" in msg


def test_multiple_devices_requires_serial():
    p = Phone(serial="")
    p.devices = lambda: ["AAA", "BBB"]
    with pytest.raises(PhoneError) as e:
        p.resolve()
    assert "MAIMAI_PHONE_SERIAL" in str(e.value)
    assert "AAA" in str(e.value) and "BBB" in str(e.value)


def test_single_device_auto_selected():
    p = Phone(serial="")
    p.devices = lambda: ["ONLYONE"]
    assert p.resolve() == "ONLYONE"
    assert p._base == ["-s", "ONLYONE"]


def test_wrong_serial_listed():
    p = Phone(serial="MISSING")
    p.devices = lambda: ["AAA"]
    with pytest.raises(PhoneError) as e:
        p.resolve()
    assert "MISSING" in str(e.value) and "AAA" in str(e.value)


def test_serial_comes_from_env(monkeypatch):
    monkeypatch.setenv("MAIMAI_PHONE_SERIAL", "ENVSERIAL")
    p = Phone()
    assert p.serial == "ENVSERIAL"
    assert p._base == ["-s", "ENVSERIAL"]


def test_locked_phone_says_unlock_manually():
    p = FakePhone({"shell dumpsys activity activities": "isSleeping=true",
                   "shell dumpsys window": "mShowingLockscreen=true",
                   "shell wm size": "Physical size: 1080x2340"})
    with pytest.raises(PhoneError) as e:
        p.ensure_awake()
    assert "解锁" in str(e.value)


def test_keyboard_restores_previous_ime_not_hardcoded():
    # 机主用的是「搜狗以外」的输入法，还原必须还回它，不能写死搜狗
    p = FakePhone({}, ime="com.other.ime/.Keyboard")
    with Keyboard(p) as kb:
        assert p.ime == "com.other.ime/.Keyboard"  # 进入时记下了原来的
        assert kb.switched
    # 先切 ADBKeyBoard，再切回原来的
    assert p.set_calls[0] == "com.android.adbkeyboard/.AdbIME"
    assert p.set_calls[-1] == "com.other.ime/.Keyboard"


def test_keyboard_raises_when_adb_ime_missing():
    p = FakePhone({}, ime="ime.good/.Board")
    p.set_ime = lambda ime: False
    with pytest.raises(PhoneError) as e:
        with Keyboard(p):
            pass
    assert "ADBKeyBoard" in str(e.value)


def test_keyboard_switched_flag_false_skips_restore():
    # __enter__ 抛错时 __exit__ 不该再切一次输入法（否则会把原输入法打断）
    p = FakePhone({}, ime="ime.good/.Board")
    kb = Keyboard(p)
    kb.switched = False
    kb.__exit__(None, None, None)
    assert p.set_calls == []
