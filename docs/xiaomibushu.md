# 小米运动步数同步

[返回脚本索引](../README.md) · [查看脚本](../xiaomibushu.py)

`xiaomibushu.py` 使用小米运动（华米）账号登录，生成指定范围内的步数数据并提交到账号。支持多账号和青龙定时任务。

> 该脚本会修改运动数据，仅供个人学习和测试。第三方接口可能已经变化，执行前请确认相关平台规则并自行评估账号风险。

## 1. 安装依赖

在青龙的「依赖管理 → Python3」中安装：

```text
requests
```

本地运行可执行：

```bash
pip install requests
```

## 2. 配置环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `xm_user_password` | 无 | 必填，格式为 `账号&密码`；多个账号用 `@@` 分隔 |
| `xiaomi_step` | `25000` | 随机步数范围的下限，必须为整数 |

单账号示例：

```text
手机号&账号密码
```

多账号示例：

```text
账号1&密码1@@账号2&密码2
```

这里的账号通常是绑定小米运动的中国大陆手机号。账号分隔符以当前代码为准：账号与密码之间是单个 `&`，不同账号之间是两个 `@`。

按当前脚本逻辑，每个账号实际提交的步数会在以下闭区间内随机生成：

```text
xiaomi_step ～ xiaomi_step + 1000
```

例如不设置 `xiaomi_step` 时，默认范围为 `25000～26000`。所有账号共用同一个步数范围。

## 3. 在青龙中运行

将脚本放入青龙脚本目录，添加任务命令：

```bash
task xiaomibushu.py
```

脚本头部的默认定时规则为每天 19:44：

```cron
44 19 * * *
```

未设置 `xm_user_password` 时，脚本会提示配置方法并以退出码 `1` 结束。

## 4. 本地运行

Linux 或 macOS：

```bash
export xm_user_password='账号&密码'
export xiaomi_step='25000'
python xiaomibushu.py
```

Windows PowerShell：

```powershell
$env:xm_user_password = "账号&密码"
$env:xiaomi_step = "25000"
python xiaomibushu.py
```

正常执行时，日志会依次显示 access code、login token、userid 和 app token 获取结果，最后输出账号、提交步数及执行时间。

## 注意事项

- 请使用小米运动（华米）账号密码，不要误填无关平台凭据。
- 账号或密码格式错误、环境变量分隔符错误、登录接口变动或请求异常，都可能导致任务提前终止。
- 当前版本主要打印执行结果，没有接入 `sendNotify.py` 推送。
- 请通过环境变量保存密码，不要将真实账号信息提交到公开仓库。
