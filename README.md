# astrbot_plugin_amagi_douyin_push 🎬

一个 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 插件，用于**监控抖音用户的视频更新和直播状态**，实时推送开播提醒与视频发布通知到指定会话。

> 🅱️ **附属功能：B 站订阅（可选）** — 同一个插件内还可以监控 **B 站 UP 主的新投稿、非视频动态（图文/专栏/转发）与开播/下播**，
> 配置 `enable_bilibili: true` 后即可用 `/bili_push_sub` 订阅，卡片为本地 Pillow 自绘的 B 站风格。
> 该功能默认关闭，**不影响抖音侧的既有行为**；B 站数据同样走 amagi 桥接，无需再装第二个插件。

数据抓取基于 [amagi](https://github.com/ikenxuan/amagi)（Node.js SDK）。**无需 git 子模块、无需 pnpm、无需手动构建**：
插件首次启动时自动用 npm 安装官方包 `@ikenxuan/amagi`（该包已内置构建产物）到插件目录下的 `.amagi/`，
随后拉起常驻的 amagi HTTP 服务，Python 侧通过本机端口调用抖音网页版接口。

> 📌 **订阅语义**：视频与直播订阅**均锚定主播用户（sec_uid / 用户主页 URL）**。
> 直播监控无法仅凭直播间房间号解析主播身份，请使用 `/dy_sub live <主播主页URL>`。

---

## ✨ 功能特性

- 📹 **视频监控** — 轮询检测订阅用户的抖音视频发布，有新作品时自动推送
- 🔴 **直播监控** — 按用户轮询主播是否开播，开播/下播时自动推送通知
- 👥 **@全体成员** — 支持开播或发视频时 @全体成员（发送前会**实际校验**机器人权限与剩余次数）
- 🔄 **更新订阅** — 重复订阅同一用户可直接更新 @全体 标志
- 📋 **订阅管理** — 列表查看、取消订阅、全局管理查看
- 🔍 **用户查询** — 查看抖音用户信息（昵称、粉丝数等）
- 🖼️ **图片卡片推送** — 可选（`rai`）用模板渲染视频/直播卡片；渲染结果会**校验并重试**，
  失败自动降级为「纯文本 + 抖音封面原图」
- ⏱️ **私聊/群聊分开的推送延迟** — `push_delay_private` / `push_delay_group` 分别设置（如私聊 0 秒、群聊 300 秒）；
  延迟在后台排队执行，不阻塞轮询，排队中不会被误标成"已发送"；直播上下播可用 `live_ignore_delay` 免延迟
- ⚡ **本地渲染（默认）** — `card_engine=local` 时用 **Pillow 自绘卡片**：不依赖任何外部渲染服务、
  不吃内存（~30MB）、单张约 **0.2 秒**（远程文转图要 2~5 秒），小内存机器也能放心开
- 🖨️ **尺寸与清晰度对齐 B 站插件** — 输出倍率 `card_scale`（默认 4）→ 成品约 **1616px 宽**
  （B 站插件约 1440px）；文字按倍率矢量重绘，放大后依然锐利；竖版封面两侧用**封面自身的模糊图**铺底
- 📐 **尺寸自适应** — 卡片超出平台图片限制时自动改以文件（File）发送，不再被平台拒收
- ♻️ **渲染缓存** — 同一视频被多个会话订阅时只渲染一次；发送失败自动降级重发，推送不丢
- 🅱️ **B 站订阅（附属功能，默认关闭）** — 开启 `enable_bilibili` 后，用 `/bili_push_sub` 订阅 B 站 UP 主：
  新投稿（自动过滤置顶旧作）、**非视频动态**（图文/纯文字/专栏/转发，`/bili_push_sub dynamic`）与开播/下播推送，
  卡片为 B 站粉色风格的**本地 Pillow 自绘**；
  B 站凭据留空时会**自动借用 `astrbot_plugin_bilibili` 已保存的登录信息**，无需重复填写
- 🧩 **amagi 数据桥接** — 插件自动拉起常驻 Node 进程运行 amagi HTTP 服务，本地调用抖音/B 站网页版接口
- 📱 **扫码登录 `/dy_login`** — 管理员在群里直接扫码即可换 Cookie：插件用**无头 Chromium**打开抖音登录页、
  点出登录弹层、把二维码发到会话里，你扫完自动保存凭据并重启桥接；凭据单独存插件数据目录（0600），
  **不会被 WebUI 改配置/升级插件时重写成空值**（这正是"桥接未就绪"最常见的坑）
- 🖥️ **WebUI「抖音登录」面板** — AstrBot 管理面板 → 插件 → 抖音推送 → 打开「抖音登录」页面：
  页面里直接显示登录二维码（自动刷新）、扫码后自动保存 Cookie 并重启桥接；也可手动粘贴 Cookie。
  页面同时显示 Cookie 签发/到期时间与剩余天数
- ⏰ **Cookie 到期/失效主动提醒** — 解析 `sid_guard` 的签发时间与有效期，在到期前（7/3/1 天各一次）
  以及接口提示"需要重新登录"或已过期时，主动发消息提醒你重新登录（同一份 Cookie 不重复刷屏）

---

## 📦 安装

### 前置要求

| 软件 | 说明 |
|------|------|
| Node.js ≥ 18 | amagi 运行环境（自带 npm，用于自动安装 amagi） |
| Python ≥ 3.9 | AstrBot 环境 |

### 1. 在 AstrBot WebUI 中安装

插件市场搜索安装，或用仓库链接安装：

```
https://github.com/Fire0King/astrbot_plugin_amagi_douyin_push
```

AstrBot 会把插件放进 `AstrBot/data/plugins/astrbot_plugin_amagi_douyin_push/`。

也可以手动克隆（**不需要** `--recurse-submodules`）：

```bash
cd AstrBot/data/plugins
git clone https://github.com/Fire0King/astrbot_plugin_amagi_douyin_push.git
```

### 2. amagi 运行时（自动，无需操作）

插件启动时会自动完成以下流程，**通常不需要你手动做任何事**：

1. 检查插件目录下 `.amagi/` 是否已有 amagi 运行时
2. 没有则执行 `npm install @ikenxuan/amagi@6.6.0`（默认走 npmmirror 源）
3. 定位 `dist/default/index.mjs` 并拉起桥接进程

安装日志与桥接日志位于 AstrBot 数据目录：

```
AstrBot/data/plugin_data/astrbot_plugin_amagi_douyin_push/amagi_bridge/
├── provision_*.log   # npm 安装日志
├── bridge.out.log    # 桥接 stdout
└── bridge.err.log    # 桥接 stderr
```

> 💡 如果自动安装失败（例如网络不通），可手动执行一次，之后插件会直接复用：
> ```bash
> cd AstrBot/data/plugins/astrbot_plugin_amagi_douyin_push
> mkdir .amagi && cd .amagi
> npm install @ikenxuan/amagi@6.6.0 --registry https://registry.npmmirror.com
> ```
> 完成后在 WebUI 里重载插件（或执行 `/dy_bridge_restart`）。

> 💡 如果你已有一份 amagi 源码仓库，也可以打开插件配置里的 `amagi_dir` 指向它，
> 插件会自动识别 `packages/core/dist/default/index.mjs`（需自行 `pnpm build` 过）。

### 3. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 4. 配置 Cookie

> 💡 **推荐直接扫码**：装好后在群里发 `/dy_login`（管理员），用抖音 App 扫二维码即可，不用手抄 Cookie。
> 扫码保存的凭据优先级高于配置，也不会因为 WebUI 保存设置/升级插件被清空。
>
> 扫码登录需要**一次性**装好浏览器（容器内执行，可选，仅扫码用到）：
>
> ```bash
> # 国内加速（实测 9.6MB/s，官方源约 0.9MB/s）
> PLAYWRIGHT_DOWNLOAD_HOST=https://registry.npmmirror.com/-/binary/playwright \
>   python3 -m playwright install --with-deps chromium
> ```
>
> 容器被重建后需要重装一次（插件更新不影响，缓存在容器内 `/root/.cache/ms-playwright`）。

也可以用下面的配置项手动填 Cookie：

| 配置项 | 说明 |
|-------|------|
| `douyin_cookie` | 抖音网页版 Cookie（可留空：用 `/dy_login` 扫码登录即可） |
| `douyin_live_cookie` | 备用 Cookie（可选，留空时回退使用 `douyin_cookie`） |
| `poll_interval` | 轮询间隔（秒），默认 60，最小 10 |
| `enable_live_monitor` | 是否开启直播监控，默认开启 |
| `amagi_port` | 桥接监听端口（默认 48211，本机 127.0.0.1） |
| `amagi_dir` | amagi 运行时目录（默认 `.amagi/`，一般无需修改） |
| `amagi_version` | amagi 版本（默认 6.6.0，一般无需修改） |
| `npm_registry` | npm 源（默认 npmmirror，国内建议保持） |
| `node_path` / `npm_path` | node / npm 可执行文件路径（留空自动查找） |
| `rai` | 图片卡片推送开关（渲染引擎见 `card_engine`） |
| `card_engine` | 卡片渲染引擎：`local`=Pillow 本地自绘（默认，不依赖外部服务）；`html`=AstrBot 文转图（远程 t2i，可能不稳定） |
| `card_quality` | 本地卡片 JPEG 质量，默认 88（50-95） |
| `card_scale` | 本地卡片输出倍率，默认 4 → 成品约 1616px 宽（与 B 站插件同级）；嫌大/嫌小可调 1~6 |
| `font_path` | 本地卡片的中文字体路径，留空自动探测（容器内一般无需填写） |
| `render_cache_limit` | 渲染结果缓存条数上限，默认 32 |
| `push_delay_private` | **私聊推送延迟（秒）**：默认 0（发现就推）；如 60 = 私聊延迟 1 分钟 |
| `push_delay_group` | **群聊推送延迟（秒）**：默认 0（发现就推）；如 300 = 群聊延迟 5 分钟（私聊不受影响） |
| `live_ignore_delay` | 直播开播/下播是否忽略上面的延迟，默认开启（推荐：开播晚几分钟就没意义了） |
| `login_timeout` | `/dy_login` 扫码登录等待秒数（60-600，默认 180），超时二维码作废 |
| `cookie_notify` | 抖音 Cookie 到期/失效时主动提醒，默认开启 |
| `cookie_notify_warn_days` | 提前多少天开始提醒即将过期（默认 7，还会在剩 3 天、1 天时各提醒一次） |
| `cookie_notify_interval_secs` | 检查 Cookie 有效期的间隔（秒，默认 1800） |
| `cookie_notify_umo` | 提醒发往哪个会话（`unified_msg_origin`）；留空时自动发给所有有订阅的会话 |
| `reconnect_silent` | 重连静默：距上次成功推送超过 6 小时（断电/断网/长期失败）时，恢复后先静默一个轮询周期，避免积压更新一次性刷屏，默认关闭 |
| `enable_bilibili` | **B 站订阅（附属功能）**：开启后可用 `/bili_push_sub` 订阅 UP 主投稿与开播，默认关闭 |
| `bilibili_dynamic_max_push` | B 站动态每次检查最多推送的新动态条数（默认 5，防止一次补推刷屏） |
| `bilibili_cookie` | B 站凭据：留空时自动借用 `astrbot_plugin_bilibili` 已保存的登录信息；也可手动填 `SESSDATA=xxx; bili_jct=xxx; buvid3=xxx` |

#### 获取 Cookie

1. 用浏览器打开 [www.douyin.com](https://www.douyin.com) 并登录
2. 按 `F12` 打开开发者工具 → `Application` → `Cookies`
3. 全选所有 Cookie 并复制完整字符串
4. 粘贴到插件配置的 `douyin_cookie` 字段
5. **保存配置后重载插件**（或管理员执行 `/dy_bridge_restart`）

#### WebUI「抖音登录」面板

在 AstrBot 管理面板 → **插件** → 抖音推送 → 打开 **「抖音登录」** 页面，可以：

- 查看当前 Cookie 状态：来源、签发时间、到期时间、剩余天数、接口登录态；
- 点「开始扫码登录」生成二维码（约 1 分钟自动换一张，页面会自动刷新），
  用抖音 App 扫码并在手机上确认后，插件自动保存凭据、重启桥接并验证接口；
- 若抖音触发「二次安全验证」（该验证页只出现在后台浏览器里，手机上无法完成），
  或扫码不便时，可直接用「手动粘贴 Cookie」：电脑浏览器登录 douyin.com 后按 F12 → Network →
  任选一个 douyin.com 请求 → Request Headers 里复制 `Cookie:` 整段粘贴保存。

**Cookie 有效期说明**：抖音 Web 登录态由 `sessionid` 决定，`sid_guard` 里写明签发时间与有效期（通常 60 天），
到期只能重新登录（没有 refresh token 自动续期，定时请求也不会延长）。插件会在到期前 7/3/1 天、
已过期或接口提示需要重新登录时主动提醒。

### 5. 重载插件

在 WebUI 插件管理处点击「重载插件」。

---

## 📖 命令说明

### 用户命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `/dy_sub <URL/sec_uid> [选项]` | 订阅视频**和**直播 | `/dy_sub https://www.douyin.com/user/MS4wLjABAAAA...` |
| `/dy_sub video <URL/sec_uid> [选项]` | 仅订阅视频 | `/dy_sub video MS4wLjABAAAA...` |
| `/dy_sub live <URL/sec_uid> [选项]` | 仅订阅直播（按主播用户） | `/dy_sub live MS4wLjABAAAA... live_atall` |
| `/dy_unsub <ID> [video/live]` | 取消订阅 | `/dy_unsub MS4wLjABAAAA... video` |
| `/dy_sub_list` | 列出当前会话订阅 | `/dy_sub_list` |
| `/dy_info <URL/sec_uid>` | 查询抖音用户信息 | `/dy_info MS4wLjABAAAA...` |
| `/dy_test [live] <URL/sec_uid>` | 测试推送（不保存订阅） | `/dy_test live MS4wLjABAAAA...` |

### @全体 选项

| 选项 | 效果 | 权限 |
|------|------|------|
| `at_all` | 发视频**和**开播时 @全体成员 | 管理员 |
| `live_atall` | **仅**开播时 @全体成员 | 管理员 |
| _(不填)_ | 不 @全体成员 | — |

> **提示**：重复订阅同一用户可直接更新 @全体 标志，不会报“已存在”。

#### 示例

```bash
# 订阅用户（视频+直播），视频/开播时 @全体
/dy_sub https://www.douyin.com/user/MS4wLjABAAAA... at_all

# 仅订阅视频
/dy_sub video MS4wLjABAAAA...

# 仅订阅直播，开播 @全体
/dy_sub live MS4wLjABAAAA... live_atall

# 更新已有订阅（取消 @全体）
/dy_sub MS4wLjABAAAA...

# 查看用户信息
/dy_info MS4wLjABAAAA...
```

### 🅱️ B 站命令（需先开启 `enable_bilibili`）

| 命令 | 说明 | 示例 |
|------|------|------|
| `/bili_push_sub <UID/主页URL> [选项]` | 订阅投稿**和**直播 | `/bili_push_sub https://space.bilibili.com/525972018` |
| `/bili_push_sub video <UID/主页URL> [选项]` | 仅订阅投稿 | `/bili_push_sub video 525972018` |
| `/bili_push_sub dynamic <UID/主页URL> [选项]` | 仅订阅非视频动态（图文/纯文字/专栏/转发） | `/bili_push_sub dynamic 525972018` |
| `/bili_push_sub live <UID/主页URL> [选项]` | 仅订阅直播 | `/bili_push_sub live 525972018 live_atall` |
| `/bili_unsub <UID> [video/live/dynamic]` | 取消订阅 | `/bili_unsub 525972018 dynamic` |
| `/bili_list`（别名 `/B站订阅列表`） | 列出当前会话的 B 站订阅 | `/bili_list` |
| `/bili_info <UID/主页URL>` | 查询 UP 主信息（昵称/粉丝数） | `/bili_info 525972018` |
| `/bili_test [live|dynamic] <UID/主页URL>` | 测试推送（不保存订阅） | `/bili_test dynamic 525972018` |

- B 站订阅同样支持上面那张表的 `at_all` / `live_atall` 选项；**下播不 @全体**，避免打扰。
- 抖音与 B 站的订阅**互相独立**（同一 UID 也不会串台），`/dy_sub_list` 与 `/bili_list` 各看各的。
- 首次订阅后的第一轮扫描只记录基线（不会把历史投稿一次性推完），之后才有新内容推送。
- `dynamic` 订阅**不包含投稿视频**（视频仍由 `video` 订阅负责，避免同一条被推两遍）；置顶旧动态不会触发推送，
  一次检测到多条新动态时最多推送 `bilibili_dynamic_max_push` 条（旧→新）。

### 管理员命令

| 命令 | 说明 |
|------|------|
| `/dy_clear` | 清空当前会话所有订阅（抖音 + B 站） |
| `/dy_global_list` | 查看所有会话的订阅 |
| `/dy_global_unsub <UMO> <UID> [bilibili]` | 删除指定会话指定用户的订阅（末尾加 `bilibili` 则删 B 站订阅） |
| `/dy_bridge_restart` | 重启 amagi 桥接（改 Cookie/端口后执行，会重新检查 amagi 运行时，并重新读取抖音/ B 站凭据） |
| `/dy_login` | **扫码登录抖音**：发二维码到当前会话，扫完自动保存凭据并重启桥接（需先装 chromium，见安装第 4 节） |
| `/dy_status` | 查看插件与桥接运行状态（含推送状态/上次推送成功时间/渲染缓存/凭据来源/B 站监控与凭据状态） |

---

## 🔧 项目结构

```
astrbot_plugin_amagi_douyin_push/
├── main.py                  # 插件入口 & 命令
├── metadata.yaml            # 插件元数据
├── _conf_schema.json        # 配置定义
├── requirements.txt         # Python 依赖
├── .amagi/                  # amagi 运行时（自动创建，npm 安装，不入库）
├── amagi_bridge/
│   └── server.mjs           # Node 桥接入口（启动 amagi HTTP 服务）
├── core/
│   ├── douyin.py            # 抖音数据适配（profile/作品/直播快照）
│   ├── douyin_login.py      # 扫码登录：无头浏览器出二维码 + 抓 Cookie
│   ├── credential_store.py  # 凭据落盘（plugin_data/credential.json，0600，优先于配置）
│   ├── bilibili.py          # B 站数据适配（投稿动态/直播状态/用户名片，附属功能）
│   ├── models.py            # 数据模型（订阅记录带 platform 字段）
│   ├── data_manager.py      # 数据持久化
│   └── utils.py             # 工具函数
└── services/
    ├── amagi_service.py     # 桥接进程管理 + HTTP 调用（抖音/B 站共用）
    ├── listener.py          # 后台轮询监听 + 消息链构建（抖音/B 站分平台调度）
    ├── dispatcher.py        # 通知发送出口（静默模式/发送结果/成功回调）
    ├── subscription_service.py  # 订阅管理（按 platform 隔离）
    ├── renderer.py          # 消息渲染（引擎分派：local / html）
    └── card_renderer.py     # Pillow 本地卡片自绘（不依赖 t2i，含 B 站粉色卡）
```

---

## 🚨 常见问题

### Q1: 提示“未找到 amagi 运行时 / 未检测到 npm”

**原因**：插件会自动用 npm 安装 amagi；若系统没装 Node.js（或 AstrBot 进程的 PATH 里找不到 node/npm），
自动安装就无法进行。

**解决**：
1. 安装 [Node.js](https://nodejs.org/) ≥ 18（安装包自带 npm），**重启 AstrBot** 使其继承新的 PATH；
2. 若 node 装在非标准位置，可在插件配置里填写 `node_path` 与 `npm_path`；
3. 或手动安装一次，插件之后会直接复用：
   ```bash
   cd AstrBot/data/plugins/astrbot_plugin_amagi_douyin_push
   mkdir .amagi && cd .amagi
   npm install @ikenxuan/amagi@6.6.0 --registry https://registry.npmmirror.com
   ```
   然后在 WebUI 里**重载插件**（或执行 `/dy_bridge_restart`）。

> ✅ 旧版本要求 `git clone --recurse-submodules` 并手动 `pnpm build`，**现已完全不需要**。
> 如果你是从旧版本升级过来的，可以删掉遗留的 `amagi/` 目录，插件会改用 `.amagi/`。

### Q2: npm 安装失败（网络不通 / 超时）

**原因**：访问 npm 源失败。

**解决**：插件默认使用国内可直连的 `https://registry.npmmirror.com`。
若你的环境需要走代理或其他镜像，改插件配置里的 `npm_registry` 即可，例如：

| 场景 | `npm_registry` 建议值 |
|------|----------------------|
| 国内直连（默认） | `https://registry.npmmirror.com` |
| 官方源 / 有代理 | `https://registry.npmjs.org` |
| 私有镜像 | 你的镜像地址 |

改完执行 `/dy_bridge_restart` 重试（该命令会强制重新检查并安装）。

### Q3: 端口被占用（桥接一直未就绪）

在插件设置里修改 `amagi_port`（如 48212）后重载插件。若残留了旧的 node 进程，请先结束它再重载。

### Q4: 为什么不用 git 子模块 / 不需要 pnpm 了？

AstrBot WebUI 通过仓库链接安装插件时不会拉取 git 子模块，旧方案会导致 `amagi/` 目录为空、插件无法启动。
而 amagi 官方 npm 包发布时**已内置构建产物**（`dist/*`），所以现在改为运行时 `npm install @ikenxuan/amagi`，
既不需要子模块，也不需要 pnpm 与本地构建。

### Q5: 为什么直播订阅不能用直播间房间号？

amagi 的直播间接口要求同时提供内部 `room_id` 与 `web_rid`，无法从一串房间号可靠解析出主播身份。
因此直播监控改为按主播用户（sec_uid）轮询，请使用 `/dy_sub live <主播主页URL>`。

### Q6: 订阅了但对方更新了没有推送？

按下面顺序排查（管理员执行 `/dy_status` 可一次看到全部关键状态）：

1. **看「监听服务」是否为 🟢 运行中**
   若为 🔴 已停止，说明后台轮询没在跑 —— 这会导致**日志里几乎没有任何输出**。
   v1.0.2 已修复导致该现象的缺陷（订阅/取消订阅后重启监听的任务竞态），请升级后重载插件。
2. **看「上次视频扫描」是否在持续推进**
   若长时间停在「尚未扫描」或不再更新，说明轮询卡住或桥接不可用。
3. **看「amagi 桥接」与「amagi 运行时」**
   桥接未就绪时插件会每隔 5 分钟打印一条 `amagi 桥接未就绪, 本轮跳过检查 ...` 警告，
   里面带有具体原因（Cookie 未配置 / Node 未安装 / npm 安装失败等）。
4. **首次订阅只记基线，不推送（视频与直播都是）**
   - 视频：订阅后的第一次扫描只记录「当前最新视频」作为基线并写入日志：
     `首次记录用户 xxx 的最新视频: yyy (仅记录基线, 不推送; 之后的更新才会推送)`。
     之后该用户**新发布**的作品才会推送。若你订阅之后对方一直没发新作品，就不会有消息。
   - 直播：第一次扫描只记录当前是否在播，日志为
     `首次记录用户 xxx 的直播状态: 直播中/未开播 (仅记录基线, 不推送; 之后的状态变化才会推送)`。
     所以**订阅时主播正在直播不会立刻收到「开播啦」**（那是误报），要等下一次真正开播。
   - 从旧版本升级后第一次扫描同样只补基线、不推送（防止刷屏）。
5. **确认推送目标会话正常**
   推送失败会在日志中输出 `推送视频消息失败: ...` / `推送直播消息失败: ...`，例如平台侧风控或权限问题。

### Q7: 主播有置顶作品，会不会误推或漏推？

不会。抖音用户作品列表会把**置顶作品排在最前面**，而置顶作品往往是旧作，
因此插件**不依赖列表顺序**判断新旧，而是：

- 以作品自带的 `create_time`（发布时间）为准：只有「发布时间不早于基线」的作品才算新作品；
- 用 `is_top`（1=置顶）识别置顶作品，列表首位是置顶旧作时不会被误当成新作品；
- 置顶作品里如果有**新发布**的（主播发完就置顶），仍然会正常推送 —— 因为它同时满足时间条件。

首次订阅时基线取「发布时间最新」的作品，而不是列表首位（首位可能是置顶旧作）。
旧版本升级后第一次扫描只补基线、不推送。

### Q8: 开播/下播判断是否精确？

直播状态取自抖音用户主页接口，优先级为 `user.live_room.status`（2=直播中/4=未开播）> `user.live_status`（1=直播中）。
判定常量集中在 `core/douyin.py` 顶部并有注释。

- 用管理员命令 `/dy_test live <用户>` 可直接查看**本次判定依据**（用了哪个字段、原始值是多少），
  便于对照你账号实际所见来校准。
- 若某个响应里两个字段都缺失或值无法解析，插件会视为「状态未知」并跳过本轮，
  **不会**误报成「已下播」（避免下播↔开播来回刷屏）。
- 若你实测发现状态值与预期不符（不同账号/时间点抖音可能调整字段），只需调整
  `USER_LIVE_STATUS_ON` / `ROOM_STATUS_LIVE` 两个常量或上面的判定优先级即可。

### Q9: 推送时出现 `rich media transfer failed` (retcode 1200)，或推送后群里什么都没收到？

**原因**：这不是抖音数据获取的问题，而是**图片这一跳**发不出去。开启 `rai`（图片卡片）后，
插件把卡片图交给 AstrBot，AstrBot 以 base64 转给协议端（NapCat），再由 QQ 上传到腾讯富媒体服务器；
上传失败时 OneBot 返回 `retcode 1200`（`rich media transfer failed`）。
由于图片与链接在**同一条消息**里，失败会让**整条推送**一起丢失。

**插件已经内置的三层防护**（一般无需人工干预）：

1. **渲染结果校验 + 重试**：拿到图片路径不等于拿到图片 —— 上游 t2i 服务可能返回空内容或错误页
   （典型表现：`data/temp/io_temp_img_*.jpg` 只有 0 字节）。插件要求文件存在、体积 > 4KB、
   且能被 PIL 完整解码，最多尝试 3 次（间隔 2 秒），日志会打印
   `卡片渲染结果无效 (尝试 1/3)` / `渲染图片失败 (尝试 1/3)`。
2. **降级重发**：渲染彻底失败、或图片发送失败时，自动改用「纯文本 + **抖音封面原图**」重发
   （封面由协议端自行下载，不经过 t2i 渲染服务），保证通知不丢、图也还在。
3. **尺寸自适应**：卡片超出平台图片限制（体积 > 10MB、高度 > 25000；Telegram 另有
   `宽+高 ≤ 10000` 与长宽比 ≤ 20 的限制）时，自动改为**文件**发送，而不是被平台拒收。

**如果推送仍然失败**，按下面排查：

1. 前端日志：日志里若出现 `渲染图片失败: 已尝试 3 次`，说明 AstrBot 的文转图（t2i）服务本身不可用
   （常见于远程 t2i 端点返回空内容）——这是 AstrBot 侧的问题，可检查/更换其文转图端点，
   或[自部署 t2i 服务](https://docs.astrbot.app/others/self-host-t2i.html)；在此之前把插件的 `rai` 关掉即可；
2. 协议端：用一张几十 KB 的小图让机器人发到同一会话做对照。小图也失败说明问题在协议端/账号侧
   （重启 NapCat 重新登录、把 NapCat 与 QQ 升级到匹配版本、换个会话排除群级限制、确认未被风控）；
3. 用 `/dy_status` 查看「推送状态」（是否处于重连静默）与「上次推送成功」时间，
   确认通知是否只是被静默模式丢弃。

### Q10: 日志每 60 秒重复刷 `已启动 amagi 桥接 (pid=...)` / `amagi 桥接就绪`？

**原因**：这两行**只在"重新拉起了一个 node 进程"时打印**，桥接健康时整个生命周期只出现一次。
每 60 秒（= `poll_interval`）成对出现且 **pid 每次都变**，说明插件认定桥接"没在运行"，于是每个
轮询周期都重新拉起一个 —— 而真正在干活的是**上一个进程没退干净留下的残留进程**：

```
残留进程占着 48211
  → 插件新拉起的进程 listen 失败, 但旧版 server.mjs 会**无条件打印 ready** 后静默退出
  → 插件的健康检查被残留进程的响应骗过(握手成功 → 判定"就绪")
  → 下一轮发现子进程已死 → 再拉一个 …… 死循环(全程不报错)
```

**判断方法**（在宿主机执行）：

```bash
nsenter -t $(docker inspect -f '{{.State.Pid}}' astrbot) -n ss -lptnp | grep 48211   # 谁在监听
docker exec astrbot grep -c ready /AstrBot/data/plugin_data/astrbot_plugin_amagi_douyin_push/amagi_bridge/bridge.out.log
docker logs -t astrbot | grep -c "已启动 amagi 桥接"
```

若监听者的 pid **不在**日志里那串 pid 中，就是残留进程。

**解决**：

1. 执行 `/dy_bridge_restart`（v1.1.1 起会自动清理残留进程后重启）；
2. 或手动结束残留进程：`kill $(nsenter -t <容器pid> -n ss -lptnp | awk '/48211/{match($0,/pid=[0-9]+/);print substr($0,RSTART+4,RLENGTH-4)}')`，
   等一个轮询周期，插件会拉起一个能正常绑定的桥接（本次循环随即停止）；
3. v1.1.1 起 `amagi_bridge/server.mjs` 会**先做端口预检**并在监听失败时**大声报错退出**，
   不再出现"假就绪 + 静默自杀"；插件侧也会检测到"端口已有监听但不是我拉起的进程"并**直接复用**，
   不再盲目重复拉起。

### Q11: 图片卡片为什么默认改成"本地渲染"了？想用回 HTML 模板怎么办？

**原因**：AstrBot 的 `html_render` 走的是**远程文转图（t2i）服务**（官方端点部署在国外），
实测有两个问题：

- **会抖**：官方端点曾返回 `502 Bad Gateway` / `503 no available server`，而 AstrBot 的
  `download_image_by_url` **不校验 HTTP 状态码**，会把错误页当图片存下来 —— 表现为"渲染成功了但图是坏的"；
- **会慢**：单张卡片 2.4~4.7 秒（跨洋请求）。

而自部署 t2i 需要跑 Chromium（常驻+峰值 300~600MB），1.7G 内存的小机器**扛不住**（还可能触发
OOM Killer 把 NapCat/AstrBot 干掉）。

因此 v1.2.0 起默认 `card_engine=local`：用 Pillow 直接在插件进程内画卡片 ——
**不依赖任何外部服务、内存 ~30MB、单张约 40ms**。字体自动探测系统中文（容器内已有 `NotoSansCJK`），
找不到时可用 `font_path` 指定。

**想用回 HTML 模板**（例如你已自部署了 t2i 服务）：把 `card_engine` 改成 `html` 即可，
两条渲染路径都保留了校验/重试与失败降级。

**本地渲染的取舍**：版式是代码绘制的（圆角卡片 + 圆形头像 + 封面 contain 居中 + 统计图标），
观感与 HTML 模板接近但不完全相同；统计图标用矢量绘制而非 emoji（避免依赖 emoji 字体）。
**成品尺寸**由 `card_scale` 控制（默认 4 → 约 1616px 宽，和 B 站插件卡片同级；`1` 就是原来的 404px）。

> 💡 **素材下载的 Referer**：各平台图床对 Referer 很敏感 —— 抖音 CDN 需要抖音 Referer，
> 而 B 站图床（`i0.hdslb.com`）拿到抖音 Referer 会**直接 403**（封面变成灰色占位、整张卡明显变小）。
> 因此插件会**按图片域名挑 Referer**，失败再兜一次"不带 Referer"，两边都能正常取图。

### Q12: B 站订阅怎么用？为什么默认是关闭的？

**开启方式**：在 WebUI 配置里把 `enable_bilibili` 打开（或手动写 `"enable_bilibili": true`），重载插件，
然后 `/bili_push_sub 525972018` 即可。

**为什么默认关闭**：这是**附属功能**（抖音插件顺带做的 B 站支持），不开启时完全不会扫描 B 站、
也不会占用额外的接口调用，保持抖音侧的原有行为不变。它存在的意义是"以前装的 B 站插件万一哪天用不了，
这边还能顶上"，所以做成了开关而不是默认行为。

**凭据从哪来**：B 站接口对未登录请求很吝啬（拿不到完整投稿列表、直播间状态也可能拿不到），所以需要凭据：

1. 插件会**自动借用** `astrbot_plugin_bilibili` 已保存的登录信息
   （`data/plugin_data/astrbot_plugin_bilibili/astrbot_plugin_bilibili.json`
   或 `data/config/astrbot_plugin_bilibili_config.json`），你什么都不用填；
2. 想自己填就在 `bilibili_cookie` 里粘贴 `SESSDATA=xxx; bili_jct=xxx; buvid3=xxx`（整段 Cookie 也行）。

`/dy_status` 会显示 `B站监控: 已开启 (凭据已配置, 订阅 N)`，凭据没配上会明确提示。
改了凭据后执行 `/dy_bridge_restart` 让它重新读取。

**支持的范围**：**投稿视频**（`DYNAMIC_TYPE_AV` 动态，自动跳过置顶旧作）与**开播/下播**。
图文/转发/专栏动态暂不推送；开播状态以 `liveStatus` 为准，接口给不出确定状态时**按"未知"处理**，
不会误判成下播。

### Q13: 日志里偶尔出现 `amagi 请求失败 (code=500): 抖音数据获取失败 ({})`，是我 Cookie 过期了吗？

**基本不是**，这是**上游偶发失败**（amagi → 抖音网页接口抽风），实测特征：

- 发生率约 **1% 的轮询**，且是**散落的**（某天 16 次分布在 11 个不同小时里，不是成片失败）；
- 同一时刻直接打桥接接口往往**秒回正常**（实测连续 6 次全部成功、每次 0.6 秒返回 18 条作品）；
- 与机器负载无关（失败时刻机器完全空闲），Cookie 里的 `sessionid`/`ttwid` 等也都在。

**v1.3.1 起插件会自动兜住它**：

1. **自动重试**：桥接返回 `code>=500` 时自动隔 1 秒、2.5 秒各重试一次（网络超时**不**重试，避免拖长轮询周期）；
   绝大多数抖动因此对用户完全无感，日志里只会多一行 `amagi 上游偶发失败, 1s 后重试`。
2. **日志分级**：单个订阅项**首次**失败只记 `WARNING`（并提示"下一轮会重试"），**连续 ≥3 次**才升级为 `ERROR`，
   恢复后补一行 `已恢复正常`，不再被 1% 的抖动刷屏。
3. **可观测**：`/dy_status` 增加 `上游重试: ↻ 上游偶发失败已重试 N 次 (恢复 M 次)` 与 `连续失败项`。

**什么时候才需要你出手**：如果 `/dy_status` 里 `连续失败项` 一直挂着（比如连续十几分钟都是同一个用户），
或者重试后的报错变成了"Cookie 未配置/登录失效"，那就让管理员发一次 **`/dy_login` 扫码登录**（见 Q14）。

> 顺带一提：**不会丢更新**。失败的那一轮只是跳过检查，下一轮成功时仍会拿最新作品和基线（`last_video_id` /
> `last_video_time`）比对，该推的照推 —— 只是晚一个轮询周期。

### Q14: Cookie 失效了 / 提示"桥接未就绪"怎么办？—— `/dy_login` 扫码登录

**症状**：日志出现 `抖音 Cookie 未配置 (douyin_cookie), 跳过启动 amagi 桥接`，紧接着
`amagi 桥接未就绪, 本轮跳过检查 (cookie=未配置, ...)`；或者接口持续返回
`code=500 抖音数据获取失败`（上游提示"你的抖音 ck 可能已经失效"）。

**处理**（管理员，1 分钟）：在群里发

```
/dy_login
```

插件会：用无头 Chromium 打开抖音 → 点开登录弹层 → 把二维码图片发到当前会话 →
你**用抖音 App 扫码并在手机上点确认** → 自动保存凭据 → 重启 amagi 桥接 → 用真实接口验一次 → 回复
`✅ 抖音扫码登录成功（昵称 · 取到 N 条作品）`。

**为什么需要浏览器**：抖音的登录接口对非浏览器请求返回 JS 反爬挑战页（`__ac_` 那套），
纯 HTTP 拿不到票据，所以必须让真浏览器过一遍。第一次用需要按"安装 → 第 4 节"装一次 chromium（约 115MB）。

**凭据存在哪 / 为什么不会再丢**：扫码成功后写到
`data/plugin_data/astrbot_plugin_amagi_douyin_push/credential.json`（权限 0600），
**优先级高于配置项 `douyin_cookie`**。WebUI 保存设置、升级插件都不会动它；
之前那种"配置被重写成空值导致桥接不启动"的情况不会再发生。想改回手动 Cookie：删掉这个文件即可。

**二维码过期**：默认 180 秒（`login_timeout` 可调），过期就再发一次 `/dy_login`。

---

### Q15: 怎么让群聊晚一点推、私聊还是立刻推？

在插件配置里分别设置两个秒数即可：

| 配置项 | 含义 | 例子 |
|-------|------|------|
| `push_delay_private` | 私聊延迟（秒） | `0` = 私聊收到就推 |
| `push_delay_group` | 群聊延迟（秒） | `300` = 群聊延迟 5 分钟再推 |

**行为说明**：

- 延迟按**会话类型**判断（`GroupMessage` 走群聊延迟，其余走私聊延迟），与订阅来源无关；
  同一个 UP 主可以私聊立即收到、群聊晚 5 分钟收到；
- 延迟期间消息在**后台排队**（每条约一个独立任务），不会阻塞下一轮扫描，
  也不会被误标成"已发送"——`/dy_status` 里的「推送延迟」一行会显示当前排队条数；
- 排队中的推送**不占用渲染时机**：卡片在发送时才真正交给协议端，图片发失败会按配置自动降级为
  「纯文本 + 封面原图」；
- **直播开播/下播默认不受延迟影响**（`live_ignore_delay=true`）。开播晚 5 分钟就没意义了；
  如果你也想让直播延迟，把它关掉即可；
- 重启/重载插件会**丢弃**仍在排队中的推送（队列在内存里），不会补发；
- 延迟上限 3600 秒，填负数/非法值按 0 处理。

> 小提示：延迟只影响"推送时间"，检测与去重仍在发现时立即完成，所以不会因为延迟而重复推送同一条内容。

---

### Q16: 日志频繁出现「检查B站投稿失败 ... -352」怎么办？

**已在 v1.4.8 修复**：B 站数据改为**直连优先、amagi 兜底**。

原因：amagi 的 B 站动态请求在本环境会被 B 站风控返回 -352（同一份 Cookie 直连一律
code=0），表现为每几分钟失败一次、几乎一半轮询失败。现在插件直接用 Cookie 调
B 站官方接口（动态 / 直播状态 / 名片），只有直连失败时才回退 amagi。

如果升级后仍然失败：检查 B 站凭据是否有效（可看启动日志里的
`B站凭据: 已从 bilibili 插件数据借用`），或直接在配置里填 `bilibili_cookie`。

---

## 📄 许可证

本项目基于 MIT 许可证开源（运行期自动安装的 amagi 为 GPL-3.0，仅作本地运行依赖，不随本项目分发）。

## 🙏 致谢

- [AstrBot](https://github.com/AstrBotDevs/AstrBot) — 机器人框架
- [amagi](https://github.com/ikenxuan/amagi) — 抖音等平台 Node.js 数据 SDK
- [astrbot_plugin_bilibili](https://github.com/Soulter/astrbot_plugin_bilibili) — 参考实现的 B站推送插件
