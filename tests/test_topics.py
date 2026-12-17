"""手工话题清单的解析。

2026-12-17 实测：1024 AI人才节那批话题官方私信里一条都没有，只在 App 活动页里能看到，
所以话题来源不能只有「官方私信」这一条路。
"""
import json

import pytest

from maimai_bot import topics as T


def test_reads_topic_ids(tmp_path, monkeypatch):
    f = tmp_path / "topics.json"
    f.write_text(json.dumps({"topics": [
        {"topic_id": "LI4aDVwA"},
        {"topic_id": "1apMBnr91", "title": "手写的标题"},
    ]}), encoding="utf-8")
    monkeypatch.setattr(T, "MANUAL_FILE", f)
    got = T.manual()
    assert [x["topic_id"] for x in got] == ["LI4aDVwA", "1apMBnr91"]
    assert got[1]["title"] == "手写的标题"


def test_missing_file_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "MANUAL_FILE", tmp_path / "nope.json")
    assert T.manual() == []


def test_broken_file_is_not_an_error(tmp_path, monkeypatch):
    f = tmp_path / "topics.json"
    f.write_text("{ not json", encoding="utf-8")
    monkeypatch.setattr(T, "MANUAL_FILE", f)
    assert T.manual() == []


def test_plain_string_entries_are_accepted(tmp_path, monkeypatch):
    f = tmp_path / "topics.json"
    f.write_text(json.dumps({"topics": ["裸标题"]}), encoding="utf-8")
    monkeypatch.setattr(T, "MANUAL_FILE", f)
    got = T.manual()
    assert got == [{"topic_id": "", "title": "裸标题"}]


def test_resolve_prefers_manual_title_over_api(tmp_path, monkeypatch):
    """手写的标题优先于接口返回的（她手写的比接口权威）。"""
    f = tmp_path / "topics.json"
    f.write_text(json.dumps({"topics": [
        {"topic_id": "AA", "title": "手写标题"},
        {"topic_id": "BB"},
    ]}), encoding="utf-8")
    monkeypatch.setattr(T, "MANUAL_FILE", f)
    monkeypatch.setattr(T, "names_from_api",
                        lambda page, ids: {"AA": "接口标题", "BB": "接口补的标题"})
    got = T.resolve(None)
    assert ("AA", "手写标题") in got
    assert ("BB", "接口补的标题") in got


def test_resolve_skips_entries_with_no_title(tmp_path, monkeypatch):
    """接口和清单都给不出真名的，跳过（宁可不发也不白发到错话题上）。"""
    f = tmp_path / "topics.json"
    f.write_text(json.dumps({"topics": [{"topic_id": "CC"}]}), encoding="utf-8")
    monkeypatch.setattr(T, "MANUAL_FILE", f)
    monkeypatch.setattr(T, "names_from_api", lambda page, ids: {})
    assert T.resolve(None) == []
