"""Render the research libraries and monthly reports from the same archived cases."""
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from web import safe


QUESTIONS = {
    "展览与活动": "如果只能现场观察三分钟，哪些交互、结构与工艺值得记录？",
    "材料与制造": "如果替换材料，最先受到影响的是成形精度、表面质感，还是拆解回收？",
    "出行": "在相同的乘员和行李条件下，如何测量布局变化带来的空间收益？",
    "硬件与交互": "遮住屏幕后，哪些操作还能靠触感完成？可以记录首次操作的误触次数。",
    "家具与照明": "改变使用者的身高和坐姿，哪些接触点或光照位置需要调节？",
    "日用产品": "单手完成取用、操作和收纳时，哪一步需要换手或额外支撑？",
    "设计评选": "评审看重的设计特征中，哪些可以通过用户测试验证？",
}


def _write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _link(item):
    return f'[{safe(item["title"])}]({item["url"]})'


def _catalogs(folder, months):
    cases = ["# 竞品数据库", "", "[情报首页](../) · [设计灵感库](../inspiration/) · [月报](../monthly/)",
             "", "按收录时间整理重点案例。分数代表研究优先级，技术摘录请回到原文核对。"]
    ideas = ["# 设计灵感库", "", "[情报首页](../) · [竞品数据库](../competitors/) · [月报](../monthly/)",
             "", "图片链接指向来源网站。图像观察和 AI 解读可能有误，请对照原图和原文。"]
    for month, records in months.items():
        focus = [r for r in records if r["important"]]
        if not focus:
            continue
        heading = ["", f"## {month}", "", f"[本月趋势](../monthly/{month}.md) · {len(focus)} 个重点案例", ""]
        cases.extend(heading + ["| 收录日 | 类别 | 分数 | 案例与来源 | 技术摘录 |",
                                "| --- | --- | ---: | --- | --- |"])
        ideas.extend(heading)
        for item in focus:
            label = safe(item["category"])
            title = _link(item)
            day = item["day"]
            source = safe(item["source"])
            evidence = safe(item["tech"][0]) if item.get("tech") else "待核对原文"
            cases.append(f'| [{day}](../{day}.md) | {label} | {item["score"]} | '
                         f'{title}<br>{source} · {safe(item["channel"])} | {evidence} |')
            ideas.extend([f"### {label} · {title}", "", f"[{day} 日报](../{day}.md) · {source}", ""])
            if item.get("image"):
                ideas.extend([f'[查看产品图]({item["image"]})', ""])
            if item.get("visual"):
                ideas.extend([f'**图像观察**　{safe(item["visual"])}', ""])
            if item.get("note"):
                ideas.extend([f'**设计解读**　{safe(item["note"])}', ""])
            else:
                ideas.extend(["**研究问题**　" + QUESTIONS.get(item["category"], "哪项设计选择值得做原型验证？"), ""])
    if not any(r["important"] for rows in months.values() for r in rows):
        for page in (cases, ideas):
            page.extend(["", "本库暂未收录重点案例。"])
    _write(folder / "competitors/README.md", cases)
    _write(folder / "inspiration/README.md", ideas)


def _trends(month, months, today):
    first = date.fromisoformat(month + "-01")
    last = first.replace(day=monthrange(first.year, first.month)[1])
    previous_end = first - timedelta(days=1)
    prior_month = previous_end.isoformat()[:7]
    end = min(last, today)
    if end < last:
        previous_end = previous_end.replace(day=min(end.day, previous_end.day))

    records = months[month]
    prior = [r for r in months.get(prior_month, []) if r["day"] <= previous_end.isoformat()]
    focus = sum(r["important"] for r in records)
    pub_count = len({r["source"] for r in records})
    lines = [f"# 工业设计趋势 · {month}", "", "[全部月报](./) · [竞品数据库](../competitors/) · [设计灵感库](../inspiration/)",
             "", f"截至 {end}，共收录 **{len(records)}** 条，其中 **{focus}** 条重点案例，覆盖 **{pub_count}** 个来源。",
             "", "> 按归档日期统计普通与重点情报。样本受采集范围和筛选规则影响，不能据此推算市场份额。"]
    if not records:
        return lines + ["", "本月暂无可分析的样本。"]

    counts = Counter(r["category"] for r in records)
    before = Counter(r["category"] for r in prior)
    categories = sorted(counts.keys() | before.keys(), key=lambda k: (-counts[k], k))
    if prior:
        lines.extend(["", f"对照期为 {prior_month}-01 至 {previous_end}，共 {len(prior)} 条。"
                      "变化按条数计算，来源或收录天数变化也会影响结果。"])
    else:
        lines.extend(["", "上月对应时段暂无样本，暂不比较增减。"])
    lines.extend(["", "| 类别 | 本期 | 占比 | 上期 | 变化 |", "| --- | ---: | ---: | ---: | ---: |"])
    for cat in categories:
        n = counts[cat]
        delta = f"{before[cat]} | {n - before[cat]:+d}" if prior else "— | —"
        lines.append(f"| {safe(cat)} | {n} | {n / len(records):.0%} | {delta} |")

    lines.extend(["", "## 值得复看的方向", "", "按收录量选取前三类，各列出最多两个案例，优先展示重点和高分案例。"])
    for cat in categories[:3]:
        if not counts[cat]:
            break
        group = [r for r in records if r["category"] == cat]
        group.sort(key=lambda r: (r["important"], r["score"]), reverse=True)
        question = QUESTIONS.get(cat, "哪项设计选择值得做原型验证？")
        lines.extend(["", f"### {safe(cat)} · {len(group)} 条", "", question, ""])
        for r in group[:2]:
            lines.append(f'- {_link(r)} · {safe(r["source"])} · [{r["day"]} 日报](../{r["day"]}.md)')
    return lines


def build(folder: Path, items: list[dict], day: str):
    """Rebuild deterministic Markdown pages, including the current partial month."""
    today = date.fromisoformat(day)
    groups = defaultdict(list)
    groups[day[:7]] = []
    for item in sorted(items, key=lambda r: (r["day"], r["score"], r["url"]), reverse=True):
        if item["day"] <= day:
            groups[item["day"][:7]].append(item)
    months = dict(sorted(groups.items(), reverse=True))
    _catalogs(folder, months)
    index = ["# 月度设计趋势", "", "[情报首页](../) · [竞品数据库](../competitors/) · [设计灵感库](../inspiration/)", ""]
    for month, records in months.items():
        index.append(f"- [{month}]({month}.md) · {len(records)} 条")
        _write(folder / "monthly" / f"{month}.md", _trends(month, months, today))
    _write(folder / "monthly/README.md", index)
