"""表の書き出し(xlsx)から、公開ページのデータを作る。

python3 scripts/build_site.py 表.xlsx [--allow-hayami-change] [--odai お題.md]
出力: hayami.json(早見表) models.json(詳細版) data.json(RSSの比較用) odai.json(お題の全文、--odai のときだけ)
早見表の顔ぶれか順番が前回と変わるときは、--allow-hayami-change がなければ何も書かずに止まる。
"""
import argparse
import json
import os
import re
import warnings

import openpyxl

CATS = ["画像", "3D", "動画", "読み上げ", "音楽", "効果音"]
# ページに書き出さない列
HIDE = {"画面で使える", "早見表に載せる", "お題を試した方法", "別名・アプリでの呼び名", "お題の進み具合",
        "お題の評価", "おすすめの理由", "早見表の順番", "早見表での名前", "早見表の特徴", "早見表のコスト", "始めるボタン"}


def read(path):
    warnings.simplefilter("ignore")
    wb = openpyxl.load_workbook(path, data_only=True)
    price = {r[0]: (r[15], r[16]) for r in wb["採点"].iter_rows(min_row=5, max_col=17, values_only=True) if r[0]}
    ws = wb["詳細版"]
    head = [c.value for c in ws[1]]
    hayami, models, ids = [], [], set()
    for r in ws.iter_rows(min_row=3):
        cell = {k: c for k, c in zip(head, r) if k}
        d = {k: c.value.strftime("%Y-%m-%d") if hasattr(c.value, "strftime") else c.value for k, c in cell.items()}
        n = d["モデル名"]
        if not n:
            continue
        i = "m-" + re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")
        assert i not in ids, f"モデル名の重複: {n}"
        ids.add(i)
        assert d["ジャンル"] in CATS, f"ジャンルが不明: {n}"
        m = re.match(r"([★☆]*|—) ?(\d+)点(（暫定）)?", d["おすすめ度"] or "")
        assert m, f"おすすめ度が出ていない(採点シートに行があるか): {n} {d['おすすめ度']}"
        o = {k: v for k, v in d.items() if k not in HIDE and v not in (None, "")}
        o.update(id=i, stars=m[1].count("★"), pts=int(m[2]), prov=bool(m[3]))
        o["内訳"] = d["おすすめの理由"]
        o["usd"], o["unit"] = price[n]
        if d["画面で使える"] != "○":
            dev = d["APIの有無"] == "APIのみ" or "コマンド" in (d["どこで使う"] or "")
            o["tag"] = "開発者向け" if dev else "画面で使えるか確認中"
        models.append(o)
        if d["早見表に載せる"] == "○":
            b, a = cell["始めるボタン"], d["APIの有無"]
            e = dict(id=i, ord=d["早見表の順番"], cat=d["ジャンル"], kubun=d["区分"], model=n,
                     name=d["早見表での名前"] or n, vendor=d["提供元"], feat=d["早見表の特徴"],
                     cost=d["早見表のコスト"], how=d["始め方"], btn=b.value, url=b.hyperlink and b.hyperlink.target,
                     api={"なし": "×", "両方": "○", "APIのみ": "○"}.get(a, "未確認"))
            assert all(e.values()), f"早見表の項目が空: {n} {[k for k in e if not e[k]]}"
            hayami.append(e)
    hayami.sort(key=lambda e: (CATS.index(e["cat"]), e["ord"]))
    for c in CATS:
        k = sum(e["cat"] == c for e in hayami)
        assert 1 <= k <= 5, f"早見表の{c}が{k}件(1〜5件にする)"
    return hayami, models


def feed_rows(models):
    """RSSの比較用。ジャンルの分け方と料金の書き方は、これまでのフィードに合わせる"""
    out = []
    for m in models:
        cost = m.get("APIの料金")
        if not cost or cost == "なし":
            cost = m.get("アプリの月額") or "未公表"
        cat = "音楽・効果音" if m["ジャンル"] in ("音楽", "効果音") else m["ジャンル"]
        out.append(dict(cat=cat, name=m["モデル名"], cost=cost))
    return out


def odai(path):
    out = {}
    s = open(path, encoding="utf-8").read().replace("&#91;", "[")
    s = re.sub(r"\\([\[\]\\()~*_.-])", r"\1", s)
    for t, body in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", s, re.M | re.S):
        m = re.match(r"(3D|読み上げ|音楽|効果音)お題(\d) (.+?)（現行", t)
        if not m:
            continue
        secs = []
        for line in filter(None, (x.strip() for x in body.split("\n"))):
            h = re.match(r"\*\*(.+?)\*\*\s*(.*)$", line)
            if h:
                secs.append([h[1].rstrip(":："), [h[2]] if h[2] else []])
            else:
                secs[-1][1].append(line)
        out[m[1] + m[2]] = dict(name=m[3], secs=[[a, "\n".join(b)] for a, b in secs])
    assert len(out) == 12, sorted(out)
    return out


def dump(name, rows):
    with open(name, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n]\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("xlsx")
    p.add_argument("--allow-hayami-change", action="store_true")
    p.add_argument("--odai")
    a = p.parse_args()
    hayami, models = read(a.xlsx)
    if os.path.exists("hayami.json"):
        old = [e["id"] for e in json.load(open("hayami.json", encoding="utf-8"))]
        new = [e["id"] for e in hayami]
        if old != new and not a.allow_hayami_change:
            raise SystemExit(f"早見表が変わるので止めました。入る: {sorted(set(new) - set(old))} 外れる: {sorted(set(old) - set(new))}")
    if os.path.exists("models.json"):
        gone = {e["id"] for e in json.load(open("models.json", encoding="utf-8"))} - {m["id"] for m in models}
        if gone:
            print("注意: 詳細版から消えるモデル", sorted(gone))
    dump("hayami.json", hayami)
    dump("models.json", models)
    dump("data.json", feed_rows(models))
    if a.odai:
        json.dump(odai(a.odai), open("odai.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"早見表 {len(hayami)}件 / 詳細版 {len(models)}件")


if __name__ == "__main__":
    main()
