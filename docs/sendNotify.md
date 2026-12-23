# 多渠道消息通知模块

[返回脚本索引](../README.md) · [查看脚本](../sendNotify.py)

`sendNotify.py` 是供其他 Python 脚本调用的通知模块，支持 Bark、Server 酱、Telegram、钉钉、QQ、PushPlus 和企业微信。配置多个渠道后，调用一次 `send()` 会依次尝试所有已启用的渠道。

它是辅助模块，不是签到任务；通常不需要为它单独创建定时任务。

## 1. 安装依赖

```bash
pip install requests
```

青龙环境可在「依赖管理 → Python3」中安装 `requests`。

## 2. 在脚本中调用

将 `sendNotify.py` 与业务脚本放在同一目录，在业务脚本中导入：

```python
from sendNotify import send

send("任务执行结果", "签到成功，获得 10M 空间")
```

通知环境变量必须在启动 Python 进程前设置，因为模块导入时会读取配置并确定已启用的渠道。

`hifini.py` 会优先使用青龙自带的 `notify.py`，未找到可用系统模块时才尝试同目录的 `sendNotify.py`。只运行 HiFiNi 签到时不必额外订阅本模块。

## 3. 配置通知渠道

只需配置实际使用的渠道，可同时配置多个。

| 渠道 | 环境变量 | 配置说明 |
| --- | --- | --- |
| Bark | `BARK` | Bark 推送 Key；使用官方服务地址 |
| Bark 自建服务 | `BARK_PUSH` | 完整服务器地址，末尾不要带 `/` |
| Server 酱 | `SCKEY` | Server 酱的 SCKEY |
| Telegram | `TG_BOT_TOKEN`、`TG_USER_ID` | 机器人 Token 和接收消息的用户 ID，两者均需配置 |
| Telegram API | `TG_API_HOST` | 可选，自定义 API 域名或完整地址，默认使用 `api.telegram.org` |
| 钉钉机器人 | `DD_BOT_ACCESS_TOKEN`、`DD_BOT_SECRET` | Webhook Token 和加签密钥，两者均需配置 |
| QQ 机器人 | `QQ_SKEY`、`QQ_MODE` | QQ 推送 Key 和推送模式，两者均需配置 |
| PushPlus | `PUSH_PLUS_TOKEN` | PushPlus 用户 Token |
| 企业微信应用 | `QYWX_AM` | `corpid,corpsecret,touser,agentid`，可追加第五项 `media_id` |
| 企业微信群机器人 | `QYWX_KEY` | 群机器人 Webhook 地址中的 Key |

企业微信应用示例：

```text
企业ID,应用Secret,接收用户ID,应用AgentId
```

配置 `media_id` 后会尝试发送图文消息，否则发送文本消息。企业微信群机器人发送较长内容时，模块会按每段最多 2000 个字符拆分。

Telegram 的 `TG_PROXY_IP` 和 `TG_PROXY_PORT` 在当前版本中只能修改脚本顶部的同名变量，不会自动从环境变量读取。

## 4. 测试与定时任务使用

直接运行模块会发送一条标题为 `title`、内容为 `content` 的测试消息：

```bash
python sendNotify.py
```

Linux 或 macOS 配置示例：

```bash
export PUSH_PLUS_TOKEN='你的Token'
python sendNotify.py
```

Windows PowerShell 配置示例：

```powershell
$env:PUSH_PLUS_TOKEN = "你的Token"
python sendNotify.py
```

在青龙中，将通知变量添加到「环境变量」，把本文件放到业务脚本同目录，由业务脚本调用即可。未配置任何渠道时，脚本仍可运行，但不会实际推送消息。

## 注意事项

- 推送结果和各渠道响应会输出到日志，请根据日志确认是否发送成功。
- Token、Secret 和机器人 Key 均属于敏感信息，应通过环境变量配置，不要提交到公开仓库。
- 渠道服务地址、接口和推送规则可能变化；失效时需要更新对应渠道代码。
