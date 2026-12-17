"""正文硬闸的回归：字数、AI 腔、长破折号、半角引号、半角逗号自愈。

这些判据每一条都对应真实踩过的坑，别为了让某天能发出去而放宽。
"""
from maimai_bot.topic_post import body_ok, clean_body, is_home_turf


def test_clean_normalizes_punctuation():
    out = clean_body('他说"行",我也觉得行——真的。')
    assert '"' not in out
    assert "——" not in out
    assert "他说行，我也觉得行。真的。" in out


def test_clean_converts_halfwidth_comma_between_chinese():
    assert clean_body("我先做，再做") == "我先做，再做"
    assert clean_body("第一,第二") == "第一，第二"


def test_clean_does_not_touch_comma_next_to_latin():
    # 英文列表、代码、术语里的半角逗号不能动
    assert clean_body("a,b,c") == "a,b,c"


def test_clean_keeps_english_comma():
    # 英文之间不能乱改，否则代码/术语会被破坏
    assert clean_body("use a, b and c") == "use a, b and c"


def test_body_ok_rejects_too_short():
    assert not body_ok("太短了")


def test_body_ok_rejects_ai_tone():
    body = "作为一名后端，我想说" + "这是一段足够长的正文" * 20
    assert not body_ok(body)


def test_body_ok_accepts_reasonable_body():
    body = ("我们组上个月做了一次数据库拆分，前后折腾了两周。最开始以为只是改连"
            "接串，结果发现真正难的是那些跨库的事务，以及几个没人说得清的历史存储过"
            "程。最后用了一版折中方案，先把读流量迁过去，写库继续留一阵子。这件事让"
            "我重新理解了一句话：拆分不是技术活，是排序活——你得先弄清楚什么可以先"
            "坏，什么一刻都不能停。后来复盘时我把踩过的坑写成了一张表，贴在工位上，"
            "谁再来问就先看那张表，省了不少重复解释。其实很多所谓的架构难题，难点都"
            "不在技术本身，而在你愿不愿意花时间去问那些看起来蠢的问题。问清楚了，方"
            "案往往就自己浮出来了。")
    assert body_ok(clean_body(body))


def test_home_turf_filters_hardware_topics():
    assert not is_home_turf("英伟达买下模型公司，对赌能赢吗")
    assert not is_home_turf("大众发36万奖金劝离职")


def test_home_turf_accepts_dev_topics():
    assert is_home_turf("被裁后怎么找工作")
    assert is_home_turf("后端开发怎么提升架构能力")
