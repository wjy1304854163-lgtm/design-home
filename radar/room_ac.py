"""Collect dated air-conditioner news and separately labelled model references."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import combinations
import re
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET

from sources import dated
from web import clean, get, normalized

WALL = "空调挂机"
FLOOR = "空调柜机"
TYPES = (WALL, FLOOR)
NEWS = {
    "中国家用空调资讯": ("国内", "zh-CN", "CN", "zh-Hans", '空调 (挂机 OR 柜机 OR 壁挂式 OR 立柜式)'),
    "海外家用空调资讯": ("海外", "en-US", "US", "en", '("wall mounted" OR "floor standing" OR "high wall") "air conditioner"'),
    "印度家用空调资讯": ("海外", "en-IN", "IN", "en-IN", '("tower AC" OR "floor standing AC" OR "wall mounted AC" OR "hi-wall AC")'),
    "日本家用空调资讯": ("海外", "ja", "JP", "ja", 'エアコン (壁掛形 OR 壁掛け)'),
    "中国空调柜机资讯": ("国内", "zh-CN", "CN", "zh-Hans", '空调 (柜机 OR 立柜式 OR 柜式) (新品 OR 发布 OR 上市 OR 评测)'),
}
CATALOGS = {
    "海尔中国": ("国内", "https://www.haier.com/air_conditioners/"),
    "海尔印度": ("海外", "https://www.haier.com/in/air-conditioners/"),
    "三菱电机澳大利亚": ("海外", "https://www.mitsubishielectric.com.au/products/residential/air-conditioners/"),
}
AC = re.compile(r"空调|空調|air[ -]?condition|mini[ -]?split|\bACs?\b|エアコン|에어컨|KFR?D?[-–]\d", re.I)
MODELS = re.compile(r"KFR?D?[-–]\d+[A-Z]*(GW|LW)", re.I)
HIGH = re.compile(r"挂机|挂壁|壁挂|壁掛|wall[ -]?(?:mount|hung)|hi(?:gh)?[ -]?wall|벽걸이", re.I)
TOWER = re.compile(r"柜机|柜式|立柜|(?<!独)立式空调|空调立式|落地式空调|floor[ -]?stand|tower (?:air|AC)|스탠드형?\s*에어컨", re.I)
SKIP = re.compile(r"floor console|portable|window (?:unit|air conditioner)|ceiling cassette|移动空调|空调扇|挂机游戏|"
                  r"바람가림막|커버|风挡|挡风板|空调罩|防尘罩|空调清洗|导风板配件|FAQ|神机|排行榜|十大品牌|二手|优惠券|低至|到手价|补贴后|促销|清洗服务|best .+ deals|discount|rental", re.I)


def kind(title, summary=""):
    if SKIP.search(title):
        return None
    for text in (title, title + " " + summary):
        if not AC.search(text) and not re.search(r"空气机(?:挂机|柜机)", text):
            continue
        models = set(m.upper() for m in MODELS.findall(text))
        if len(models) == 1:
            return WALL if "GW" in models else FLOOR
        wall, floor = HIGH.search(text), TOWER.search(text)
        if bool(wall) != bool(floor):
            return WALL if wall else FLOOR


def news(name, now):
    region, lang, country, edition, query = NEWS[name]
    url = ("https://news.google.com/rss/search?q=" + quote(query + " when:30d")
           + f"&hl={lang}&gl={country}&ceid={country}:{edition}")
    feed = ET.fromstring(get(url))
    if feed.tag != "rss":
        raise ValueError("not RSS")
    rows = []
    for node in feed.findall("./channel/item"):
        title = clean(node.findtext("title") or "")
        source = clean(node.findtext("source") or name)
        title = title.removesuffix(" - " + source)
        stamp = dated(node.findtext("pubDate") or "", now, 30)
        link = normalized(node.findtext("link"))
        tag = kind(title)
        if tag and stamp and link:
            rows.append(dict(source=source, channel="大暖通", title=title, url=link, date=stamp,
                             region=region, topic=tag, summary="", origin="新闻"))
    return rows[:20]


def product_title(label):
    return re.split(r"\s*(?:₹|Add to Compare\b|Buy Now\b)", label, flags=re.I)[0].strip()


def catalog(name, now):
    region, url = CATALOGS[name]
    soup = BeautifulSoup(get(url), "html.parser", from_encoding="utf-8")
    rows = {}
    checked = set()
    for node in soup.select("a[href]"):
        link = normalized(urljoin(url, node["href"]))
        if not link or urlsplit(link).hostname != urlsplit(url).hostname:
            continue
        path = urlsplit(link).path
        label = clean(node.get_text(" ", strip=True) or node.get("title") or "")
        if name == "海尔中国":
            if not re.fullmatch(r"/air_conditioners/\d+_\d+\.shtml", path):
                continue
            if link in checked or len(checked) >= 6:
                continue
            checked.add(link)
            if not kind(label):
                # Product details, unlike category filters, identify the actual indoor unit.
                page = BeautifulSoup(get(link), "html.parser", from_encoding="utf-8")
                label = clean(page.title.get_text()) if page.title else ""
                label = label.split("介绍价格")[0]
        elif name == "三菱电机澳大利亚":
            # MSZ is a wall-mounted indoor unit. Exclude MFZ low floor consoles.
            if not path.startswith("/product/msz-") or not label.startswith("MSZ-"):
                continue
            label = "三菱电机壁挂式空调 " + label
        elif not (path.startswith("/in/air-conditioners/") and path.endswith(".shtml")):
            continue
        label = product_title(label)
        tag = kind(label)
        if tag and 8 < len(label) <= 220:
            rows[link] = dict(title=label, url=link, region=region, topic=tag, date=now.isoformat(),
                              channel="大暖通", source=name, summary="", origin="官网机型")
        if len(rows) == 20:
            break
    return list(rows.values())


def fetch(name, now):
    return news(name, now) if name in NEWS else catalog(name, now)


def select(candidates, selected, seen, keys, slots):
    """Compare pairs together, so a newer item cannot block a complementary pair."""
    if slots <= 0:
        return []
    available = [r for r in candidates if not any(k in seen for k in keys(r))]

    def priority(group):
        batch = selected + list(group)
        markets = {r.get("region") for r in batch} & {"国内", "海外"}
        return (len(markets), len({r["topic"] for r in batch}),
                sum(r.get("origin") != "官网机型" for r in group),
                len({r["source"] for r in batch}),
                sorted((r["date"] for r in group if r.get("origin") != "官网机型"), reverse=True))

    for size in range(min(slots, len(available)), 0, -1):
        options = (group for group in combinations(available, size)
                   if size == 1 or set(keys(group[0])).isdisjoint(keys(group[1])))
        best = max(options, key=priority, default=None)
        if best:
            return sorted(best, key=lambda r: r.get("region") != "国内")
    return []


def design_test(row):
    title = row["title"]
    if row["topic"] == WALL and re.search("自清洁|清洗|自己洗|self.clean", title, re.I):
        return "从用户视角走一遍清洁流程。哪些位置仍需手动拆洗，面板能否单手打开并可靠复位？"
    if re.search("人感|感知|感应|sensor", title, re.I):
        return "在客餐厅交界处模拟多人走动，检查传感器遮挡、导风响应延迟及手动接管的可见性。"
    if row["topic"] == WALL:
        return "在靠近吊顶的安装位置，实测前盖开启净空和滤网抽取路径，再检查床头位置是否被冷风直吹。"
    return "把柜机放在客厅墙角，比较进风净距、底座占地和防倾倒固定点，检查远端送风与近端直吹。"


if __name__ == "__main__":
    def check(name):
        try:
            rows = fetch(name, datetime.now(timezone(timedelta(hours=8))))
            sample = " / ".join(x["title"][:75] for x in rows[:4])
            print(f"::notice::{name} {len(rows)} " + sample.replace("%", "%25"))
        except Exception as error:
            print(f"::warning::{name}", type(error).__name__)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(check, [*NEWS, *CATALOGS]))
