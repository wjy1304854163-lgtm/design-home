# 工业设计情报 Agent

在 GitHub Actions 选择 Industrial Design Radar → Run workflow → main 可手动运行。定时任务按 UTC 00:17 触发，可能排队延迟。需允许 Actions 写入 main。公开仓库长期无活动时 GitHub 可能暂停定时任务。

修改 daily.py 的 SOURCES 和 CATEGORIES 可调整 RSS/Atom 来源与英日关键词。按媒体轮流选取近 72 小时内匹配的文章，每次至多 8 条，按标题或网址去重 30 天。同日重跑会补充新条目。查看 [日报目录](../space/radar/) 和 Actions 警告了解失败来源。若全部失败，任务报错并保留旧档。

在 Actions 运行器上使用 Qwen2.5-1.5B-Instruct 分析所选公开标题和摘要，无需个人密钥。模型加载或响应异常时仅生成索引。媒体覆盖并不代表所有国家，分类和模型判断可能有误。

本地使用 Python 3.11+，在仓库根目录执行 `python3 radar/test_daily.py` 做离线测试，执行 `python3 radar/daily.py` 会写入实际日报目录。本地 AI 依赖安装见工作流 Prepare CPU inference 步骤，需下载约 3 GB 模型权重。要暂停采集，在 Actions 中禁用该工作流。
