# 脚本收集

个人常用自动化脚本集合，包含定时签到、动态域名解析和消息通知等工具。下表仅简要介绍功能，点击「使用文档」可查看环境要求、参数配置、运行步骤和注意事项。

## 脚本列表

| 脚本 | 功能简介 | 运行环境 | 使用文档 |
| --- | --- | --- | --- |
| [`cf-ddns.sh`](cf-ddns.sh) | 检测公网 IPv4 变化，并自动更新 Cloudflare 域名的 A 记录。 | Bash | [Cloudflare DDNS 使用说明](docs/cf-ddns.md) |
| [`hifini.py`](hifini.py) | HiFiNi 多账号自动签到，支持 Cookie 持久化、代理、重试和结果通知。 | Python 3 | [HiFiNi 签到使用说明](docs/hifini.md) |
| [`sendNotify.py`](sendNotify.py) | 为其他 Python 脚本提供 Bark、Telegram、钉钉、企业微信等多渠道消息推送。 | Python 3 | [消息通知模块使用说明](docs/sendNotify.md) |
| [`tyyp_checkin.js`](tyyp_checkin.js) | 天翼云盘个人及家庭自动签到，支持活动抽奖、多账号和容量查询。 | Node.js | [天翼云盘签到使用说明](docs/tyyp_checkin.md) |
| [`xiaomibushu.py`](xiaomibushu.py) | 登录小米运动账号并同步指定范围内的随机步数，支持多账号。 | Python 3 | [小米运动步数同步使用说明](docs/xiaomibushu.md) |

## 青龙订阅整个仓库

如果需要一次性拉取并持续更新仓库中的全部脚本，可在青龙面板的「订阅管理」中新建订阅，参考以下配置：

| 配置项 | 填写内容 |
| --- | --- |
| 名称 | 自定义，例如 `script` |
| 类型 | 公开仓库 |
| 仓库地址 | `https://github.com/voxqon/script.git` |
| 分支 | `main` |
| 文件后缀 | 按需选择 `js`、`py`、`sh`；不同面板版本的选项可能略有差异 |
| 定时规则 | 例如 `0 3 * * *`，每天 03:00 检查并拉取仓库更新 |

保存后手动执行一次订阅，确认脚本已成功拉取。订阅的定时规则只控制**仓库更新**，不会代替脚本自身的签到定时任务；请再到「定时任务」中为需要运行的脚本设置执行时间，例如：

```bash
task hifini.py
task tyyp_checkin.js
task xiaomibushu.py
```

首次运行前，请根据上表中的使用文档安装对应依赖并添加环境变量。`sendNotify.py` 是供其他脚本调用的通知模块，通常无需单独创建定时任务。订阅更新会覆盖仓库内同名文件，因此不要在拉取目录中直接保存个人修改或账号信息。

旧版青龙如果使用容器终端命令添加仓库，可执行：

```bash
ql repo https://github.com/voxqon/script.git
```

不同青龙版本的界面和命令参数可能不同，请以当前版本的订阅管理页面为准。

## 使用提示

1. 从上方进入对应文档，安装依赖并配置环境变量。
2. 青龙任务可在「定时任务」中使用 `task 文件名` 运行，定时规则参见各脚本文档。
3. 账号密码、API Key、Token 和 Cookie 均属敏感信息，请使用环境变量或安全配置保存，不要提交到公开仓库。
4. 第三方网站接口及活动规则可能变化，运行结果请以任务日志为准。

所有详细文档统一位于 [`docs/`](docs/) 目录。
