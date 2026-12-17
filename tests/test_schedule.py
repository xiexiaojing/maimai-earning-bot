"""泳道 / 时间窗 / 一天一条的闸。"""
import datetime

import maimai_bot.topic_post as tp


def test_send_window_only_daytime(monkeypatch):
    class _DT(datetime.datetime):
        h = 3

        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 1, cls.h, 0)

    monkeypatch.setattr(tp, "datetime", type("m", (), {"datetime": _DT}))
    assert not tp.in_send_window()
    _DT.h = 15
    assert tp.in_send_window()


def test_one_post_per_day(tmp_path, monkeypatch):
    monkeypatch.setattr(tp, "STATE", tmp_path / "s.json")
    s = tp.load_state()
    assert not tp.posted_today(s)
    tp.mark_posted(s)
    assert tp.posted_today(tp.load_state())
