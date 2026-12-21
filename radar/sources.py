"""Brand newsrooms, international awards and optional Ark web search."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET

from web import NoRedirect, clean, get, valid

BRAND = "品牌官网"
AWARD = "国际奖项"
SEARCH = "豆包搜索"
JAPAN = "GOOD DESIGN Japan"
FEEDS = {
    "Apple Newsroom": (BRAND, "https://www.apple.com/newsroom/rss-feed.rss"),
    "Samsung Global": (BRAND, "https://news.samsung.com/global/feed/"),
    "Good Design Australia": (AWARD, "https://good-design.org/feed/"),
    JAPAN: (AWARD, "https://www.g-mark.org/en/news"),
}
PRODUCT = re.compile(
    r"\b(?:design|hardware|display|screen|robot\w*|appliance\w*|vacuum|fridge|refrigerator|"
    r"fold\w*|smartphone\w*|headset\w*|galaxy|buds|watch|iphone|airpods|ipad|macbook|"
    r"vision pro|imac|speaker\w*|sensor\w*|monitor\w*|television\w*|tv\w*|wearable\w*)\b", re.I)
AWARDS = re.compile(r"\b(?:awards?|IDEA|winners?|honou?rees?|finalists?|jurors?|ceremony)\b", re.I)


def dated(stamp, now, days):
    try:
        try:
            when = datetime.fromisoformat(stamp)
        except ValueError:
            when = parsedate_to_datetime(stamp)
        if not when.tzinfo:
            # Date-only search results lack a timezone. Keep their calendar date.
            when = when.replace(tzinfo=now.tzinfo if len(stamp) == 10 else timezone.utc)
        if timedelta() <= now - when <= timedelta(days=days):
            return when.astimezone(now.tzinfo).isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def japan_news(url, now):
    """The Japanese GOOD DESIGN AWARD publishes a dated news listing, not an RSS feed."""
    page = BeautifulSoup(get(url), "html.parser")
    links = page.select('a[href*="/news/"]')
    if not links:
        raise ValueError("missing news listing")
    results = {}
    for link in links:
        href = urljoin(url, link["href"])
        if not valid(href) or urlsplit(href).hostname != urlsplit(url).hostname:
            continue
        label = link.get_text(" ", strip=True)
        stamp = re.search(r"20\d{2}[./-]\d{1,2}[./-]\d{1,2}", label)
        time = link.find("time")
        if stamp:
            value = re.sub("[./]", "-", stamp.group())
            try:
                value = datetime.strptime(value, "%Y-%m-%d").date().isoformat()
            except ValueError:
                continue
            label = label.replace(stamp.group(), "").strip()
        elif time and time.get("datetime"):
            value = time["datetime"]
        else:
            continue
        title = clean(label)[:180]
        date = dated(value, now, 30)
        if re.search(r"メンテナンス|休業|システム障害|maintenance|office closure", title, re.I):
            continue
        if date and len(title) > 10:
            results[href] = dict(channel=AWARD, source=JAPAN, date=date, title=title,
                                 url=href, summary="")
    return sorted(results.values(), key=lambda x: x["date"], reverse=True)[:4]


def official(name, now):
    channel, url = FEEDS[name]
    if name == JAPAN:
        return japan_news(url, now)
    root = ET.fromstring(get(url))
    if root.tag.split("}")[-1] not in ("rss", "feed", "RDF"):
        raise ValueError("unexpected feed")
    articles = []
    entries = root.findall(".//{*}item") + root.findall("{*}entry")
    if not entries:
        raise ValueError("empty feed")
    for node in entries:
        def field(*keys):
            for key in keys:
                value = node.findtext("{*}" + key)
                if value:
                    return value
            return ""

        date = dated(field("pubDate", "published", "updated", "date"), now, 30 if channel == AWARD else 3)
        title = clean(field("title"))[:180]
        link = next((x.get("href") or x.text for x in node.findall("{*}link")
                     if x.get("rel", "alternate") == "alternate"), None)
        if not (date and title and link and valid(link)):
            continue
        if urlsplit(link).hostname.removeprefix("www.") != urlsplit(url).hostname.removeprefix("www."):
            continue
        summary = clean(field("description", "summary", "content"))[:320]
        relevant = AWARDS if channel == AWARD else PRODUCT
        if relevant.search(title + " " + summary):
            articles.append(dict(channel=channel, source=name, date=date, title=title,
                                 summary=summary, url=link))
    return sorted(articles, key=lambda x: x["date"], reverse=True)[:4]


def cited_results(response, now):
    """Keep only links that the search tool cited, never arbitrary model-generated URLs."""
    output = response["output"]
    blocks = [part for event in output if event.get("type") == "message"
              for part in event.get("content", []) if part.get("type") == "output_text"]
    if not blocks:
        raise ValueError("missing search output")
    citations = {ref["url"]: ref for part in blocks for ref in part.get("annotations", [])
                 if ref.get("type") == "url_citation" and ref.get("url")}
    text = "".join(part["text"] for part in blocks)
    # Allow a fenced JSON response. Never substitute the collection date for an unknown date.
    rows, _ = json.JSONDecoder().raw_decode(text[text.index("["):])
    if not isinstance(rows, list):
        raise ValueError("unexpected search output")
    if rows and not citations:
        raise ValueError("missing search citations")
    articles = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if not isinstance(url, str) or url not in citations or not valid(url):
            continue
        ref = citations[url]
        date = dated(ref.get("publish_time") or ref.get("publish_date") or row.get("date"), now, 3)
        title = clean(ref.get("title") or str(row.get("title") or ""))[:180]
        if title and date:
            articles.append(dict(channel=SEARCH, source=urlsplit(url).hostname, date=date,
                                 title=title, summary=clean(str(row.get("summary") or ""))[:320], url=url))
    return articles[:5]


def search(now):
    prompt = (
        f"今天是 {now.date()}，请用英文、日文、中文联网检索过去72小时全球工业设计新品，"
        "重点查找产品结构、材料创新、可维修性和交互设计，最多5条。引用原始发布页面。"
        '只返回JSON数组，每项包含title（原始标题）、url（与引用完全一致的HTTPS链接）、'
        'date（发布日期，ISO 8601）、summary（中文事实摘要）。不明日期或无结果返回空数组。'
    )
    body = {"model": os.environ["ARK_MODEL"], "tools": [{"type": "web_search"}], "input": prompt}
    req = Request("https://ark.cn-beijing.volces.com/api/v3/responses", json.dumps(body).encode(),
                  {"Authorization": "Bearer " + os.environ["ARK_API_KEY"], "Content-Type": "application/json"})
    with build_opener(NoRedirect).open(req, timeout=60) as response:
        return cited_results(json.loads(response.read(2_000_000)), now)


def collect(now):
    items, status = [], {}

    def load(name):
        try:
            rows = search(now) if name == SEARCH else official(name, now)
            return rows, f"成功 {len(rows)} 条"
        except HTTPError as error:
            return [], f"失败 HTTP {error.code}"
        except Exception as error:
            # Never include request details or secret values in the report.
            return [], f"失败 {type(error).__name__}"

    names = list(FEEDS)
    if os.getenv("ARK_API_KEY") and os.getenv("ARK_MODEL"):
        names.append(SEARCH)
    else:
        status[SEARCH] = "未配置"
    with ThreadPoolExecutor(len(names)) as pool:
        for name, (rows, state) in zip(names, pool.map(load, names)):
            items.extend(rows)
            status[name] = state
    return items, status
