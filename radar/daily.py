"""Collect, score, research, and publish the Beijing-day edition."""
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
from pathlib import Path
from urllib.error import HTTPError

from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET

import editor
import hvac
import library
import research
import room_ac
import sources
from web import clean, get, normalized, safe

SOURCES = {
    "Yanko Design": "https://www.yankodesign.com/feed/",
    "Dezeen": "https://www.dezeen.com/design/feed/",
    "Design Milk": "https://design-milk.com/feed/",
    "designboom": "https://www.designboom.com/design/feed/",
    "Spoon & Tamago": "https://www.spoon-tamago.com/feed/",
    "AXIS": "https://www.axismag.jp/feed",
}
CATEGORIES = {
    "展览与活动": r"exhibitions?\b|设计展|展示会",
    "材料与制造": r"material|recycl|bioplastic|3d.print|fabrication|素材|成形|材料|工艺|制造",
    "出行": r"vehicle|automotive|bike|mobility|scooter|electric car|\bvan\b|自動車|汽车|骑行|出行",
    "硬件与交互": r"robot|device|phone|camera|audio|wearable|gadget|keyboard|speaker|headphone|watch|usb-c|"
              r"\b(?:tv|tablet|galaxy|hardware|display|headset|macbook|ipad|airpods|monitor)\b|ロボット|硬件|设备|相机|手机|机器人|交互",
    "日用产品": r"packaging|appliance|kitchen|tool|bottle|glasses|vacuum|fridge|パッケージ|包装|家电|日用",
    "家具与照明": r"furniture|chair|stool|lamp|lighting|sofa|desk|\btable\b|家具|照明|灯具",
    "设计评选": r"design award|design competition|design winners|设计奖|デザイン賞",
}
TZ = timezone(timedelta(hours=8))
DAILY_LIMIT = 24
THRESHOLD = 70
FOCUS_LIMIT = 3
NAV = "[大暖通专题](hvac/) · [资料库](archive/) · [竞品库](competitors/) · [灵感库](inspiration/) · [月报](monthly/)"


def category(text):
    for label, pattern in CATEGORIES.items():
        if re.search(pattern, text, re.I):
            return label
    if re.search(r"product design|industrial design|プロダクト|工业设计|产品设计", text, re.I):
        return "日用产品"


def parse(data, source, now):
    industry = source in hvac.FEEDS
    root = ET.fromstring(data)
    if root.tag.split("}")[-1] not in ("rss", "feed", "RDF"):
        raise ValueError("非订阅内容")
    for node in root.findall(".//{*}item") + root.findall("{*}entry"):
        def field(name):
            return node.findtext("{*}" + name) or ""
        stamp = field("pubDate") or field("published") or field("updated") or field("date")
        date = sources.dated(stamp, now, hvac.WINDOW if industry else 3)
        link = next((x.get("href") or x.text for x in node.findall("{*}link")
                     if x.get("rel", "alternate") == "alternate"), "")
        url = normalized(link)
        title = clean(field("title"))[:180]
        description = field("description") or field("summary") or field("content")
        summary = clean(description)[:320]
        label = hvac.topic(title, summary) if industry else (
            room_ac.kind(title, summary) or category(title) or category(summary))
        if not all([date, url, title, label]):
            continue
        image = next((x.get("url") for x in node if x.get("url") and
                      (x.get("medium") == "image" or x.get("type", "").startswith("image/"))), "")
        if not image and "<img" in description:
            tag = BeautifulSoup(description, "html.parser").find("img")
            image = tag.get("src") if tag else ""
        yield dict(source=source, title=title, summary=summary, category=label,
                   date=date, url=url, channel="大暖通" if industry else "设计媒体", image=normalized(image))


def fetch(pair):
    name, url = pair
    try:
        if name in room_ac.NEWS or name in room_ac.CATALOGS:
            return room_ac.fetch(name, datetime.now(TZ))
        return list(parse(get(url), name, datetime.now(TZ)))
    except Exception as error:
        reason = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
        print(f"::warning::{name} {reason}")
        return None


def collect(now):
    with ThreadPoolExecutor(8) as pool:
        extra = pool.submit(sources.collect, now)
        channels = SOURCES | hvac.FEEDS | dict.fromkeys([*room_ac.NEWS, *room_ac.CATALOGS])
        feeds = dict(zip(channels, pool.map(fetch, channels.items())))
    rows, status = extra.result()
    for name, feed in feeds.items():
        status[name] = f"成功 {len(feed)} 条" if feed is not None else "失败"
        rows.extend(feed or [])
    print("采集", status, flush=True)
    if not any(v.startswith("成功") for v in status.values()):
        raise RuntimeError("全部来源访问或解析失败，保留现有归档")
    queues = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["date"], reverse=True):
        queues[row["source"]].append(row)
    return [r for group in zip_longest(*queues.values()) for r in group if r], status


