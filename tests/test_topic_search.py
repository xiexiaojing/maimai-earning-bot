"""话题搜索词的候选回退。

2026-12-17 上云实测：话题名带标点时整句搜不到，脉脉搜索面板按词匹配，
带问号的整句匹配不上，于是「没选中话题」→ 拒绝发布 → 白写一篇稿子。
"""
from maimai_bot.topic_post import search_queries


def test_plain_topic_is_itself():
    assert search_queries("2026年终职场吐槽大会") == ["2026年终职场吐槽大会"]


def test_question_mark_topic_gets_shorter_fallbacks():
    q = search_queries("做了十几年开发，被裁后怎么找工作？")
    assert q[0] == "做了十几年开发，被裁后怎么找工作？"
    # 剥掉句末问号
    assert "做了十几年开发，被裁后怎么找工作" in q
    # 再退到最长的一段
    assert q[-1] == "被裁后怎么找工作"


def test_empty_topic_yields_nothing():
    assert search_queries("") == []
    assert search_queries(None) == []


def test_no_duplicate_candidates():
    q = search_queries("后端开发")
    assert len(q) == len(set(q))
