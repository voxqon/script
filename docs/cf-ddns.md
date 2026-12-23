# Cloudflare DDNS

[返回脚本索引](../README.md) · [查看脚本](../cf-ddns.sh)

`cf-ddns.sh` 通过 `ip.sb` 获取当前公网 IPv4 地址，在地址变化时调用 Cloudflare API 更新已有域名的 A 记录，适用于家庭宽带等动态公网 IP 场景。

## 1. 使用前提

- 域名已由 Cloudflare 托管，且待更新的 A 记录已经存在。
- 本机能获取到公网 IPv4；处于运营商 CGNAT 下时无法通过普通端口映射实现公网访问。
- 将该记录设为「仅 DNS」，不要启用 Cloudflare CDN 代理。
- 运行环境提供 Bash、`curl`，以及支持 `-P` 参数的 GNU `grep`。脚本不适合直接作为 Windows 批处理运行，可在 Linux、WSL 等环境使用。

## 2. 配置脚本

用编辑器打开 `cf-ddns.sh`，填写开头的四项配置：

```bash
# 域名管理员邮箱
auth_email="you@example.com"
# 域名管理员的 Global API Key
auth_key="你的Global API Key"
# 根域名
zone_name="example.com"
# 用于 DDNS 的完整域名
record_name="www.example.com"
```

Global API Key 可在 [Cloudflare API Tokens 页面](https://dash.cloudflare.com/profile/api-tokens) 查看。该密钥权限较高，请妥善保管，不要将填写真实密钥的脚本提交到公开仓库。

## 3. 手动运行

```bash
chmod +x cf-ddns.sh
./cf-ddns.sh
```

也可以不修改执行权限，直接运行：

```bash
bash cf-ddns.sh
```

脚本只更新 DNS 记录，不会自动创建不存在的记录。首次执行会查询并缓存 Zone ID 和 DNS Record ID，然后更新记录。

## 4. 设置定时任务

例如每 5 分钟检查一次，可执行 `crontab -e` 添加：

```cron
*/5 * * * * cd /绝对路径/script && /bin/bash cf-ddns.sh
```

请将 `/绝对路径/script` 替换为脚本所在的真实目录。先进入目录再运行，可确保缓存和日志文件集中保存在该目录。

## 5. 生成文件与运行结果

以下文件均生成在**运行脚本时的当前目录**，不一定固定为脚本所在目录：

| 文件 | 用途 |
| --- | --- |
| `ip.txt` | 保存上次成功更新的公网 IP，用于避免重复请求更新接口 |
| `cloudflare.ids` | 缓存 Cloudflare Zone ID 和 DNS Record ID |
| `cloudflare.log` | 记录检查及更新结果 |

- 输出 `IP has not changed.`：IP 未变化，本次直接退出。
- 输出 `IP changed to: ...`：DNS 记录更新成功。
- 输出 `API UPDATE FAILED`：Cloudflare 更新失败，详细响应会写入日志。
- 更换根域名、DDNS 记录或 Cloudflare 账号后，请删除旧的 `cloudflare.ids`，让脚本重新获取 ID。
- 如果本机 IP 查询失败、记录不存在或缓存 ID 失效，请检查网络、配置和 `cloudflare.log`，必要时删除缓存文件后重试。
