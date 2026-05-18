# 配置参考

## config.sh 配置项

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `JENKINS_URL` | Jenkins 服务器地址 | http://jenkins.example.com |
| `JENKINS_USER` | Jenkins 用户名 | — |
| `JENKINS_TOKEN` | Jenkins API Token | — |
| `DINGTALK_WEBHOOK_URL` | 钉钉机器人 Webhook | — |
| `DINGTALK_SECRET` | 钉钉加签密钥 | — |
| `DINGTALK_AT_MOBILES` | 构建失败 @的手机号（逗号分隔） | — |
| `DINGTALK_AT_USERID` | 构建失败 @的钉钉号 | — |
| `DINGTALK_RC_NOTIFY_MOBILE` | RC 构建成功时 @的手机号（提示开启审核） | — |
| `NEXUS_USER` | Nexus 仓库下载用户名 | — |
| `NEXUS_PASS` | Nexus 仓库下载密码 | — |
| `EMAIL_SMTP_SERVER` | SMTP 服务器 | smtp.example.com |
| `EMAIL_SMTP_PORT` | SMTP 端口 | 465 |
| `EMAIL_ADDRESS` | 发件人邮箱 | — |
| `EMAIL_PASSWORD` | SMTP 授权码 | — |
| `EMAIL_TO` | 默认收件人（逗号分隔） | — |
| `EMAIL_CC` | 默认抄送（逗号分隔） | — |

## 公共模块（common.py）

提供所有脚本共享的功能：
- Jenkins HTTP 请求、Crumb 认证
- 构建触发（多分支/单 Job 模式自动回退）
- 钉钉签名与通知发送
- 构建轮询等待、控制台输出提取
- Nexus 文件下载（自动重试）
- 失败原因分析（Python Traceback、Gradle 错误、超时等）
- 分支列表获取与交互选择（`get_branches` / `prompt_branch`）
- 构建参数查询（`get_build_params`）
- 构建终止（`stop_build`）

## 依赖工具

- `tools/APK安装_卸载旧版本.exe` — 安装 APK 到手机（`--apk` 参数传文件路径）
