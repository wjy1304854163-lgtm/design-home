# 工业设计情报 Agent

[最新日报](../space/radar/) · [大暖通专题](../space/radar/hvac/) · [资料库](../space/radar/archive/) · [竞品数据库](../space/radar/competitors/) · [设计灵感库](../space/radar/inspiration/) · [月度趋势](../space/radar/monthly/)

每天北京时间 **08:17**（UTC 00:17）由 [GitHub Actions](https://github.com/wjy1304854163-lgtm/design-home/actions/workflows/radar.yml) 调度。GitHub 可能延迟启动。需要手动补采时，在 Actions 里选择 Industrial Design Radar → Run workflow → main。当前工作流只允许在 main 上归档，分支规则需允许工作流写入。

## 每天看什么

1. 综合情报展示可供验证的设计问题和原文。每天最多展示 8 条，其中研究优先级达到 70 分的前 3 条进入深研。未达到阈值时不强行填满名额。
2. 资料库按天保存综合情报入选记录的分数、评分依据、出处和机器可读 JSON。超出深研名额的条目也保留。按同日总量控制开销，最多归档 24 条。
3. 竞品库可按产品类别、来源和原文技术摘录比较重点案例。灵感库提供案例配图链接、视觉观察和研究切入点。条目是设计参考，未核定为特定品牌的直接竞品。
4. 月报每天更新当月统计，跨月后保留历史报告。对照期采用上月同期，月末比较整月。样本量代表采集结果，不能据此推断销量或市场份额。

## 大暖通行业前沿报告

日报开头独立展示最多 3 条行业动态，不占综合情报的 8 个展示位，也不计入综合月报。选题覆盖热泵与供暖、空调与冷热源、新风与空气品质、制冷技术与工质、楼宇控制与能效、余热与储能。

专题回看近 7 天的行业订阅，兼收其他渠道的暖通线索。优先选择不同技术方向、新品、研究、实测和标准动态，沿用 30 天去重。同日补采保留已收录条目。中文速读基于标题与订阅摘要，设计验证建议是选题提示。产品参数和法规适用范围请核对原文。

[专题目录](../space/radar/hvac/) 按日期直达日报内的对应栏目。当天的结构化记录保存在 `space/radar/hvac/YYYY-MM-DD.json`。没有新增报道时保留栏目并说明情况。可在 `radar/hvac.py` 调整订阅源、天数、条数与选题。

## 信源和清洗

| 通道 | 主要来源 | 时间范围 |
| --- | --- | --- |
| 大暖通专题 | Cooling Post、Natural Refrigerants、HVAC&R News、HPAC Magazine、EHPA、ACHR NEWS | 7 天 |
| 设计媒体 | Yanko Design、Dezeen、Design Milk、designboom、Spoon & Tamago、AXIS | 72 小时 |
| 品牌官网 | Apple Newsroom、Samsung Global | 72 小时 |
| 国际奖项 | Good Design Australia 和 GOOD DESIGN Japan 的官方动态 | 30 天 |
| 豆包联网搜索（可选） | 火山方舟 Responses API 的 web_search 工具，使用中、英、日关键词检索全球新品 | 72 小时 |

自动清理 HTML、追踪参数和片段，按规范网址或忽略标点、大小写的标题去重 30 天。各来源按时间倒序轮流取样，同一产品不同报道仍可能同时出现。搜索仅接收带引用、能解析发布日期的 HTTPS 链接。日期可能来自模型，重要线索需核对。各来源状态可在日报末尾展开，成功 0 条表示未找到符合条件的近期动态。

## 评分与研究

- Qwen2.5-1.5B-Instruct 对标题与摘要按 0 至 4 档评估，从不相关、营销榜单、一般产品新闻、结构或材料创新，到有证据的独创方案。取五个候选数字的相对概率加权，折算为 0 至 50 分。
- 编辑规则基准 16 分，含工艺或结构线索加 18 分，标题直接命中产品分类加 10 分，一手品牌或奖项来源加 6 分，促销或榜单扣 10 分。模型失败时规则分乘二并标明「规则代评」。得分表示研究优先级。
- 重点文章获取公开正文，抽取最多两段技术原文和一张配图。SmolVLM-256M-Instruct 只保留图片中推测的颜色和几何形态标签，Qwen 综合标题、正文片段、技术摘录和视觉观察给出中文解读。模型可能误认对象、规格和材质。无法访问原文、图片或模型时标记缺失，不伪造证据。仅保留配图外链与短摘录，不存储全文或图片文件。
- 同一天重跑会补采，已选重点保留名额。全部渠道失败时不覆盖归档。每期入库数据保存在 space/radar/archive/YYYY-MM-DD.json，日报和各库由程序生成。请将长期个人笔记单独存放。

## 可选服务

在仓库 **Settings → Secrets and variables → Actions** 设置，勿将密钥写入代码、笔记或聊天。常规采集与本地模型不需要第三方 API 密钥。

| 用途 | Secrets 中添加 | Variables 中添加 |
| --- | --- | --- |
| 豆包联网搜索 | `ARK_API_KEY` | `ARK_MODEL` 填已开通 web_search 的方舟模型或推理接入点 ID |
| 飞书群推送 | `FEISHU_WEBHOOK` 填目标群自定义机器人的 HTTPS Webhook | 确认群成员可接收内容后将 `ENABLE_FEISHU` 设为 `true` |

豆包使用北京区域的方舟接口，可能产生搜索和推理费用。无配置时跳过。飞书仅在定时任务成功提交有内容的日报后推送标题、数量和链接；手动运行不会发送。机器人需允许文本消息，关键词可设为「工业设计日报」。当前不支持要求签名的机器人。删除开关即可停发。群成员仍需有对应的 GitHub 权限才能打开私有日报。

## 维护和本地复现

在仓库根目录使用 Python 3.12。离线测试无需下载模型，不会发消息或写入真实日报。安装依赖本身需要联网。

```sh
python -m pip install -r radar/requirements.txt
python -B -m unittest discover -s radar
```

需要运行完整采集时，先安装 CPU 推理依赖。首次会下载数 GB 的模型文件。以下命令会更新本地 space/radar，不会自行推送。

```sh
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install transformers==4.57.3
python radar/daily.py
```

信源配置见 daily.py 与 sources.py。调整阈值、篇数和类别可修改 daily.py 顶部常量，评分规则见 editor.py。暂停自动运行可在 Actions 中禁用工作流。长时间无活动的公开仓库可能被 GitHub 暂停定时任务。
