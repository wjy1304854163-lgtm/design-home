"""A separately budgeted HVAC/R desk for the industrial design digest."""
import json
import re

import editor
import room_ac
from web import normalized, safe

TITLE = "大暖通行业前沿报告"
LIMIT = 4
AC_SLOTS = LIMIT // 2
WINDOW = 7
FEEDS = {
    "Cooling Post": "https://www.coolingpost.com/feed/",
    "Natural Refrigerants": "https://naturalrefrigerants.com/feed/",
    "HVAC&R News": "https://www.hvacrnews.com.au/feed/",
    "HPAC Magazine": "https://www.hpacmag.com/feed/",
    "EHPA": "https://www.ehpa.org/feed/",
    "ACHR NEWS": "https://www.achrnews.com/rss/17",
}
# Topic-specific questions are editorial prompts, not performance claims.
TOPICS = {
    "热泵与供暖": (r"heat[ -]?pump|hydronic|boiler|district heat|underfloor heat|water heater|热泵|地暖|锅炉|供暖|ヒートポンプ",
                 "对比低温工况下的供热量、除霜期间的水温波动和室外机噪声，哪些指标会影响安装位置？"),
    "新风与空气品质": (r"ventilation|indoor air|\bIAQ\b|air (?:filt|purif|quality|clean)|dehumid|\b[HE]RV\b|新风|通风|空气净化|除湿|換気",
                     "在相同洁净风量下比较噪声和功耗，再记录用户独立更换滤芯所需的步骤。"),
    "楼宇控制与能效": (r"thermostat|building (?:automation|management|control|energy)|smart building|\bBMS\b|HVAC controls?|楼宇自控|温控器|建筑节能",
                     "用相同气象和占用条件比较能耗，同时记录舒适区外的时长和人工干预次数。"),
    "余热与储能": (r"heat recovery|waste heat|thermal (?:energy )?storage|district cooling|余热|蓄冷|蓄热|热回收",
                 "比较热源和负荷的时间分布，核算水箱、管路及检修通道对机房面积的影响。"),
    "制冷技术与工质": (r"refrigeran|refrigeration|cold chain|cold storage|F-gas|low.GWP|\bR-?(?:290|32|744|454B|600a)\b|制冷|冷媒|冷链",
                   "核对工质、充注量与适用标准，再检查泄漏报警、标识和检修接口能否被准确识别。"),
    "空调与冷热源": (r"air[ -]?condition|chiller|\bVR[FV]\b|HVAC|heat exchanger|compressor|data cent(?:er|re) cooling|空调|冷水机|换热器|压缩机|エアコン",
                  "相同负荷下，机组的部分负荷能效、振动和检修净空如何影响机壳与风道布局？"),
}
EXCLUDE = re.compile(r"\b(?:appoints?|obituary|webinar|golf|scholarships?|sponsorship|register now|"
                     r"trade show|new ceo|joins|acquires|podcast|job openings?)\b|招聘|任命|报名", re.I)
SIGNAL = re.compile(r"launch|introduc|unveil|prototype|trial|retrofit|pilot|research|study|regulat|"
                    r"standard|efficien|demonstrat|innovati|\d\s?(?:kW|MW|%)|发布|首款|实测|能效|标准", re.I)


def topic(title, summary):
    if EXCLUDE.search(title):
        return None
    model_type = room_ac.kind(title, summary)
    if model_type:
        return model_type
    for text in (title, summary):
        for name, (pattern, _) in TOPICS.items():
            if re.search(pattern, text, re.I):
                return name


def excerpt(summary):
    """Remove common syndication footers before passing copy to the editor."""
    return re.split(r"\s+(?:Read More\b|The post .+? appeared first on)", summary, flags=re.I)[0][:220].strip()


def question(row):
    if row.get("topic") in room_ac.TYPES:
        return room_ac.design_test(row)
    title = row["title"]
    if re.search(r"\b(?:regulations?|rules?|standards?|mandate|ban|legislation)\b|法规|新规|标准", title, re.I):
        return "先核对适用地区、产品范围和生效节点。现有机型哪些需要改型、重新测试或更新能效标识？"
    if re.search(r"ice (?:thermal )?storage|蓄冰|冰蓄冷", title, re.I):
        return "按当地分时电价和逐时冷负荷复算节费，比较蓄冰槽占地、检修通道与峰时用电降幅。"
    return TOPICS[row["topic"]][1]


