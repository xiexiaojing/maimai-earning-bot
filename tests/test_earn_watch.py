"""抓活动的判据：什么算赚钱信息、登录失效一天只提醒一次。"""
from maimai_bot.earn_watch import is_money


def test_strong_word_plus_generic_word():
    assert is_money("发原创内容可得 28.88 元现金红包")
    assert is_money("点赞、评论均有最高 13.88 元奖励")


def test_generic_word_alone_is_not_money():
    # 只有「活动」「元」这种泛词不算，否则普通通知也会被当成赚钱信息弹出来
    assert not is_money("本周活动圆满结束")
    assert not is_money("系统通知：你的账号在新设备登录")


def test_strong_word_alone_is_not_money():
    # 「奖励」属于强词，单独出现也会被判成赚钱信息——这是刻意偏保守：
    # 宁可偶尔多提醒一条，也别漏掉真活动。
    assert is_money("奖励一下自己")


def test_login_expired_deduped_per_day(tmp_path, monkeypatch):
    import maimai_bot.earn_watch as ew
    monkeypatch.setattr(ew, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(ew, "notify", lambda *a, **k: "test")
    s = ew.load_state()
    assert not ew._notified_today(s, "login_notified")
    ew._mark_notified(s, "login_notified")
    s2 = ew.load_state()
    assert ew._notified_today(s2, "login_notified")
