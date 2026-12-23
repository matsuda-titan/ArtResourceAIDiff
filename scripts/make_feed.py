"""data.json と前回の状態を比べ、追加・削除・料金変更を feed.xml に追記する。"""
import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime

SITE = "https://matsuda-titan.github.io/ArtResourceAIDiff/"
DATA, STATE, FEED = "data.json", "feed-state.json", "feed.xml"
MAX_ITEMS = 50


def load_models():
    with open(DATA, encoding="utf-8") as f:
        return {f"{m['cat']} / {m['name']}": m.get("cost", "") for m in json.load(f)}


def label(key):
    return key.replace(" / ", ": ", 1)


def diff(old, new):
    # 通知はカテゴリーとモデル名だけ。料金は比較ページで見る
    lines = [label(k) for k in new if k not in old]
    lines += [f"削除 {label(k)}" for k in old if k not in new]
    lines += [f"料金変更 {label(k)}"
              for k in new if k in old and old[k] != new[k]]
    return lines


def old_items():
    if not os.path.exists(FEED):
        return []
    return ET.parse(FEED).getroot().findall("./channel/item")


def make_item(title, body, now):
    item = ET.Element("item")
    ET.SubElement(item, "title").text = title
    guid = now.strftime("%Y%m%dT%H%M%S%fZ")
    # リンクで既読を判定するリーダー向けに、項目ごとに違うURLにする
    ET.SubElement(item, "link").text = f"{SITE}?u={guid}"
    ET.SubElement(item, "description").text = body
    ET.SubElement(item, "pubDate").text = format_datetime(now)
    ET.SubElement(item, "guid", isPermaLink="false").text = guid
    return item


def write_feed(items):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "生成AIモデルくらべ 更新情報"
    ET.SubElement(channel, "link").text = SITE
    ET.SubElement(channel, "description").text = "モデルの追加・削除・料金変更"
    ET.SubElement(channel, "language").text = "ja"
    channel.extend(items[:MAX_ITEMS])
    ET.indent(rss)
    ET.ElementTree(rss).write(FEED, encoding="utf-8", xml_declaration=True)


def main():
    new = load_models()
    now = datetime.now(timezone.utc)
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            lines = diff(json.load(f), new)
        if not lines:
            print("変更なし")
            return
        title = lines[0] if len(lines) == 1 else f"{len(lines)}件の更新"
        body = " ／ ".join(lines)
    else:
        title, body = "更新フィードを開始しました", f"現在 {len(new)} モデルを掲載しています。"
    write_feed([make_item(title, body, now)] + old_items())
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
    print(title, body, sep="\n")


if __name__ == "__main__":
    main()