def update(raw, entries, seen, day, keys):
    """Prefer technical signals and diverse subjects. Keep existing same-day selections."""
    candidates, models = [], []
    for row in raw:
        tag = row.get("topic") or topic(row["title"], row["summary"])
        url = normalized(row["url"])
        if tag and url:
            pool = models if tag in room_ac.TYPES else candidates
            pool.append(dict(row, url=url, topic=tag))
    selected = [r for r in entries if r["topic"] in room_ac.TYPES]
    slots = min(AC_SLOTS - len(selected), LIMIT - len(entries))
    for best in room_ac.select(models, selected, seen, keys, slots):
        entry = {k: best[k] for k in ("topic", "title", "source", "date", "url")}
        entry.update(summary=excerpt(best["summary"]), note="", region=best.get("region", "地区待核"),
                     origin=best.get("origin", "新闻"))
        entries.append(entry)
        seen.update({k: day for k in keys(entry)})
    while candidates and len(entries) < LIMIT:
        def priority(r):
            return (all(e["topic"] != r["topic"] for e in entries),
                    bool(SIGNAL.search(r["title"] + " " + r["summary"])),
                    all(e["source"] != r["source"] for e in entries), r["date"])
        best = max(candidates, key=priority)
        candidates.remove(best)
        if any(k in seen for k in keys(best)):
            continue
        entry = {k: best[k] for k in ("topic", "title", "source", "date", "url")}
        entry.update(summary=excerpt(best["summary"]), note="")
        entries.append(entry)
        seen.update({k: day for k in keys(best)})
    entries.sort(key=lambda e: e["topic"] not in room_ac.TYPES)
    # Do not ask a model to invent a product announcement from a bare Chinese title.
    missing = [e for e in entries if not e["note"] and
               (e["topic"] not in room_ac.TYPES or not re.search("[一-龥]", e["title"]))]
    if missing:
        try:
            for row, note in zip(missing, editor.analyze(missing, industry=True), strict=True):
                row["note"] = note
        except Exception as error:
            print("::warning::HVAC briefing unavailable", type(error).__name__)


def share(entries):
    count = sum(r["topic"] in room_ac.TYPES for r in entries)
    return f"{count}/{len(entries)}（{count/len(entries):.0%}）" if entries else "暂无收录"


def section(entries, status):
    lines = [f"## {TITLE}"]
    if not entries:
        available = sum(status.get(k, "").startswith("成功") for k in [*FEEDS, *room_ac.NEWS, *room_ac.CATALOGS])
        lines.append("本期暂无符合条件的新动态。" if available else "本期行业信源暂不可用，未能核实新增动态。")
        return lines
    lines.append(f"**挂机与柜机 · {share(entries)}**　[往期专题](hvac/)")
    if sum(r["topic"] in room_ac.TYPES for r in entries) < AC_SLOTS:
        lines.append("本期可核实的新机型线索不足 2 条，空余位置优先补充其他暖通动态。")
    for r in entries:
        if r["topic"] in room_ac.TYPES:
            stamp = "官网机型 · 采集于 " if r["origin"] == "官网机型" else "报道于 "
            heading = f'{r["region"]} · {r["topic"]}'
        else:
            stamp, heading = "", r["topic"]
        lines.extend([f'### {heading} · [{safe(r["source"])}]({r["url"]}) · {stamp}{r["date"][:10]}',
                      f'**{safe(r["title"])}**'])
        if r["note"]:
            lines.append(safe(r["note"]))
        elif r["summary"]:
            lines.append("中文摘要暂缺，以下为原文节选。\n\n> " + safe(r["summary"]))
        lines.append("**设计验证**　" + question(r))
    return lines


def archive(folder, day, entries):
    root = folder / "hvac"
    root.mkdir(exist_ok=True)
    (root / f"{day}.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
    index = [f"# {TITLE}", "", "[工业设计日报](../) · 每期最多 4 条，优先为国内外挂机和柜机保留 2 个位置。", ""]
    for path in sorted(root.glob("????-??-??.json"), reverse=True):
        records = json.loads(path.read_text())
        labels = "、".join(dict.fromkeys(r["topic"] for r in records))
        index.append(f"- [{path.stem}](../{path.stem}.md#{TITLE}) · 挂机与柜机 {share(records)} · {labels or '暂无收录'}")
    (root / "README.md").write_text("\n".join(index) + "\n")
