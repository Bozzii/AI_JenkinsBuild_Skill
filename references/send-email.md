# 发送测试通过邮件

构建成功后通过 `tools/send_email.py` 发送测试通过邮件（阿里企业邮箱），支持 Android、小游戏和 Lua 项目三种模板。

## 用法

```bash
# Android 项目（从下载链接自动填充）
python tools/send_email.py --url "https://nexus.example.com/repository/example.apk"

# 保存到草稿箱不发送
python tools/send_email.py --url "下载链接" --draft

# 直接指定主题和正文
python tools/send_email.py "主题" "正文" "收件人" --cc "抄送"
```

## 邮件模板

| 类型 | 标题格式 | 缩进 | 资源地址格式 |
|------|---------|------|------------|
| Android | `【APP测试】{项目}{渠道}包{版本}` | 1 空格 | `(SPM:{spm}):{链接}`，同版本自动追加 |
| 小游戏 | `【Mini】{项目}-{渠道}渠道提审` | 1 空格 | — |
| Lua | `【APP测试】{项目}{版本}测试通过` | 5 空格 | — |

## 追加逻辑

每次构建 RC 包保存邮件草稿时，检查草稿箱是否已有同主题邮件（同项目+版本+渠道）。如果有，自动将新 SPM 链接追加到已有草稿的 `资源地址` 中，不会重复创建。
