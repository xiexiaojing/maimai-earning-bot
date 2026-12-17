# 脉脉赚钱助手

把脉脉上那些「做任务给现金」的活动自动化掉：自动翻官方小助手发的活动，
在话题下发一条像人写的动态，每天报一次活动到底做了没有。

> 这类活动给的钱是零头，真正的收益是养号——话题页有官方流量位。
> 所以这个工具把「别错过周期」「别白发到话题外面」当成硬要求，而不是凑数发帖。

## 它做什么

| 功能 | 说明 |
| --- | --- |
| 抓活动 | 翻「活动运营官」「创作者小助手」等官方号的会话，命中红包/现金/打卡这类关键词就提醒你 |
| 发话题帖 | 挑一个本行话题，用大模型写一条 200–500 字的动态，**必须真挂上话题**才发 |
| 日检 | 每晚看一次今天发了几条帖，并如实说明「阅读量/积分/抽奖次数网页端拿不到」 |

## 不做的事

- **不刷阅读、不点赞轰炸**。点赞和抽奖目前在网页端没有可靠入口，硬做风控风险高，
  也没写进这个仓库。
- **不编经历**。话题选题层就掐掉芯片、资本这类非本行题——模型对着硬题第一句就会编
  「我做过芯片选型」这种事。正文还要过硬闸：字数、禁 AI 腔、禁长破折号。
- **不碰你的账号密码**。登录靠浏览器扫码，登录态存本地 profile。

## 安装

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install --with-deps chromium   # 服务器上需要 --with-deps
```

## 配置

复制 `.env.example` 为 `.env`，填这几项（**代码里不含任何个人信息**）：

```bash
MAIMAI_REAL_NAME=你的脉脉实名        # 发帖、神评必须用实名，不能用匿名马甲
MAIMAI_PROFILE_ID=你的主页dstu数字    # 打开自己主页，地址栏 dstu= 后面那串
DINGTALK_WEBHOOK=...                 # 可选，钉钉机器人通知
DINGTALK_KEYWORD=...                 # 可选，机器人安全关键字
OPENAI_BASE_URL=https://api.deepseek.com/v1   # 写正文用，任何 OpenAI 兼容接口
OPENAI_API_KEY=sk-...
OPENAI_MODEL=deepseek-chat
```

## 首次登录

```bash
# 有屏幕的机器：开可见窗口，自己扫码
MAIMAI_HEADFUL=1 .venv/bin/python -m maimai_bot.login --renew
```

没有屏幕的服务器：`login.py` 会把二维码截图存到 `MAIMAI_QR_PUBLIC_DIR`，
并把 `MAIMAI_QR_PUBLIC_URL/<文件名>` 通过钉钉发给你，手机打开扫。

## 跑一轮

```bash
.venv/bin/python -m maimai_bot.chain
```

定时的话用 cron：

```cron
*/30 * * * * cd /path/to/maimai-earning-bot && .venv/bin/python -m maimai_bot.chain >> chain.log 2>&1
```

## 各种「坑」都写在代码里

脉脉的网页有几个地方不按常理出牌，踩过的都写在对应函数注释里，改代码前先读：

- 会话只活 24 小时左右，cookie 看着没过期也没用
- 同一个浏览器 profile 不能被两个进程同时打开，撞上的现象是「未登录」不是报错
- 聊天面板有时在 iframe 里，主文档扫不到
- 发帖的话题面板自己有一个搜索框，顶部导航也有一个同名的
- 发布成功只认接口回执 id，发布框清空是乐观更新
- 活动页的「当前积分：0」是没登录态的默认值，谁拿它当判据谁天天报假红

## 许可

MIT
