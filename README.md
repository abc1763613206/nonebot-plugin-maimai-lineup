# nonebot-plugin-maimai-lineup

基于 MongoDB 的 NoneBot2（OneBot v11）舞萌 DX 机厅排卡人数统计与管理插件。

项目仓库：[https://github.com/abc1763613206/nonebot-plugin-maimai-lineup](https://github.com/abc1763613206/nonebot-plugin-maimai-lineup)

本插件源自此前 [KisuniHiyami](https://blog.hanlin.press/qbot) 中的「Maimai 排卡」模块完整源码。该功能在持续约两年的实际运行中收获了广泛好评，后因个人维护精力有限停止运营。鉴于短期内重新上线运营的可能性较低，现借助 Gemini 4 Neon 对源码中的私有配置与敏感信息完成脱敏与参数化整理后完整开源，供社区开发者与群管自行部署或二次开发参考。

得益于以华立官方机厅 ID 关联数据的设计，本插件支持跨群共享同一机厅的实时卡数，非常适合同一地区的多个音游群联合部署使用。

## 功能特性

- **华立官方机厅数据同步**：启动时自动拉取华立机厅列表（可配置开关），支持多关键词分页搜索及手动刷新。
- **跨群共享机厅、群内独立别名**：以华立官方机厅 ID 作为共享主键，各群可绑定互不干扰的本地别名，并支持添加自定义机厅。
- **快捷排卡指令**：支持 `<别名>+1`、`<别名>-1`、`<别名>=人数`、`<别名>几`、`jtj` 等常用排卡查询与维护方式。
- **回复补充说明**：更新排卡人数后，更新者本人可通过回复机器人消息附加或清除补充说明（如排队范围、机台维护情况等）。
- **自动备份与数据回滚**：每次变更自动备份上一状态，群管理员可通过 `<别名>回滚` 或命令回滚。
- **封禁与频率限制**：支持群内与全局封禁、解封及状态查询；单用户短时间内频繁操作会自动封禁并限制提示频率。
- **可选操作日志与自动清理**：支持通过开关控制是否将操作记录写入 `operation_logs`，并支持设置保留天数定期清理。
- **用户积分与排行榜**：记录用户有效查询与更新贡献，支持个人积分查询与全服排行榜。
- **每日定时清零**：支持配置每日自动清空普通机厅人数与查询计数（只读机厅保留人数）。
- **外部数据源插件扩展**：支持以独立插件形式接入第三方排卡人数接口，由内置调度器定时同步到指定机厅。
- **年度报告查询**：支持查询预先生成并存入 `annual_reports` 集合的个人与群组年度报告。
- **按群开关功能（可选）**：支持按需接入 `nonebot-plugin-rauthman` 实现分群启用或禁用服务。

## 环境要求

- Python >= 3.9
- NoneBot2 >= 2.2.0（`nonebot-adapter-onebot` v11）
- MongoDB >= 4.4

## 安装方式

### 方式一：从 GitHub 仓库直接安装

```bash
pip install git+https://github.com/abc1763613206/nonebot-plugin-maimai-lineup.git
```

如需同时安装 `nonebot-plugin-rauthman` 可选依赖：

```bash
pip install "nonebot-plugin-maimai-lineup[rauthman] @ git+https://github.com/abc1763613206/nonebot-plugin-maimai-lineup.git"
```

### 方式二：克隆源码安装

```bash
git clone https://github.com/abc1763613206/nonebot-plugin-maimai-lineup.git
cd nonebot-plugin-maimai-lineup
pip install -e .
# 如需启用 rauthman 可选依赖：pip install -e ".[rauthman]"
```

### 方式三：作为本地插件加载

将 `nonebot_plugin_maimai_lineup` 目录放入机器人项目的 `src/plugins/` 目录，并确保依赖已安装即可。

## 配置项

所有配置项均通过 NoneBot2 环境变量（`.env.*`）进行配置，完整示例见 [.env.example](.env.example)。

### MongoDB 配置

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_MONGO_URI` | `str` | `mongodb://127.0.0.1:27017/maimai_lineup` | MongoDB 连接字符串 |
| `MAIMAI_LINEUP_MONGO_DB` | `str` | `maimai_lineup` | MongoDB 数据库名称 |
| `MAIMAI_LINEUP_MONGO_APPNAME` | `str` | `maimai_lineup` | MongoDB 连接标识名（appName） |
| `MAIMAI_LINEUP_MONGO_SERVER_SELECTION_TIMEOUT_MS` | `int` | `10000` | 服务器选择超时（毫秒） |
| `MAIMAI_LINEUP_MONGO_CONNECT_TIMEOUT_MS` | `int` | `5000` | 建立连接超时（毫秒） |
| `MAIMAI_LINEUP_MONGO_SOCKET_TIMEOUT_MS` | `int` | `60000` | Socket 读写超时（毫秒） |
| `MAIMAI_LINEUP_MONGO_MAX_POOL_SIZE` | `int` | `100` | 连接池最大连接数 |
| `MAIMAI_LINEUP_MONGO_MIN_POOL_SIZE` | `int` | `20` | 连接池最小连接数 |
| `MAIMAI_LINEUP_MONGO_MAX_IDLE_TIME_MS` | `int` | `600000` | 连接最大空闲时间（毫秒） |
| `MAIMAI_LINEUP_MONGO_WAIT_QUEUE_TIMEOUT_MS` | `int` | `10000` | 等待队列超时（毫秒） |
| `MAIMAI_LINEUP_MONGO_HEARTBEAT_FREQUENCY_MS` | `int` | `10000` | 心跳检测间隔（毫秒） |

### 权限与命令配置

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_SUPERUSERS` | `List[str]` | `[]` | 插件超级管理员列表（会与 NoneBot 全局 `SUPERUSERS` 合并） |
| `MAIMAI_LINEUP_COMMAND_GROUP` | `str` | `maiarc` | 管理命令组名称（默认命令前缀组合为 `.maiarc.*`） |
| `MAIMAI_LINEUP_ENABLE_RAUTHMAN` | `bool` | `false` | 是否启用 `nonebot-plugin-rauthman` 按群控制功能开关 |
| `MAIMAI_LINEUP_RAUTHMAN_SERVICE_NAME` | `str` | `Maimai排卡` | 启用 rauthman 时对应的服务名称 |

### 时区与展示文案

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_TIMEZONE` | `str` | `Asia/Shanghai` | 插件业务与日志使用的时区 |
| `MAIMAI_LINEUP_HELP_LINK` | `str` | `""` | 帮助文档链接；非空时优先在帮助与提示中展示 |
| `MAIMAI_LINEUP_FEED_LINK` | `str` | `""` | 赞赏/支持链接；留空则不展示 |
| `MAIMAI_LINEUP_CUSTOM_HINTS` | `List[str]` | `[]` | 自定义消息末尾随机提示（非空时替代默认提示生成逻辑） |
| `MAIMAI_LINEUP_CONTACT_INFO` | `str` | `机器人管理员` | 错误提示中展示的联系人称呼 |

### 华立数据源配置

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_WAHLAP_API_URL` | `str` | `http://wc.wahlap.net/maidx/rest/location` | 华立机厅 JSON 数据接口 |
| `MAIMAI_LINEUP_WAHLAP_LOCATION_URL` | `str` | `https://wc.wahlap.net/maidx/location/index.html` | 未搜到机厅时引导核对的网页地址 |
| `MAIMAI_LINEUP_WAHLAP_TIMEOUT` | `float` | `10.0` | 拉取华立数据 HTTP 超时（秒） |
| `MAIMAI_LINEUP_SYNC_WAHLAP_ON_STARTUP` | `bool` | `true` | 是否在机器人启动时自动同步华立机厅列表 |

### 排卡规则与频率限制

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_MAX_DIFF` | `int` | `30` | 单次增减或设定人数允许的最大差值 |
| `MAIMAI_LINEUP_MAX_NOTE_LENGTH` | `int` | `50` | 回复补充说明允许的最大字符数 |
| `MAIMAI_LINEUP_RATE_LIMIT_COUNT` | `int` | `15` | 统计时间窗口内单用户允许的最多更新次数 |
| `MAIMAI_LINEUP_RATE_LIMIT_WINDOW` | `int` | `60` | 频率限制统计时间窗口（秒） |
| `MAIMAI_LINEUP_RATE_LIMIT_BAN_HOURS` | `float` | `0.25` | 触发高频操作限制时的自动封禁时长（小时） |
| `MAIMAI_LINEUP_BAN_NOTIFY_LIMIT` | `int` | `2` | 封禁提示时间窗口内最多发送提示次数 |
| `MAIMAI_LINEUP_BAN_NOTIFY_WINDOW` | `int` | `60` | 封禁提示统计时间窗口（秒） |
| `MAIMAI_LINEUP_SEARCH_PAGE_SIZE` | `int` | `20` | 搜索机厅每页显示条数 |
| `MAIMAI_LINEUP_LEADERBOARD_LIMIT` | `int` | `20` | 积分排行榜展示人数上限 |

### 定时任务、外部数据源、操作日志、积分与年度报告

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MAIMAI_LINEUP_ENABLE_DAILY_CLEAR` | `bool` | `true` | 是否启用每日定时清零人数任务 |
| `MAIMAI_LINEUP_DAILY_CLEAR_HOUR` | `int` | `4` | 每日定时清零与日志清理的小时（0-23） |
| `MAIMAI_LINEUP_DAILY_CLEAR_MINUTE` | `int` | `0` | 每日定时清零与日志清理的分钟（0-59） |
| `MAIMAI_LINEUP_ENABLE_EXTERNAL_SOURCES` | `bool` | `false` | 是否启用外部数据源插件定时拉取 |
| `MAIMAI_LINEUP_EXTERNAL_SOURCE_PLUGINS` | `List[str]` | `[]` | 外部数据源插件列表（支持模块路径、`.py` 文件路径或插件目录路径） |
| `MAIMAI_LINEUP_ENABLE_OPERATION_LOG` | `bool` | `true` | 是否将操作日志写入 MongoDB `operation_logs` 集合 |
| `MAIMAI_LINEUP_OPERATION_LOG_RETENTION_DAYS` | `Optional[int]` | `null` | 操作日志自动清理保留天数；为正整数时每日定时清理过期日志，为 `null` 则不自动清理 |
| `MAIMAI_LINEUP_POINT_CONFIG` | `Dict[str, int]` | 见 `.env.example` | 各操作类型积分增减规则，支持仅覆盖部分键 |
| `MAIMAI_LINEUP_ANNUAL_REPORT_YEAR` | `Optional[int]` | `null` | 查询年度报告的指定年份；为 `null` 时查询当前年份 - 1 |
| `MAIMAI_LINEUP_ANNUAL_REPORT_LLM_HEADER` | `str` | `🤖 AI 点评（仅供娱乐）：` | 年度报告中 AI 点评段落标题 |

---

## 命令使用指南

> **提示**
>
> - 以下示例均按默认全局 `COMMAND_START=["."]`、`COMMAND_SEP=["."]` 与 `MAIMAI_LINEUP_COMMAND_GROUP=maiarc` 书写；若修改了命令前缀或命令组名称，请对应替换 `.maiarc.*`。
> - 若启用了 `MAIMAI_LINEUP_ENABLE_RAUTHMAN=true`，需在群组内开启配置的服务开关（默认服务名 `Maimai排卡`）后才会响应。

### 快速命令总览

#### 普通用户指令

| 指令 | 说明 |
| --- | --- |
| `.maiarc.search <关键词>` / `搜索机厅 <关键词>` | 搜索华立机厅列表（支持多关键词与分页） |
| `.maiarc.refreshwahlap` / `刷新华立数据` | 重新拉取华立官方机厅数据 |
| `<别名>+1` / `<别名>++` / `<别名>-1` / `<别名>--` / `<别名>=人数` | 增加、减少或设定机厅排卡人数 |
| 回复机器人更新消息（`@` 或触发 `to_me`） | 更新者本人为本次排卡添加或清除补充说明 |
| `<别名>几` / `<别名>几人` / `<别名>几卡` / `<别名>jr` / `<别名>j` | 查询单个机厅当前排卡人数 |
| `jtj` / `机厅几人` / `机厅几` / `几卡` / `.maiarc.lookup` | 批量查询本群绑定的所有机厅人数 |
| `.maiarc.banlookup [QQ号]` | 查询自己或指定用户的封禁状态 |
| `.maiarc.mypoints` / `我的积分` / `积分` | 查询个人积分与排名统计 |
| `.maiarc.leaderboard` / `排行榜` / `积分榜` | 查看积分排行榜 |
| `我的年度报告` / `我的排卡年度报告` | 查询个人年度报告 |
| `群年度报告` / `群组排卡年度报告` | 查询当前群组年度报告 |
| `.maiarc.help` | 查看插件版本与使用帮助 |

#### 群主 / 群管理员指令

| 指令 | 说明 |
| --- | --- |
| `.maiarc.add <机厅ID> <别名>` / `添加机厅` | 在本群绑定机厅别名 |
| `.maiarc.del <别名>` / `删除别名` | 删除本群指定机厅别名 |
| `.maiarc.addcustom [名称] [地址] <省份> <机台数>` | 创建不在华立列表内的自定义机厅 |
| `<别名>回滚` / `.maiarc.rollback <别名>` / `数据回滚` | 将机厅人数回滚到上一次修改前的状态 |
| `.maiarc.banuser <QQ号> <小时数> <理由>` | 在当前群组封禁用户（支持小数小时） |
| `.maiarc.unbanuser <QQ号>` | 在当前群组解封用户 |

#### 超级管理员指令

| 指令 | 说明 |
| --- | --- |
| `.maiarc.sendannounce <内容>` | 向所有已绑定别名的群组群发公告 |
| `.maiarc.clearall` | 立即清空所有非只读机厅人数 |
| `.maiarc.clearone <别名>` / `清空机厅` | 清空当前群指定机厅人数 |
| `.maiarc.forceupdate <机厅ID> <人数> <set\|add\|subtract> [备注]` / `强制更新` | 无视只读状态强制修改机厅人数 |
| `.maiarc.setreadonly <别名> <true\|false>` / `设置只读` | 设置机厅只读/可写状态 |
| `.maiarc.tasks <list\|pause\|resume> [任务ID]` / `任务管理` | 查看、暂停或恢复定时任务 |
| `.maiarc.banuser <QQ号> <小时数>all <理由>` / `.maiarc.unbanuser <QQ号> all` | 全局封禁 / 全局解封（支持私聊操作） |

---

### 详细使用指南

#### 1. 搜索可用机厅

**命令**：`.maiarc.search <关键词>` 或 `搜索机厅 <关键词>`（支持交互式分步输入，多关键词用空格分隔）

示例：`.maiarc.search 北京 万达`

```text
返回的机厅如下：

大玩家北京通州万达店
ID：1022
地址：北京市通州区新华西街58号万达广场3楼大玩家
机台数：1

大玩家石景山万达店
ID：1169
地址：北京市石景山区石景山路乙18号万达广场1楼大玩家家庭娱乐中心
机台数：1

...

如需要在本群添加别名，请使用命令 .maiarc.add ID 别名
注意ID应为上面返回的纯数字，别名不能带空格！
```

> **小提示**
>
> - 关键词长度至少需要 2 个字符，支持空格分词同时匹配机厅名称、地址与省份。
> - 当结果超过单页限制（默认 20 条，由 `MAIMAI_LINEUP_SEARCH_PAGE_SIZE` 控制）时会自动进入翻页模式：回复 `n` 查看下一页、`p` 查看上一页、直接发送页码数字跳页、`q` 退出搜索状态。
> - 若在搜索状态下需要执行 `.maiarc.add` 等其他命令，请先回复 `q` 退出翻页状态。

---

#### 2. 刷新华立数据

用于修复 search 结果过旧或新开业机厅缺失的情况。

**命令**：`.maiarc.refreshwahlap` 或 `刷新华立数据`

```text
刷新华立机台数据成功，当前原始机厅数据库中有：XXXX 个记录
```

---

#### 3. 将机厅绑定为别名（仅群主/群管理员可用）

**命令**：`.maiarc.add <机厅ID> <别名>`（也可单独发送 `.maiarc.add` 或 `添加机厅` 按提示操作）

示例：`.maiarc.add 3000 家`

```text
:) 机厅添加成功
别名：家
机厅名称：示例机厅名称
```

> **小提示**
>
> - 当 `<机厅ID>` 为纯数字时，系统会自动从华立数据同步该机厅基础信息（跨群共享）；当 `<机厅ID>` 为自定义机厅 ID（如 `c123456_xxxx`）时，直接绑定已创建的自定义机厅。
> - 别名仅在当前群组内生效，不能包含空格或 `.`，且不能以 `$` 开头；重复为同一个别名绑定新机厅会覆盖先前的绑定。

---

#### 4. 添加自定义机厅（仅群主/群管理员可用）

用于添加不在华立官方列表中的私人或新设机厅。

**命令**：`.maiarc.addcustom [机厅名称] [机厅地址] <机厅省份> <机台数（纯数字）>`

方括号包裹的内容必填，尖括号包裹的内容可选（默认省份为 `未知`，默认机台数为 `0`）。**自定义机厅不会进入 `.maiarc.search` 的搜索列表中，创建后需使用返回的新机厅 ID 执行 `.maiarc.add` 绑定别名。**

示例：`.maiarc.addcustom 示例机厅 示例路88号4楼 浙江 2`

```text
:) 添加自定义机厅成功！以下是你的信息：
机厅名称：示例机厅
机厅地址：示例路88号4楼
机台数：2
省份：浙江
机厅ID：c123456789_a1b2c3d4e5

请保存好你的机厅ID，后续请使用 .maiarc.add c123456789_a1b2c3d4e5 别名 的形式进行添加！
```

---

#### 5. 机厅卡数操作

支持在群聊中直接通过正则匹配更新本群已绑定的机厅卡数：

- 正则：`^(.+)?\s?(设置|设定|🟰|＝|=|加|➕|＋|\+|减|➖|－|-)\s?([0-9]+|＋|\+|－|-)(人|卡)?$`
- 操作符映射：
  - `+`：`["＋", "加", "➕"]`（也支持 `<别名>++` / `<别名>＋＋` 表示 `+1`）
  - `-`：`["－", "减", "➖"]`（也支持 `<别名>--` / `<别名>－－` 表示 `-1`）
  - `=`：`["设定", "设置", "＝", "🟰"]`

例如，已在本群将某机厅绑定为「家」：
- `家加1`、`家+1`、`家++`、`家+1卡` → 将「家」的卡数增加 1
- `家减1`、`家-1`、`家--`、`家-1人` → 将「家」的卡数减少 1（最低扣减至 0）
- `家=5`、`家＝5`、`家设定5`、`家设置5人` → 将「家」的卡数直接设定为 5

> **注意**
>
> - 为避免含数字的机厅别名产生误匹配，**不支持**省略符号的写法（如「家1」），设卡请显式使用 `=`、`＝`、`设置` 或 `设定`。
> - 为防止刷屏与恶意捣乱，单次增减或设定的差值超过上限（默认 `30`，由 `MAIMAI_LINEUP_MAX_DIFF` 控制）会被拦截；短时间内频繁操作（默认 60 秒内超过 15 次）会自动封禁（默认 15 分钟）并清零积分。
> - 被设为「只读」的机厅拒绝普通用户修改人数。

---

#### 6. 回复补充说明

每次成功更新卡数后，机器人回复消息的末尾会附带 `#MAIARCREP...` 标识符。**更新卡数本人**可以 `@` 并回复该消息，为本次卡数添加补充说明（如「一机双排」「二台维护中」等）：

- 回复文本（字数默认限制 50 字内，由 `MAIMAI_LINEUP_MAX_NOTE_LENGTH` 控制）→ 更新该机厅的补充说明
- 发送空内容回复该消息 → 清除当前补充说明
- 仅在没有其他人再次更新该机厅卡数前有效；一旦有人刷新了卡数，旧的补充说明会被自动清空。

---

#### 7. 查询单个机厅卡数

采用后缀匹配，支持的查询后缀列表：

```text
['有多少人', '有几人', '有几卡', '多少人', '多少卡', '几人', 'jr', '几卡', '几', 'j']
```

示例：`家有几人`、`家几卡`、`家几`、`家jr`

```text
示例机厅名称 当前人数为 4 人（1台维修中）
最近更新：2026-01-01 14:30:00 玩家A(100001) 设定为 4 人
今日本机厅被单独查询 3 次

可发送 家+1 家-1 家=2 等维护排卡数量
管理员可发送 家回滚 进行数据回滚
发送 .maiarc.help 获取帮助
```

---

#### 8. 批量查询本群所有绑定机厅

可使用关键词 `jtj`、`机厅几人`、`机厅几`、`几卡`，或命令 `.maiarc.lookup` 一次性查看本群所有已绑定机厅的人数与更新时间。

```text
本群目前绑定的机厅：

示例机厅名称(家) 当前人数为 4 人
最近更新：2026-01-01 14:30:00 玩家A(100001) 设定为 4 人

当前版本：v3.1.2
```

---

#### 9. 删除机厅别名（仅群主/群管理员可用）

**命令**：`.maiarc.del <别名>` 或 `删除别名`

示例：`.maiarc.del 家`

```text
:) 删除别名成功！
```

> 删除别名仅移除当前群组中的别名映射，**不会删除机厅本身的数据，也不影响其他群组的绑定**。

---

#### 10. 回滚机厅信息（仅群主/群管理员可用）

**命令**：`.maiarc.rollback <别名>`、`数据回滚 <别名>`，或在群内直接发送 `<别名>回滚`

回滚功能会将机厅恢复到上一次修改前的状态。每次回滚会清除当前备份状态（不可连续重复回滚），且只读机厅不支持回滚。若被回滚的上一条操作非本人所为，制造该错误状态的原操作者会被扣除相应惩罚积分。

示例：`家回滚` 或 `.maiarc.rollback 家`

```text
:) 数据回滚成功！

示例机厅名称 当前人数为 2 人
最近更新：2026-01-01 14:35:00 管理员(100002) 执行了数据回滚，恢复到 2026-01-01 14:30:00 的状态
今日本机厅被单独查询 4 次

可发送 家+1 家-1 家=2 等维护排卡数量
管理员可发送 家回滚 进行数据回滚
发送 .maiarc.help 获取帮助
```

---

#### 11. 封禁管理（封禁 / 解封 / 查询）

- **封禁用户**（仅群主/群管理员/超管）：`.maiarc.banuser <QQ号> <封禁时长（小时，支持小数）> <封禁理由>`
  - 示例：`.maiarc.banuser 100001 3 恶意刷卡数`
  - 超级管理员可在时长中附加 `all` 执行全局封禁（例如 `.maiarc.banuser 100001 24all 恶意破坏`），支持在私聊中使用。
- **解封用户**（仅群主/群管理员/超管）：`.maiarc.unbanuser <QQ号>`
  - 超级管理员可附加范围参数 `all` 或指定群号，例如 `.maiarc.unbanuser 100001 all`。
- **查询封禁状态**（所有群员）：`.maiarc.banlookup [QQ号]`
  - 不带参数时默认查询发送者自己的封禁状态。

> 为避免被封禁用户频繁触发刷屏，封禁提示本身也会限制频率（默认 60 秒内最多提示 2 次）。

---

#### 12. 积分与排行榜

**命令**：
- `.maiarc.mypoints` / `我的积分` / `积分`：查看自己的积分、排名、更新次数与查询次数。
- `.maiarc.leaderboard` / `排行榜` / `积分榜`：查看排卡积分排行榜（默认展示前 20 名，用户 ID 已脱敏展示）。

默认积分规则（可通过 `MAIMAI_LINEUP_POINT_CONFIG` 局部覆盖）：

| 操作类型 | 键名 | 默认分值 |
| --- | --- | --- |
| 更新排卡人数 | `person_update` | `+5` |
| 单机厅查询 | `lookup` | `+1` |
| 批量查询 (`jtj`) | `batch_lookup` | `+2` |
| 添加机厅别名 | `alias_add` | `+10` |
| 删除机厅别名 | `alias_delete` | `0` |
| 执行数据回滚 | `rollback` | `+3` |
| 搜索机厅 | `search` | `+1` |
| 操作被管理员回滚 | `rollback_target` | `-20` |
| 触发高频操作限制 | `rate_limit_triggered` | `-30` |

---

#### 13. 年度报告查询与自行生成说明

**触发词**：`我的年度报告` / `我的排卡年度报告` / `群年度报告` / `群组排卡年度报告`

> **关于年度报告生成脚本的说明**
>
> 为了保持开源仓库精简且不绑定特定大模型接口，**原有的年度报告离线生成脚本已从本仓库移除**。插件本身仅负责从 MongoDB 的 `annual_reports` 集合中读取并展示已经生成好的报告；若对应记录不存在，机器人会回复样本量不足的提示。

如果部署者希望在年末或指定周期为群友提供年度报告，可以自行编写脚本生成报告并写入数据库：

1. **确保保留操作日志**：保持 `MAIMAI_LINEUP_ENABLE_OPERATION_LOG=true`，且 `MAIMAI_LINEUP_OPERATION_LOG_RETENTION_DAYS` 设置为足够长的时间（或保持 `null` 不自动清理），以便积累完整的年度记录。
2. **读取并聚合 `operation_logs`**：从 `operation_logs` 集合按 `timestamp` 范围拉取目标年份的记录，按 `user_id`（个人报告）或 `group_id`（群组报告）分组统计。每条日志包含以下主要字段：
   - `timestamp`：操作时间
   - `user_id`：用户 QQ 号
   - `group_id`：群号（可选）
   - `arcade_id` / `alias`：机厅 ID 与别名（可选）
   - `operation_type`：操作类型（如 `person_update`、`lookup`、`batch_lookup`、`alias_add`、`rollback`、`search`）
   - `result`：结果状态（`success` / `failed`）
   - `details`：包含 `operation`、`count`、`previous_count`、`arcade_name`、`nickname`、`reason` 等详细信息
3. **（可选）调用大模型生成点评**：将统计结果摘要交给任意大模型接口生成趣味点评文本（对应插件配置 `MAIMAI_LINEUP_ANNUAL_REPORT_LLM_HEADER` 下的内容）。
4. **写入 `annual_reports` 集合**：直接调用插件提供的 `AnnualReportModel.save_report(...)`，或按下方结构向 `annual_reports` 集合写入文档（注意 `_id` 必须为 `{type}_{target_id}_{year}`）：

```json
{
  "_id": "user_100001_2025",
  "type": "user",
  "target_id": "100001",
  "year": 2025,
  "report_text": "这一年你一共操作了 128 次，最常去的机厅是……",
  "llm_analysis": "（可选）AI 点评文本，留空则不展示该段落",
  "stats": {},
  "date_range": {
    "start": "2025-01-01T00:00:00+08:00",
    "end": "2026-01-01T00:00:00+08:00"
  }
}
```

- 当用户发送「我的年度报告」时，插件会查询 `_id = "{type}_{user_id}_{year}"`（`type` 为 `"user"`）；发送「群年度报告」时查询 `type = "group"`。
- 默认查询的 `year` 为当前年份减 1，也可通过 `MAIMAI_LINEUP_ANNUAL_REPORT_YEAR` 指定固定年份。

---

#### 14. 帮助与超级管理员指令

- `.maiarc.help`：输出当前插件版本号；若配置了 `MAIMAI_LINEUP_HELP_LINK` 则展示帮助链接，否则输出内置简明指令列表。
- `.maiarc.sendannounce <公告内容>`：向所有已绑定过别名的群组群发公告。
- `.maiarc.clearall`：手动立即清空所有非只读机厅的人数与查询计数。
- `.maiarc.clearone <别名>` / `清空机厅 <别名>`：清空当前群组指定别名对应机厅的人数。
- `.maiarc.forceupdate <机厅ID> <人数> <set|add|subtract> [备注]` / `强制更新`：无视机厅只读状态强制调整人数（通常用于外部数据源或纠偏）。
- `.maiarc.setreadonly <别名> <true|false>` / `设置只读`：切换机厅只读状态；只读机厅拒绝普通用户设卡、回滚及每日自动清空人数。
- `.maiarc.tasks <list|pause|resume> [任务ID]` / `任务管理`：查看、暂停或恢复排卡定时任务（如 `clear_arc_person`、`cleanup_operation_logs`、`external_source_*`）。

---

### 设计原理与更多细节

> **设计说明**
>
> - **跨群共享与群内隔离**：机厅以华立公开 API 返回的 `placeId` 作为统一的机厅 ID，不同群组只需通过别名绑定同一个 ID，即可实现跨群排卡人数同步；不同群组可以自由命名别名而不互相干扰。
> - **避免误触发**：对于查卡与设卡消息，机器人仅在消息前缀严格命中本群已绑定的机厅别名时才响应；未命中或误匹配的普通群聊消息会直接忽略，避免打扰日常聊天。
> - **每日自动重置**：默认每天凌晨 `04:00`（按配置的时区）自动清空普通机厅的人数、补充说明与历史备份状态；只读机厅仅重置查询次数而不清空人数。

---

## 外部数据源扩展（插件加载）

如果某些机厅有第三方人数接口（例如自助机或门禁人流统计接口），可以编写外部数据源插件，让插件按固定周期自动拉取并写入排卡人数，无需修改主插件源码。

### 1. 开启与加载方式

在 `.env.*` 中开启开关并指定插件来源：

```dotenv
MAIMAI_LINEUP_ENABLE_EXTERNAL_SOURCES=true
MAIMAI_LINEUP_EXTERNAL_SOURCE_PLUGINS=["./external_sources"]
```

`MAIMAI_LINEUP_EXTERNAL_SOURCE_PLUGINS` 支持以下四种加载方式：
- **目录路径**（例如 `"./external_sources"`）：自动加载目录下所有不以 `_` 开头的 `.py` 文件。
- **单个 `.py` 文件路径**（例如 `"./plugins/my_arcade_source.py"`）。
- **Python 模块路径**（例如 `"my_package.my_source"`）。
- **第三方包入口（entry_points）**：已安装的 Python 包若在 `pyproject.toml` 中声明了 `[project.entry-points."nonebot_plugin_maimai_lineup.external_sources"]`，启用开关后也会被自动发现。

### 2. 编写外部数据源插件示例

新建文件 `./external_sources/demo_source.py`：

```python
import httpx

from nonebot_plugin_maimai_lineup import (
    BaseExternalSource,
    ExternalSourceResult,
    register_external_source,
)


@register_external_source
class DemoArcadeSource(BaseExternalSource):
    id = "demo_arcade"
    name = "示例第三方机厅接口"
    interval_minutes = 10  # 每 10 分钟执行一次；也可改为设置 cron = "*/10 * * * *"

    async def fetch(self):
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://example.com/api/arcade_count")
            resp.raise_for_status()
            data = resp.json()

        return ExternalSourceResult(
            arcade_id="1011",
            count=int(data["count"]),
            operation_type="set",  # 支持 "set" / "add" / "subtract"
            update_desc=f"{data['time']} 从外部来源更新",
        )
```

> **使用建议**
>
> - 插件更新前会先检查对应 `arcade_id` 是否已在 `arcades` 集合中初始化（先通过 `.maiarc.add` 绑定一次即可同步生成该机厅记录）。
> - 如果该机厅完全由外部数据源自动维护，建议同时使用 `.maiarc.setreadonly <别名> true` 将其设为只读，避免群友手动设卡与自动数据相互覆盖。
> - 注册后的定时任务可在聊天中通过 `.maiarc.tasks list` 查看（任务 ID 为 `external_source_<id>`），也支持 `pause` / `resume` 单独启停。

---

## MongoDB 集合结构

插件会在配置的数据库下自动创建并使用以下集合与索引：

- `wahlap_arcades`：华立官方原始机厅数据
- `arcades`：实际排卡状态数据（含 `personCount`、`lastMsg`、`last_state`、`isReadOnly`、`personNote` 等）
- `aliases`：群组别名映射（`group_id` -> `aliases`）
- `bans`：用户封禁记录（按 `{uid}_{scope}` 存储）
- `operation_logs`：操作记录（受 `MAIMAI_LINEUP_ENABLE_OPERATION_LOG` 开关控制；禁用时不创建索引也不写入数据）
- `users`：用户统计与积分数据
- `annual_reports`：年度报告数据表，文档格式为：
  - `_id`: `"{type}_{target_id}_{year}"`（`type` 为 `"user"` 或 `"group"`）
  - `report_text`: 主体报告文本
  - `llm_analysis`: 可选 AI 点评文本

## 鸣谢

本插件在实际运行中历经两年迭代，闭源版本最终停留在 `V3.1.2.20260728`。其最初的蓝本来自 [Yuri-YuzuChaN/maimaiDX](https://github.com/Yuri-YuzuChaN/maimaiDX/commit/770904b84edb78619ac83006f252b318ced4155a#diff-51d3d6a0b85e6895a476aed8d406189ee5605f8cc2d9b3fd13e64d6af91d412b) 的排卡子插件，在此衷心感谢原作者的无私分享。

本项目的大部分代码诞生于 AI 编程尚未普及的“手搓时代”，放在如今随口一提便能生成代码的浪潮里，或许不过是沧海一粟。谨以此开源作为纪念，感谢所有一路陪伴 KisuniHiyami 成长、也见证它略显仓促谢幕的群友们。

## 开源协议

本项目基于 [Apache License 2.0](LICENSE) 开源。

