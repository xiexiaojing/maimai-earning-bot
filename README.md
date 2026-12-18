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
| 手机发帖 | 用 ADB 控安卓机，在 App 里发动态——成长任务、抽奖、点赞只在 App 内计数 |
| 日检 | 每晚看一次今天发了几条帖，并如实说明「阅读量/积分/抽奖次数网页端拿不到」 |

## 当期话题怎么填

话题**不一定**从官方私信推——2026-12-17 实测，1024 AI人才节那一批在私信里一条都没有，
只在 App 的活动页里能看到。所以别去猜 URL、别去逆向接口：**每期从 App 里看一眼，
把话题 id 贴进 `topics.json`**：

```json
{"topics": [{"topic_id": "LI4aDVwA"}]}
```

只填 id 就够——真名（也就是「添加话题」搜索框要搜的那个）由脚本调官方接口
`GET maimai.cn/maiya/api/public/get-topics?etids=<id,id,...>` 补，
一次拿全部，比一个一个开话题页读标题快十几倍。

## 不做的事

- **不刷阅读、不点赞轰炸**。点赞和抽奖没有可靠的网页入口，风控风险高，
  这个仓库只做「正常的发帖」和「读取状态」，不做批量互动。
- **不编经历**。话题选题层就掐掉芯片、资本这类非本行题——模型对着硬题第一句就会编
  「我做过芯片选型」这种事。正文还要过硬闸：字数、禁 AI 腔、禁长破折号。
- **不碰你的账号密码**。登录靠浏览器扫码，登录态存本地 profile。
- **不收集你的设备指纹**。手机序列号从环境变量读，代码里不留任何人的机器 ID。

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

链里自带两件事，别绕过 `chain.py` 直接跑单个模块：

- **整链互斥**：一轮要跑几分钟，下一轮被 timer 拉起来时两个进程抢同一个浏览器
  profile，第二轮会「profile 被占用」然后静默跳过——看起来是绿的，其实一个字都没干。
  `chain.py` 入口有一把 `.chain.lock`，抢不到就退出。
- **登录态预检**：脉脉会话只活 24 小时左右，服务器上没人能扫码。开跑前先探一次，
  掉了就把二维码推给你扫，续上了再跑后面的。

定时的话用 systemd timer 或 cron，见 [docs/DEPLOY.md](docs/DEPLOY.md)。

## 手机端发帖（App 内任务）

脉脉有一部分收益只在 App 里：**成长任务**（发布 N 条职场帖、在评论区互动）、
抽奖、点赞。网页端看不见这些入口，也不计数。这部分要用安卓机 + ADB：

```bash
# 一次性准备：手机上装 ADBKeyBoard（中文输入），开 USB 调试
adb devices                        # 记下第一列序列号
export MAIMAI_PHONE_SERIAL=<序列号>  # 连多台时必须指定

.venv/bin/python -m maimai_bot.phone --text "正文" --dry-run   # 先走到填完字，不发布
.venv/bin/python -m maimai_bot.phone --text-file body.txt      # 真发
```

三条硬约束，改代码前先读：

- **输入法必须还给机主**。中文要靠 ADBKeyBoard 打，而它一旦设成默认输入法，
  机主自己就打不了字。所以进流程前记住当前是哪个输入法，出流程原样写回去——
  **不要把「还原成搜狗」写死**，换台机就把别人的输入法改掉了。
- **锁屏了就是做不了**。脚本没有锁屏密码，发现还在 Keyguard 上会直接报错让你手动解锁，
  不会硬点（硬点的现象是「点了没反应」，排查半天才发现是锁屏）。
- **坐标按屏幕比例算**，不写死像素。比例是在 1080×2340 上量的；App 大版本改版后要重测。

手机这条链路和浏览器那条**互不影响**：浏览器链跑话题帖，手机跑 App 内任务。


脉脉的网页有几个地方不按常理出牌，踩过的都写在对应函数注释里，改代码前先读：

- 会话只活 24 小时左右，cookie 看着没过期也没用
- 同一个浏览器 profile 不能被两个进程同时打开，撞上的现象是「未登录」不是报错
- 聊天面板有时在 iframe 里，主文档扫不到
- 发帖的话题面板自己有一个搜索框，顶部导航也有一个同名的
- **话题名带标点时整句搜不到**（脉脉按词匹配），要退到剥掉标点的短句
- 发布成功只认接口回执 id，发布框清空是乐观更新
- 活动页的「当前积分：0」是没登录态的默认值，谁拿它当判据谁天天报假红
- 手机上 `dumpsys window` 没有 `mCurrentFocus`（小米 Android 10），前台 Activity
  要从 `dumpsys activity activities` 的 `ResumedActivity` 读
- 灭屏时点击全部无效、uiautomator 拿到的树也是死的，症状是「点了没反应」

## 许可

MIT
