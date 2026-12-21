"""Ephemeral article research. Retain links and short evidence, never page or image bytes."""
import gc
import re
from functools import lru_cache
from io import BytesIO
from urllib.parse import quote, urljoin
from urllib.error import HTTPError

from bs4 import BeautifulSoup
from PIL import Image

from web import get, valid

MODEL = "HuggingFaceTB/SmolVLM-256M-Instruct"
SPEC = re.compile(
    r"\d\s?(?:mm|cm|kg|g|mAh|Wh|W|Hz|MPa|nm|inch(?:es)?|hours?)\b|\d\s?[%℃°]"
    r"|\b(?:alumin[i]?um|carbon fiber|steel|silicone|resin|polymer|ceramic|recycled|"
    r"hinge|magnet\w*|modular|injection mold\w*|3d[ -]print\w*|sensor\w*|titanium|"
    r"bamboo|polycarbonate|anodized|machined|foldable)\b"
    r"|材料|素材|再生|合金|铝|アルミ|加工|成形|注塑|磁吸|传感器|センサー|毫米|重量",
    re.I,
)


def article(data, base):
    soup = BeautifulSoup(data, "html.parser", from_encoding="utf-8")
    for node in soup.select("script, style, nav, footer, aside, form, noscript, .related, .comments, .share"):
        node.decompose()
    body = (soup.select_one('[itemprop="articleBody"], .entry-content, .article-body, .post-content')
            or soup.article or soup.main or soup.body or soup)
    paragraphs = [" ".join(p.get_text(" ", strip=True).split()) for p in body.select("p, li, tr")]
    text = "\n".join(dict.fromkeys(p for p in paragraphs if p))

    candidates = [n.get("content") for n in soup.select(
        'meta[property="og:image"], meta[property="og:image:secure_url"], meta[name="twitter:image"]')]
    for tag in body.select("img"):
        candidates.extend(tag.get(k) for k in ("data-lazy-src", "data-src", "src"))
    images = []
    for src in candidates:
        if not src or src.startswith("data:") or re.search(r"\b(?:logo|avatar|icon|pixel|banner)\b", src, re.I):
            continue
        try:
            url = urljoin(base, src.strip())
        except ValueError:
            continue
        if url not in images and valid(url):
            images.append(url)
            if len(images) == 3:
                break
    return text, images


def evidence(text):
    """Prefer complete, short sentences with concrete measurements or processes."""
    sentences = re.split(r"(?<=[.?!])\s+|(?<=[。！？])|\n+", text)
    quotes = {}
    for sentence in sentences:
        sentence = sentence.strip()
        hits = list(SPEC.finditer(sentence))
        if not hits:
            continue
        # A mid-sentence excerpt remains an exact substring of the extracted text.
        start = max(0, min(hits[0].start() - 50, len(sentence) - 125))
        quotes[sentence[start:start + 125]] = len(hits)
    return sorted(quotes, key=quotes.get, reverse=True)[:2]


@lru_cache(maxsize=1)
def _load():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    processor = AutoProcessor.from_pretrained(MODEL)
    model = AutoModelForImageTextToText.from_pretrained(
        MODEL, use_safetensors=True, dtype=torch.float32, attn_implementation="eager",
    )
    return processor, model.eval()


def release():
    _load.cache_clear()
    gc.collect()


def appearance(caption):
    """Retain visible attributes only. SmolVLM may misidentify objects and materials."""
    attributes = {
        "black": "黑色", "white": "白色", "silver": "银色", "gold": "金色", "red": "红色",
        "green": "绿色", "yellow": "黄色", "blue": "蓝色", "gray": "灰色", "grey": "灰色",
        "brown": "棕色", "orange": "橙色", "pink": "粉色", "purple": "紫色",
        "rectangular": "矩形", "circular": "圆形", "oval": "椭圆形", "cylindrical": "圆柱形",
        "curved": "弧线", "rounded": "圆角", "transparent": "透明", "striped": "条纹",
    }
    tags = dict.fromkeys(attributes[w] for w in re.findall(r"[a-z]+", caption.lower()) if w in attributes)
    return "、".join(tags)


def describe(image):
    import torch
    processor, model = _load()
    messages = [{"role": "user", "content": [
        {"type": "image"},
        {"type": "text", "text": "List the visible colors and basic geometric shapes in this image. Only use English color and shape words."},
    ]}]
    prompt = processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    inputs = processor(text=prompt, images=[image], return_tensors="pt")
    with torch.inference_mode():
        output = model.generate(**inputs, do_sample=False, max_new_tokens=60)
    caption = processor.batch_decode(output[:, inputs.input_ids.shape[1]:], skip_special_tokens=True)[0]
    return appearance(caption)


def _failure(error):
    return f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__


def enrich(item):
    """Keep partial evidence on paywalls, invalid lead pictures, or missing model weights."""
    text, images, visual, image_url = "", [], "", ""
    status = []
    try:
        text, images = article(get(item["url"]), item["url"])
        status.append("已提取正文" if text else "无可读正文")
    except Exception as error:
        status.append("正文失败 " + _failure(error))
    fallback = item.get("image")
    if fallback and fallback not in images and valid(fallback):
        images.append(fallback)

    reason = "无配图"
    for url in images:
        try:
            with Image.open(BytesIO(get(url, limit=6_000_000)), formats=["JPEG", "PNG", "WEBP", "AVIF"]) as raw:
                if min(raw.size) < 160 or raw.width * raw.height > 20_000_000:
                    reason = "配图尺寸不合适"
                    continue
                raw.thumbnail((768, 768))
                picture = raw.convert("RGB")
        except Exception as error:
            reason = "配图失败 " + _failure(error)
            continue
        image_url = quote(url, safe=":/?&=%+")
        try:
            visual = describe(picture)
            reason = "图像分析完成" if visual else "无图像解读"
        except Exception as error:
            reason = "图像模型失败 " + _failure(error)
        break
    status.append(reason)
    if "失败" in "".join(status):
        print("::warning::" + " · ".join(status))
    return dict(text=text, image=image_url, tech=evidence(text), visual=visual, status=" · ".join(status))
