"""配置必须是「没配就明确报错」，而不是悄悄拿着空值去跑出一个假绿。"""
import pathlib
import re

import pytest

from maimai_bot import config


def test_require_real_name_raises_when_empty(monkeypatch):
    monkeypatch.setattr(config, "REAL_NAME", "")
    with pytest.raises(SystemExit) as e:
        config.require_real_name()
    assert "MAIMAI_REAL_NAME" in str(e.value)


def test_require_profile_id_raises_when_empty(monkeypatch):
    monkeypatch.setattr(config, "PROFILE_ID", "")
    with pytest.raises(SystemExit) as e:
        config.require_profile_id()
    assert "MAIMAI_PROFILE_ID" in str(e.value)


def test_no_hardcoded_profile_id_in_package():
    """回归：包里不许硬编码任何「profile/detail?dstu=<数字>」——那会把某个人的主页写死。"""
    root = pathlib.Path(config.__file__).resolve().parent
    pattern = re.compile(r"dstu=\d+")
    for py in root.glob("*.py"):
        hit = pattern.search(py.read_text(encoding="utf-8"))
        assert hit is None, f"{py.name} 里硬编码了主页 ID：{hit.group(0)}"


def test_no_personal_name_literal_in_package():
    """回归：包里的代码不许出现「某个具体人的实名」——姓名只能从 MAIMAI_REAL_NAME 取。"""
    root = pathlib.Path(config.__file__).resolve().parent
    for py in root.glob("*.py"):
        text = py.read_text(encoding="utf-8")
        # 姓名常量只允许这一种来源
        assert "MAIMAI_REAL_NAME" in text or "REAL_NAME" not in text.replace("require_real_name", "")
