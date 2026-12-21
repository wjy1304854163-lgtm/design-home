"""Opt-in Feishu notification. Scheduled workflow calls only after publishing."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener

from web import NoRedirect


def deliver(url, repo, day, items):
    if not re.fullmatch(r"https://open\.feishu\.cn/open-apis/bot/v2/hook/[A-Za-z0-9-]+", url):
        raise ValueError("请配置有效的飞书自定义机器人 Webhook")
    focus = [r for r in items if r["important"]]
    lines = [f"工业设计日报 · {day}", f"归档 {len(items)} 条，重点研究 {len(focus)} 条。"]
    for row in focus:
        lines.append(f'{row["category"]} · {row["score"]} 分 · {row["title"][:90]}')
    lines.append(f"https://github.com/{repo}/blob/main/space/radar/{day}.md")
    body = {"msg_type": "text", "content": {"text": "\n".join(lines)}}
    req = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect).open(req, timeout=12) as response:
            result = json.load(response)
            if result.get("code", result.get("StatusCode")) != 0:
                raise ValueError("rejected")
    except Exception:
        raise RuntimeError("日报已发布，但飞书投递失败，请检查机器人配置。") from None


if __name__ == "__main__":
    day = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    records = json.loads(Path(f"space/radar/archive/{day}.json").read_text())
    if records:
        deliver(os.environ["FEISHU_WEBHOOK"], os.environ["GITHUB_REPOSITORY"], day, records)
