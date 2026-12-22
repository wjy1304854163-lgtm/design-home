"""Collect dated air-conditioner news and separately labelled model references."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
    "韩国家用空调资讯": ("海外", "ko", "KR", "ko", '("스탠드 에어컨" OR "벽걸이 에어컨")'),
}
CATALOGS = {
    "海尔中国": ("国内", "https://www.haier.com/air_conditioners/"),
    "海尔巴基斯坦": ("海外", "https://www.haier.com/pk/air-conditioners/"),
    "海尔印度": ("海外", "https://www.haier.com/in/air-conditioners/"),
    "大金日本": ("海外", "https://www.ac.daikin.co.jp/roomaircon/"),
    "大金印度": ("海外", "https://www.daikinindia.com/products-services/air-conditioners/split-hi-wall"),
    "格力巴基斯坦": ("海外", "https://gree.com.pk/product-category/air-conditioners/floor-standing/"),
    "LG 韩国": ("海外", "https://www.lge.co.kr/air-conditioners"),
}
AC = re.compile(r"空调|空調|air[ -]?condition|mini[ -]?split|\bACs?\b|エアコン|에어컨|KFR?D?[-–]\d", re.I)
MODELS = re.compile(r"KFR?D?[-–]\d+[A-Z]*(GW|LW)", re.I)
HIGH = re.compile(r"挂机|挂壁|壁挂|壁掛|wall[ -]?(?:mount|hung)|hi(?:gh)?[ -]?wall|벽걸이", re.I)
TOWER = re.compile(r"柜机|柜式|立柜|立式空调|空调立式|落地式空调|floor[ -]?stand|tower (?:air|AC)|스탠드형?\s*에어컨", re.I)
SKIP = re.compile(r"portable|window (?:unit|air conditioner)|ceiling cassette|移动空调|空调扇|挂机游戏|"
                  r"二手|优惠券|低至|到手价|补贴后|促销|清洗服务|best .+ deals|discount|rental", re.I)


def kind(title, summary=""):
    if SKIP.search(title):
        return None
    for text in (title, title + " " + summary):
        if not AC.search(text):
            continue
        model = MODELS.search(text)
        if model:
            return WALL if model[1].upper() == "GW" else FLOOR
        wall, floor = HIGH.search(text), TOWER.search(text)
        if bool(wall) != bool(floor):
            return WALL if wall else FLOOR


def news(name, now):
    region, lang, country, edition, query = NEWS[name]
    url = ("https://news.google.com/rss/search?q=" + quote(query + " when:7d")
           + f"&hl={lang}&gl={country}&ceid={country}:{edition}")
    feed = ET.fromstring(get(url))
    if feed.tag != "rss":
        raise ValueError("not RSS")
    rows = []
    for node in feed.findall("./channel/item"):
        title = clean(node.findtext("title") or "")
        source = clean(node.findtext("source") or name)
        title = title.removesuffix(" - " + source)
        stamp = dated(node.findtext("pubDate") or "", now, 7)
        link = normalized(node.findtext("link"))
        tag = kind(title)
        if tag and stamp and link:
            rows.append(dict(source=source, channel="大暖通", title=title, url=link, date=stamp,
                             region=region, topic=tag, summary="", origin="新闻"))
    return rows[:20]


def catalog(name, now, diagnostic=False):
    region, url = CATALOGS[name]
    soup = BeautifulSoup(get(url), "html.parser", from_encoding="utf-8")
    rows = {}
    samples = []
    for node in soup.select("a[href]"):
        link = normalized(urljoin(url, node["href"]))
        if not link or link == url or urlsplit(link).hostname != urlsplit(url).hostname:
            continue
        img = node.find("img")
        label = clean(node.get_text(" ", strip=True) or node.get("title") or
                      (img.get("alt", "") if img else ""))
        if diagnostic and len(samples)<5 and (AC.search(label) or re.search("air[-_]?con|KFR|HSU-|HSU_|HSU |roomaircon", link+label, re.I)):
            samples.append(label[:65] + " " + urlsplit(link).path[-60:])
        tag = kind(label)
        if tag and 8 < len(label) <= 220 and re.search(r"\d", label):
            rows[link] = dict(title=label, url=link, region=region, topic=tag, date=now.isoformat(),
                              channel="大暖通", source=name, summary="", origin="官网机型")
    if diagnostic:
        notice(name + " " + " / ".join(samples))
    return list(rows.values())


def notice(message):
    print("::notice::" + " ".join(message.split()).replace("%", "%25")[:650])


def collect(now, diagnostic=False):
    def load(name):
        try:
            rows = news(name, now) if name in NEWS else catalog(name, now, diagnostic)
            if diagnostic:
                notice(f"{name} {len(rows)} " + " / ".join(x["title"][:75] for x in rows[:3]))
            return rows, f"成功 {len(rows)} 条"
        except Exception as e:
            reason = getattr(e, "code", type(e).__name__)
            print(f"::warning::{name} {reason}")
            return [], f"失败 {reason}"
    names = list(NEWS) + list(CATALOGS)
    items, status = [], {}
    with ThreadPoolExecutor(6) as pool:
        for name, (rows, outcome) in zip(names, pool.map(load, names)):
            items.extend(rows)
            status[name] = outcome
    return items, status


if __name__ == "__main__":
    collect(datetime.now(timezone(timedelta(hours=8))), diagnostic=True)
