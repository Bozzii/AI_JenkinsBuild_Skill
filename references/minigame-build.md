# 小游戏构建参考

## 项目映射（小游戏）

| 项目 | Jenkins Job | 额外参数 |
|------|------------|---------|
| 示例小游戏D | example-d-mini | 有 |
| 示例小游戏E | example-e-mini | 有 |
| 示例项目C-cocos | 示例项目C（CocosCreator3.x移动端） | 无 |

## 额外参数

| 参数 | 类型 | 说明 | 支持项目 |
|------|------|------|---------|
| `--platform` | string | 构建平台（web/example-mini-a/example-mini-b 等） | 全部小游戏 |
| `--stage` | string | 服务器环境（prod/test） | 全部小游戏 |
| `--tree` | string | 构建目录 | 部分小游戏 |
| `--noCheckTag` | bool | 不检测标签 | 全部小游戏 |
| `--OpenSourceMaps` | bool | 开启源代码映射 | 全部小游戏 |
| `--config` | bool | 仅构建配置 | 全部小游戏 |
| `--webDebug` | bool | Web 插入 vConsole 调试插件 | 全部小游戏 |

## 小游戏构建流程

1. 参数处理（支持交互选择缺失参数） → 2. 确认 → 3. 触发 Jenkins → 4. 轮询等待 → 5. 提取下载链接 → 6. 钉钉通知 → 7. 保存测试通过邮件（可选）