def keys(row):
    return [row["url"].rstrip("/"), re.sub(r"[\W_]+", "", row["title"].casefold())]


def select(raw, seen, day, budget):
    items = []
    for row in raw:
        row = row.copy()
        if len(items) >= budget:
            break
        row["url"] = normalized(row["url"])
        if not row["url"] or any(key in seen for key in keys(row)):
            continue
        title = category(row["title"])
        label = title or category(row["summary"])
        if row["channel"] == "国际奖项":
            label = label or "设计评选"
        if not label:
            continue
        row.update(day=day, title_match=bool(title), category=label,
                   important=False, note="", visual="", tech=[], status="")
        row.setdefault("image", "")
        items.append(row)
        seen.update({k: day for k in keys(row) if k})
    return items


def process(items):
    pending = [r for r in items if r.get("ai") is None]
    editor.rank(pending)
    items.sort(key=lambda r: (r["score"], r["date"]), reverse=True)
    # Previously selected cases keep their research slots on same-day retries.
    remaining = FOCUS_LIMIT - sum(r["important"] for r in items)
    for row in items:
        if remaining > 0 and row["score"] >= THRESHOLD and not row["important"]:
            row.update(important=True, note="", status="")
            remaining -= 1
        if row["important"] and not row["visual"]:
            details = research.enrich(row)
            if not row["status"] or details["text"] or details["visual"]:
                row.update(details)
                row["note"] = ""
    research.release()
    items.sort(key=lambda r: r["important"], reverse=True)
    for row in items[:8]:
        if row["channel"] == "国际奖项" and not row["important"] and not row["note"]:
            row["note"] = "奖项动态。建议核对评审意见与获奖作品的实测表现，避免将奖项直接等同于产品性能。"
    missing = [row for row in items[:8] if not row["note"] and not row.get("edited")]
    if missing:
        try:
            for row, note in zip(missing, editor.analyze(missing), strict=True):
                row["note"] = note
        except Exception as error:
            print("::warning::AI analysis unavailable", type(error).__name__)
    for row in items:
        if row.get("edited"):
            row["note"] = row["edited"]
        for key in ("text", "summary", "title_match"):
            row.pop(key, None)
        if not row["important"]:
            row["image"] = ""


