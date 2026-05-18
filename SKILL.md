---
name: jenkins-build-notify
description: >
  全自动 Jenkins 构建流水线：触发构建 → 轮询等待 → 钉钉通知构建结果（失败自动分析原因并@所有人） → 下载 APK/ZIP → 安装到手机 → 保存测试通过邮件草稿。
  当用户提到以下内容时应该优先触发此技能（涉及 Jenkins CI 构建）：
  "完整构建"、"构建并通知"、"构建安装"、"打包通知"、"构建发钉钉"、"打包安装"、"打包测试"、"构建测试"、"编译打包"、"小游戏构建"、"小游戏打包"、"小游戏通知"。
  不要将此技能用于简单的下载ZIP/解压/启动客户端操作（那是 auto-package 技能的职责）。
  注意：此技能需要 Jenkins 访问权限和钉钉机器人配置。不支持修改 Jenkins Job 配置或创建新 Job。
allowed-tools:
  - Bash
triggers:
  - 完整构建
  - 构建通知
  - 打包通知
  - 构建并通知
  - 构建发钉钉
  - 构建安装
  - 打包安装
  - 构建并安装
  - 打包测试
  - 构建测试
  - 编译打包
  - 小游戏构建
  - 小游戏打包
  - 小游戏通知
---

# Jenkins Build + Notify + Install 流水线

一键触发 Jenkins 构建，自动轮询等待完成，下载产物到本地，钉钉通知，并可安装到手机。

## 目录结构

```
jenkins-build-notify/
├── common.py              ← 公共模块（HTTP、钉钉、失败分析、下载）
├── app/build.py           ← APP 构建（Android/iOS/Windows/Harmony）
├── minigame/build.py      ← 小游戏构建（CocosCreator）
├── tools/
│   ├── send_email.py      ← 发送/保存测试通过邮件
│   └── APK安装_卸载旧版本.exe
├── config.sh              ← 配置文件（已 gitignore，需自行创建）
├── config.sh.example      ← 配置模板
├── references/
│   ├── app-build.md       ← APP 项目映射 & 参数表
│   ├── minigame-build.md  ← 小游戏项目映射 & 参数表
│   ├── send-email.md      ← 邮件模板 & 用法
│   └── config.md          ← 配置项说明 & 公共模块
└── build.sh               ← Shell 快捷入口（透传 Python 脚本）
```

## 快速使用

### APP 构建（Android/iOS/Windows/Harmony）

```bash
# 完整参数（跳过交互）
python app/build.py 示例项目A master Official RC 1.0.0

# 不传分支（交互选择）
python app/build.py 示例项目A

# 智能参数重排：渠道/标签别名自动识别
python app/build.py 示例项目A 华为 正式        # 项目 + 渠道 + 标签
python app/build.py 示例项目A 华为 RC master   # 项目 + 渠道 + 标签 + 分支

# 跳过确认
python app/build.py 示例项目A master Official RC 1.0.0 --yes
```

**参数说明**：`<项目> [分支] [渠道] [标签] [spm]`
- 分支可选，不传则从 Jenkins 拉取列表交互选择
- 渠道/标签支持中文别名（示例渠道A/Official/正式/RC），位置灵活
- Android 项目：项目、分支、渠道、标签、spm
- 非 Android（iOS/Win/Harmony）：只需项目 + 分支

**支持的项目列表** → 见 [references/app-build.md](references/app-build.md)

### 小游戏构建（CocosCreator）

```bash
# 简单项目
python minigame/build.py 示例项目C-cocos master

# 带额外参数
python minigame/build.py 示例小游戏D dev --platform web --stage test

# 跳过确认
python minigame/build.py 示例项目C-cocos master --yes
```

**参数说明**：`<项目> <分支> [--参数名 值 ...] [--yes]`

**支持的项目和额外参数** → 见 [references/minigame-build.md](references/minigame-build.md)

## 完整流程

### APP 构建流程

1. **参数处理** — 交互式选择缺失的渠道/标签/SPM
2. **用户确认** — 展示完整参数表格，等待确认
3. **触发构建** — Jenkins Crumb + buildWithParameters
4. **轮询等待** — 每 15 秒检查状态，最长 30 分钟
5. **提取下载链接** — 从控制台末尾解析 Nexus APK URL
6. **钉钉通知** — Markdown 格式结果。**失败时自动分析原因并提供建议，@所有人通知**。**RC 构建成功时 @配置手机号 提示开启审核**
7. **下载 APK** — 下载到 `~/Desktop/APP-Download/<项目名>/`
8. **安装到手机**（可选）— 调用 `APK安装_卸载旧版本.exe`
9. **保存测试通过邮件**（RC 包，可选）— 自动填充项目名/版本号/渠道/链接

### 小游戏构建流程

1. 参数处理 → 2. 确认 → 3. 触发 Jenkins → 4. 轮询等待 → 5. 提取下载链接 → 6. 钉钉通知 → 7. 保存测试通过邮件（可选）

## 钉钉通知格式

Markdown 表格，包含项目、分支、版本、构建号、耗时、结果：
- **构建失败**：自动分析原因和解决建议，@所有人
- **RC 构建成功**：@配置的手机号，提示"请开启审核"
- **构建详情**：链接指向 Jenkins 控制台日志
- **更新内容**：从 Jenkins changelog 获取

## 发送测试通过邮件

详见 [references/send-email.md](references/send-email.md)

```bash
# 从链接自动填充
python tools/send_email.py --url "<下载链接>" --draft
```

## 配置

详见 [references/config.md](references/config.md)

所有配置在 `config.sh` 中。首次使用复制模板并填写：

```bash
cp config.sh.example config.sh
# 编辑 config.sh 填入实际 Token/密码
```

> **注意**：`config.sh` 已在 `.gitignore` 中，不会提交到版本控制。
