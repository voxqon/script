# HiFiNi 青龙签到

[返回脚本索引](../README.md) · [查看脚本](../hifini.py)

`hifini.py` 用于自动登录 HiFiNi 并完成每日签到，支持多账号、Cookie 持久化、独立代理、失败重试、随机延迟及青龙通知。可单文件订阅，不需要同时拉取 `sendNotify.py`。

## 1. 安装依赖

在青龙的「依赖管理 → Python3」中安装：

```text
curl_cffi
```

`curl_cffi` 可提供 Chrome TLS/HTTP2 指纹，推荐使用。未安装时会尝试降级到 `requests`，但遇到站点风控时成功率可能较低。不需要安装 Playwright 或浏览器。

## 2. 添加订阅

在「订阅管理」中添加单文件订阅：

```text
https://raw.githubusercontent.com/voxqon/script/main/hifini.py
```

定时规则可填写：

```text
17 8 * * *
```

也可在任务命令中直接运行：

```bash
task hifini.py
```

旧版青龙可在容器终端执行：

```bash
ql raw https://raw.githubusercontent.com/voxqon/script/main/hifini.py
```

## 3. 配置账号

在「环境变量」中新增 `HIFINI_LOGIN`：

```text
www.hifini.com|用户名或邮箱|密码
```

多账号用英文 `&` 或换行分隔：

```text
www.hifini.com|账号1|密码1&www.hifini.com|账号2|密码2
```

单账号独立代理可写在最后一项：

```text
www.hifini.com|用户名|密码|http://127.0.0.1:7890
```

域名可带 `https://`，不要填写具体页面路径。密码中的 `|` 会被保留；密码本身不能包含账号分隔符 `&`，使用这类特殊密码时可改用换行分隔账号。

## 4. 通知与 Cookie

默认自动查找青龙的 `notify.py`，使用面板「系统设置 → 通知设置」中的渠道，也兼容脚本同目录的旧版 `sendNotify.py`。签到结果始终输出到任务日志。

Cookie 默认保存到 `$QL_DIR/data/config/hifini_cookies`，不会因更新脚本而丢失；请备份并保护该目录。

## 5. 可选环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `HIFINI_NO_DELAY` | `false` | `true` 时跳过启动等待并缩短账号切换等待 |
| `HIFINI_NO_CACHE` | `false` | `true` 时忽略缓存并重新登录 |
| `HIFINI_NOTIFY` | `true` | 是否发送汇总通知 |
| `HIFINI_STRICT_EXIT` | `true` | 任一账号失败时以退出码 1 结束，便于面板识别失败 |
| `HIFINI_PROXY` | 空 | 全局代理，账号独立代理优先 |
| `HIFINI_TIMEOUT` | `25` | 单次 HTTP 请求超时秒数，最小 5 秒 |
| `HIFINI_MAX_RETRIES` | `4` | 最大尝试次数 |
| `HIFINI_COOKIE_DIR` | 青龙持久化目录 | 自定义 Cookie 保存目录 |
| `HIFINI_MIN_DELAY` / `HIFINI_MAX_DELAY` | `15` / `180` | 启动随机等待范围，单位秒 |
| `HIFINI_ACCOUNT_DELAY_MIN` / `HIFINI_ACCOUNT_DELAY_MAX` | `15` / `45` | 多账号切换等待范围，单位秒 |
| `HIFINI_BROWSE_MIN` / `HIFINI_BROWSE_MAX` | `1` / `2` | 模拟浏览页数，均设为 0 可关闭 |
| `HIFINI_VERIFY_SSL` | `true` | 是否验证 HTTPS 证书，不建议关闭 |
| `HIFINI_SCHEME` | `https` | 请求协议，通常无需修改 |
| `HIFINI_IMPERSONATE` | 空 | 强制指定 curl_cffi 浏览器指纹，通常无需修改 |

布尔值支持 `true/false`、`1/0`、`yes/no`、`on/off`。

## 6. 本地检查与手动运行

在脚本所在目录执行：

```bash
python hifini.py --help
HIFINI_NO_DELAY=true python hifini.py --dry-run
python hifini.py --no-delay
```

Windows PowerShell 可使用：

```powershell
$env:HIFINI_LOGIN = "www.hifini.com|用户名或邮箱|密码"
$env:HIFINI_NO_DELAY = "true"
python hifini.py --dry-run
python hifini.py
```

参数说明：

| 参数 | 作用 |
| --- | --- |
| `--no-delay` | 跳过启动随机延迟并缩短账号间隔 |
| `--no-cache` | 忽略本地缓存 Cookie，执行全新登录 |
| `--dry-run` | 只检查账号配置和浏览器画像，不访问网站、不发送通知 |

## 注意事项

- 网站要求图形验证码、Cloudflare 人机验证或触发风控时，脚本会停止重试并在日志中说明，不会尝试绕过验证。
- 默认情况下，任一账号失败会使进程以退出码 `1` 结束；配置或依赖缺失时退出码为 `2`。
- 请妥善保护账号密码、代理认证信息及 Cookie 缓存，不要将真实配置提交到公开仓库。
