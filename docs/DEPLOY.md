# 部署到服务器

在一台**常开的** Linux 机器上跑（家用的笔记本一关机，脉脉这摊活就真停了）。
下面以一台国内云主机为例：4 核 16G、Ubuntu 22.04/24.04 或 EulerOS。

## 一、装环境

```bash
git clone https://github.com/xiexiaojing/maimai-earning-bot.git
cd maimai-earning-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install --with-deps chromium
```

`--with-deps` 只在 Debian/Ubuntu 系能用（它调 apt-get）。**国产 OS（EulerOS、
openEuler、CentOS）没有 apt-get**，这一步会报 `apt-get: command not found`，
改成只装浏览器、依赖用包管理器补：

```bash
.venv/bin/playwright install chromium        # 只下浏览器
```

本仓库在华为云 EulerOS 3.0 上就是这么装的，浏览器跑起来没问题。

## 二、配 .env

```bash
cp .env.example .env
```

至少填这几项（**都在 .env 里，不要写进代码**）：

```bash
MAIMAI_REAL_NAME=你的脉脉实名
MAIMAI_PROFILE_ID=你的主页dstu数字
DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=...
DINGTALK_KEYWORD=你的机器人关键字
OPENAI_BASE_URL=https://api.deepseek.com/v1
OPENAI_API_KEY=sk-...
OPENAI_MODEL=deepseek-chat
```

**钉钉那个 `DINGTALK_KEYWORD` 一定要配**：自定义机器人有安全关键字校验，
正文里没有那个字会被拒（`errcode=310000`），而且**发送方和关键字必须读同一处**——
一个从环境变量读、一个从 .env 读的话，就会出现「webhook 读到了、关键字没读到」，
消息带上默认关键字然后被静默丢弃。

## 三、首次登录

有屏幕的机器：

```bash
MAIMAI_HEADFUL=1 .venv/bin/python -m maimai_bot.login --renew
```

**没有屏幕的服务器**（机房那种）：`login.py` 会把二维码截图写到
`MAIMAI_QR_PUBLIC_DIR` 指向的目录，再把 `MAIMAI_QR_PUBLIC_URL/<文件名>`
推给你，你用手机打开扫。那个 URL 得真能访问——把它挂到一个已经对外服务的
静态目录下面（nginx 的 root 之类），目录名带随机串，别让人猜到。

```bash
MAIMAI_QR_PUBLIC_DIR=/var/www/qr-9f3c1a7d2e
MAIMAI_QR_PUBLIC_URL=https://your-host/qr-9f3c1a7d2e
```

## 四、定时

systemd（推荐）：

```ini
# /etc/systemd/system/maimai-bot.service
[Unit]
Description=Maimai earning chain
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/opt/maimai-earning-bot
Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
ExecStart=/opt/maimai-earning-bot/.venv/bin/python -m maimai_bot.chain
TimeoutStartSec=1800
StandardOutput=append:/opt/maimai-earning-bot/chain.log
StandardError=append:/opt/maimai-earning-bot/chain.log

[Install]
WantedBy=multi-user.target
```

```ini
# /etc/systemd/system/maimai-bot.timer
[Unit]
Description=Run the maimai earning chain every 30 minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=30min
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
systemctl daemon-reload
systemctl enable --now maimai-bot.timer
systemctl list-timers maimai-bot.timer
```

或者用 cron：

```cron
*/30 * * * * cd /opt/maimai-earning-bot && .venv/bin/python -m maimai_bot.chain >> chain.log 2>&1
```

## 五、登录态只能在一处用

**脉脉的登录态存在浏览器 profile 里，同一个 profile 同一时刻只能被一个进程打开。**
两个地方同时跑必然互相抢锁，症状是「未登录」（不是报错，很难往「进程冲突」上想）。

所以：**搬到服务器之后，把本机那条链停掉**，别两边都跑。
本机那条链还在的话，至少要把脉脉那几轮摘掉。

## 六、上云后才发现的三个坑

1. **整条链要有互斥锁**。一轮要跑几分钟，下一轮被 timer 拉起来时两个进程抢
   同一个 profile，第二轮全部「profile 被占用」然后静默跳过——**看起来是绿的，
   其实一个字都没干**。`chain.py` 里已经有一把 `.chain.lock`。
2. **登录态要预检**。会话只活 24 小时左右，服务器上没人能扫码。开跑前先探一次，
   掉了就把二维码推给你扫，续上了再跑后面的；不预检的话八轮全撞登录页，
   只会刷八条一样的失败通知。
3. **话题名带标点时整句搜不到**。脉脉的搜索面板按词匹配，
   「做了十几年开发，被裁后怎么找工作？」这样带问号的整句匹配不上，
   于是判定「没选中话题」拒绝发布，白写一篇稿子。`topic_post.py` 里
   `search_queries()` 会依次试：整句 → 剥标点 → 最长的一段。

## 七、看日志

```bash
tail -f /opt/maimai-earning-bot/chain.log          # 整链
tail -f /opt/maimai-earning-bot/earn_latest.md     # 最近抓到的活动
```

各模块自己的日志落在**当前目录**（`earn_state.json` 旁边那批 `.log`/`.md`）。

## 八、素材

`topic_post.py` 写正文时用你给它的 `writer(prompt)` 回调；默认走 `.env` 里的
OpenAI 兼容接口。要用自己的素材，把 `write_body` 的 `writer` 换成读本地文件即可。
