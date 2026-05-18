# APP 构建参考

## 项目映射（APP）

| 项目 | Jenkins Job | 平台 |
|------|------------|------|
| 示例项目A、示例项目A-android | app_example_a_android | Android |
| 示例项目A-ios | app_example_a_ios | iOS |
| 示例项目B、示例项目B-android | app_example_b_android | Android |
| 示例项目B-ios | app_example_b_ios | iOS |
| 示例项目C-cocos | 示例项目C（CocosCreator3.x移动端） | Cocos |

## APP 参数

| 参数 | 说明 | 必填 |
|------|------|------|
| 项目 | 游戏名称（支持智能匹配，见下方说明） | 是 |
| 分支 | Git 分支，不填则从 Jenkins 拉取列表交互选择 | 否 |
| 渠道 | `Official`, `ChannelA`, `ChannelB`, `ChannelC` | Android 建议填 |
| 标签 | `Beta` 或 `RC` | Android 建议填 |
| spm | 版本号（部分分支需要） | 选填 |

### 项目名智能匹配

项目名支持多种写法，自动解析到正确的 Jenkins Job：

| 你输入 | 识别为 |
| -------- | -------- |
| `示例项目A` | 示例项目A Android（默认） |
| `示例项目A ios` | 示例项目A iOS |
| `示例项目A-android` | 示例项目A Android |

规则：

- 空格和连字符通用：`示例项目A ios` = `示例项目A-ios`
- 平台后缀大小写不敏感：`ios` = `IOS` = `iOS`
- 不写平台默认 Android

### 渠道/标签中文别名

渠道和标签支持中文名自动识别：

| 你输入 | 识别为 |
| -------- | -------- |
| 官方、官网 | `Official` |
| 示例渠道A | `ChannelA` |
| 正式 | `RC` |
| 测试 | `Beta` |

同时也支持大小写不敏感匹配，如 `channela` → `ChannelA`。

### 分支交互选择

分支参数可选，不传时自动从 Jenkins 拉取分支列表供选择：

```bash
python app/build.py 示例项目A            # 拉取分支列表，交互选择
python app/build.py 示例项目A 华为        # 渠道自动识别，交互选择分支
```

支持输入编号选择，或直接输入分支名。

### 智能参数重排

当第二个参数匹配渠道或标签别名时，自动重排参数顺序：

| 你输入 | 项目 | 渠道 | 标签 | 分支 |
|--------|------|------|------|------|
| `示例项目A 示例渠道A` | 示例项目A | ChannelA | - | 交互选择 |
| `示例项目A 示例渠道A 正式` | 示例项目A | ChannelA | RC | 交互选择 |

### 更新内容交互填写

保存 RC 包邮件草稿时，如果 Jenkins changelog 为空，会提示手动输入更新内容（输入空行结束），自动填入邮件正文。

### 终止构建

通过 `stop_build()` 函数终止正在运行的 Jenkins 构建：

```python
from common import stop_build
stop_build('app_example_a_android', 'master', 123)
```

## APP 构建流程

1. 参数处理 → 2. 确认 → 3. 触发 Jenkins → 4. 轮询等待 → 5. 提取下载链接 → 6. 钉钉通知（失败分析+@所有人 / RC成功@提醒开启审核） → 7. 下载 APK → 8. 安装到手机（可选） → 9. 保存测试通过邮件（RC 包）