def edition(day, items, status, industry):
    focus = sum(r["important"] for r in items)
    lines = ["# 全球工业设计情报 · " + day, NAV,
             f"综合情报 **{len(items)}** 条 · [大暖通 **{len(industry)}** 条](#{hvac.TITLE}) · 重点研究 **{focus}** 条 · [全部评分](archive/{day}.md)",
             "> AI 初稿仅供选题。图像观察可能误判，材料、参数与产品名称请核对原文。"]
    lines.extend(hvac.section(industry, status))
    if not items:
        lines.append("## 综合情报\n\n本期暂无新增综合情报。")
    for i, r in enumerate(items[:8]):
        if i == 0 or i == focus:
            lines.append("## 重点研究" if r["important"] else "## 快讯")
        lines.extend([f'### [{safe(r["title"])}]({r["url"]})',
                      f'{r["category"]} · {r["score"]} 分 · {safe(r["source"])} · {r["date"][:10]}'])
        if r["image"]:
            lines.append(f'[![来源配图]({r["image"]})]({r["url"]})')
        if r.get("edited"):
            lines.append("**校订要点**　" + safe(r["edited"]))
        if r["note"] and not r.get("edited"):
            lines.append(safe(r["note"]))
        elif not r.get("edited"):
            lines.append("AI 解读未生成，保留原文索引。")
        if r["important"]:
            if r["tech"]:
                lines.append("**技术线索 · 原文摘录**\n\n" + "\n".join("> " + safe(s) for s in r["tech"]))
            if r["visual"]:
                lines.append("**画面色彩与形态 · AI 推测**　" + safe(r["visual"]))
            lines.append("**验证方向**　" + editor.lens(r))
            lines.append("处理状态 · " + safe(r["status"]))
    lines.append("<details><summary>各来源采集状态（去重前）</summary>\n\n" +
                 "\n".join(f"- {safe(k)} · {safe(v)}" for k, v in status.items()) + "\n\n</details>")
    return "\n\n".join(lines) + "\n"


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def publish(folder, day, items, status, seen, industry):
    archive = folder / "archive"
    archive.mkdir(exist_ok=True)
    save_json(archive / f"{day}.json", items)
    save_json(folder / "seen.json", seen)
    hvac.archive(folder, day, industry)
    report = edition(day, items, status, industry)
    if (folder / "hvac" / f"{day}-original.md").exists():
        report += f"\n[查看暖通专题调整前的完整内容](hvac/{day}-original.md)\n"
    if (archive / f"{day}-original.md").exists():
        report += f"\n[查看初版校订稿](archive/{day}-original.md)\n"
    (folder / f"{day}.md").write_text(report)
    table = [f"# 资料库 · {day}", "", f"[当天日报](../{day}.md) · [评分方法](../../../radar/)", "",
             "| 分流 | 总分 | AI / 50 | 依据 | 类别 | 标题 | 来源 | 发布日 |", "|---|---:|---:|---|---|---|---|---|"]
    for r in items:
        mode = "深研" if r["important"] else "归档"
        value = r["ai"] if r["ai"] is not None else "规则代评"
        table.append(f'| {mode} | {r["score"]} | {value} | {r["reason"]} | {r["category"]} | '
                     f'[{safe(r["title"])}]({r["url"]}) | {safe(r["source"])} · {r["channel"]} | {r["date"][:10]} |')
    (archive / f"{day}.md").write_text("\n".join(table) + "\n")
    all_items = []
    index = ["# 资料库", "", "[情报首页](../) · 每条记录保留来源、日期和评分。", ""]
    for path in sorted(archive.glob("????-??-??.json"), reverse=True):
        records = json.loads(path.read_text())
        all_items.extend(records)
        index.append(f"- [{path.stem}]({path.stem}.md) · {len(records)} 条 · [JSON]({path.name})")
    (archive / "README.md").write_text("\n".join(index) + "\n")
    library.build(folder, all_items, day)
    days = sorted(folder.glob("????-??-??.md"), reverse=True)
    home = ["# 工业设计日报", "", NAV, "", f"## [最新一期 · {day}]({day}.md)", "",
            f"综合情报 {len(items)} 条，重点研究 {sum(r['important'] for r in items)} 条。", "",
            f"[{hvac.TITLE} · {len(industry)} 条]({day}.md#{hvac.TITLE}) · "
            f"挂机与柜机 {hvac.share(industry)}", ""]
    if any(r["important"] for r in items):
        home.extend(["### 综合情报重点研究", ""])
    home += [f'- [{safe(r["title"])}]({r["url"]})' for r in items if r["important"]]
    home += ["", "## 往期日报", ""] + [f"- [{p.stem}]({p.name})" for p in days[1:]]
    (folder / "README.md").write_text("\n".join(home).strip() + "\n")


def run(folder=Path("space/radar")):
    now = datetime.now(TZ)
    day = now.date().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    raw, status = collect(now)
    state = folder / "seen.json"
    seen = json.loads(state.read_text()) if state.exists() else {}
    cutoff = (now.date() - timedelta(days=30)).isoformat()
    seen = {k.rstrip("/"): v for k, v in seen.items() if v >= cutoff}
    path = folder / "archive" / f"{day}.json"
    items = json.loads(path.read_text()) if path.exists() else []
    lookup = {normalized(row["url"]).rstrip("/"): row for row in raw}
    for row in items:
        seen.update({k: day for k in keys(row) if k})
        source = lookup.get(keys(row)[0], {})
        row.update(summary=source.get("summary", row.get("edited", "")),
                   title_match=bool(category(row["title"])), image=row["image"] or source.get("image", ""))
    desk = folder / "hvac" / f"{day}.json"
    industry = json.loads(desk.read_text()) if desk.exists() else []
    for row in industry:
        seen.update({k: day for k in keys(row)})
    hvac.update(raw, industry, seen, day, keys)
    general = [r for r in raw if r["channel"] != "大暖通"]
    items.extend(select(general, seen, day, DAILY_LIMIT - len(items)))
    process(items)
    publish(folder, day, items, status, seen, industry)
    print(f"{day} 归档 {len(items)} · 重点 {sum(r['important'] for r in items)} · "
          f"视觉 {sum(bool(r['visual']) for r in items)} · AI评分 {sum(r['ai'] is not None for r in items)}")


if __name__ == "__main__":
    run()
