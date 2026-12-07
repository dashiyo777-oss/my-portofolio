#!/usr/bin/env python3
"""note「アクセス状況」CSV（ブックマークレットで保存）を集計し、週次レポートを作る。

使い方:
  python3 Note/07_運用ログ/tools/analyze_note_stats.py <CSVファイル> [--date YYYY-MM-DD]
  python3 Note/07_運用ログ/tools/analyze_note_stats.py --text <コピーした文字のファイル> [--date YYYY-MM-DD]

出力:
  Note/07_運用ログ/アクセス集計/raw/<日付>_note_stats.csv   （元データの控え）
  Note/07_運用ログ/アクセス集計/<日付>_週次レポート.md       （レポート）

考え方:
  - 1回の「全期間（all）」の累計PVを、毎週金曜に記録する。
  - よいニュース便は、リポジトリ内の原稿（レター・無料回）のタイトルと日付から公開日を推定し、
    「公開8〜14日後の累計PV」と「当たり率（PV10以上）」を出す。
  - 分野はタイトルの見出し（【世界のよいニュース便】【統覧デイリー】官報 など）で分ける。
"""
import argparse
import csv
import datetime as dt
import glob
import os
import re
import statistics
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT_DIR = os.path.join(ROOT, "Note", "07_運用ログ", "アクセス集計")
GN_PREFIX = "【世界のよいニュース便】"
HIT = 10  # 当たりの基準（PV10以上）

TITLE_KEYS = ["name", "title", "note_name", "タイトル"]
PV_KEYS = ["read_count", "pv", "readCount", "view_count", "ビュー", "PV"]
LIKE_KEYS = ["like_count", "likeCount", "スキ"]
COMMENT_KEYS = ["comment_count", "commentCount", "コメント"]
DATE_KEYS = ["publish_at", "published_at", "publishAt", "created_at", "createdAt"]


def norm(s):
    return re.sub(r"[\s　]", "", s or "")


def pick(row, keys):
    for k in keys:
        if k in row and str(row[k]).strip() != "":
            return row[k]
    return None


def to_int(v):
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return None


def category(title):
    t = title or ""
    if GN_PREFIX in t or "世界のよいニュース便" in t:
        return "よいニュース便"
    if "統覧デイリー" in t:
        return "統覧デイリー"
    if "官報" in t:
        return "官報"
    return "独自調査・その他"


def title_type(title):
    body = (title or "").replace(GN_PREFIX, "").strip()
    if re.search(r"[？?]\s*$", body):
        return "疑問形"
    if re.match(r"^[0-9０-９]", body):
        return "数字先頭型"
    return "その他"


def load_goodnews_map():
    """原稿ファイルから {正規化タイトル: (公開日, 無料回か)} を作る。"""
    m = {}
    pats = [
        (os.path.join(ROOT, "Note", "04_レター_無料部分", "*.md"), False),
        (os.path.join(ROOT, "Note", "03_記事_有料部分", "*_free.md"), True),
    ]
    for pat, is_free in pats:
        for path in glob.glob(pat):
            base = os.path.basename(path)
            mm = re.match(r"(\d{4}-\d{2}-\d{2})", base)
            if not mm:
                continue
            d = dt.date.fromisoformat(mm.group(1))
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f.read().split("\n")[:12]:
                        if line.startswith(GN_PREFIX):
                            key = norm(line)
                            if key not in m or d < m[key][0]:
                                m[key] = (d, is_free or (key in m and m[key][1]))
                            elif is_free:
                                m[key] = (m[key][0], True)
                            break
            except OSError:
                pass
    return m


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_text(path):
    """画面から全選択コピーした文字の簡易読み取り（タイトル行の次に数字が並ぶ想定）。"""
    rows = []
    lines = [l.strip() for l in open(path, encoding="utf-8").read().split("\n") if l.strip()]
    i = 0
    while i < len(lines):
        if not re.fullmatch(r"[0-9,]+", lines[i]) and i + 1 < len(lines) and re.fullmatch(r"[0-9,]+", lines[i + 1]):
            nums = []
            j = i + 1
            while j < len(lines) and re.fullmatch(r"[0-9,]+", lines[j]) and len(nums) < 3:
                nums.append(lines[j])
                j += 1
            r = {"name": lines[i], "read_count": nums[0]}
            if len(nums) > 1:
                r["comment_count"] = nums[1]
            if len(nums) > 2:
                r["like_count"] = nums[2]
            rows.append(r)
            i = j
        else:
            i += 1
    return rows


def stats_line(vals):
    if not vals:
        return "0本", "-", "-", "-"
    hits = sum(1 for v in vals if v >= HIT)
    return (f"{len(vals)}本", f"{statistics.median(vals):g}", f"{sum(vals)/len(vals):.1f}",
            f"{hits}/{len(vals)}（{hits/len(vals)*100:.0f}％）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--text", action="store_true", help="コピーした文字を読む")
    ap.add_argument("--date", default=None, help="集計日（既定は日本時間の今日）")
    a = ap.parse_args()

    today = dt.date.fromisoformat(a.date) if a.date else (dt.datetime.utcnow() + dt.timedelta(hours=9)).date()
    rows = read_text(a.src) if a.text else read_csv(a.src)
    if not rows:
        sys.exit("データが0件でした。")

    gmap = load_goodnews_map()
    recs = []
    for r in rows:
        title = pick(r, TITLE_KEYS) or ""
        pv = to_int(pick(r, PV_KEYS))
        if pv is None:
            continue
        rec = {
            "title": title,
            "pv": pv,
            "like": to_int(pick(r, LIKE_KEYS)),
            "cat": category(title),
            "ttype": title_type(title),
            "date": None,
            "free": None,
        }
        dv = pick(r, DATE_KEYS)
        if dv:
            try:
                rec["date"] = dt.date.fromisoformat(str(dv)[:10])
            except ValueError:
                pass
        if rec["cat"] == "よいニュース便":
            g = gmap.get(norm(title))
            if g:
                rec["date"] = rec["date"] or g[0]
                rec["free"] = g[1]
        if rec["date"]:
            rec["age"] = (today - rec["date"]).days
        else:
            rec["age"] = None
        recs.append(rec)

    os.makedirs(os.path.join(OUT_DIR, "raw"), exist_ok=True)
    raw_out = os.path.join(OUT_DIR, "raw", f"{today}_note_stats{'.txt' if a.text else '.csv'}")
    with open(a.src, "rb") as fi, open(raw_out, "wb") as fo:
        fo.write(fi.read())

    L = []
    L.append(f"# 週次アクセス集計（{today}）\n")
    L.append(f"- 元データ：`{os.path.relpath(raw_out, ROOT)}`（{len(recs)}本）")
    L.append(f"- 当たり＝累計PV{HIT}以上。PVは集計日時点の累計（のべ）。")
    L.append("- よいニュース便の公開日は原稿ファイルの日付から推定（実際の公開日と1日ずれることがあります）。\n")

    L.append("## 1. 分野別（全期間の累計PV）\n")
    L.append("| 分野 | 本数 | 中央値PV | 平均PV | 当たり率 |")
    L.append("|---|---|---|---|---|")
    for c in ["よいニュース便", "統覧デイリー", "官報", "独自調査・その他"]:
        s = stats_line([x["pv"] for x in recs if x["cat"] == c])
        L.append(f"| {c} | {' | '.join(s)} |")

    coh = [x for x in recs if x["cat"] == "よいニュース便" and x["age"] is not None and 8 <= x["age"] <= 14]
    L.append("\n## 2. よいニュース便：公開8〜14日後の累計PV（今週の判定対象）\n")
    if coh:
        L.append("| 公開日 | タイトル | 無料/有料 | タイトル型 | PV | スキ |")
        L.append("|---|---|---|---|---|---|")
        for x in sorted(coh, key=lambda z: z["date"]):
            fr = "🆓無料" if x["free"] else "有料"
            L.append(f"| {x['date']} | {x['title'].replace(GN_PREFIX,'')} | {fr} | {x['ttype']} | {x['pv']} | {x['like'] if x['like'] is not None else '-'} |")
        s = stats_line([x["pv"] for x in coh])
        L.append(f"\n- 本数 {s[0]}／中央値PV {s[1]}／平均PV {s[2]}／当たり率 {s[3]}")
    else:
        L.append("- 該当なし（公開日が推定できた記事がありませんでした）")

    gn_dated = [x for x in recs if x["cat"] == "よいニュース便" and x["age"] is not None and x["age"] >= 8]
    L.append("\n## 3. よいニュース便：無料回と有料回（公開8日以上）\n")
    L.append("| 区分 | 本数 | 中央値PV | 平均PV | 当たり率 |")
    L.append("|---|---|---|---|---|")
    for lab, f in [("🆓無料回", True), ("有料回", False)]:
        s = stats_line([x["pv"] for x in gn_dated if x["free"] is f])
        L.append(f"| {lab} | {' | '.join(s)} |")

    L.append("\n## 4. タイトル型（全分野・全期間）\n")
    L.append("| 型 | 本数 | 中央値PV | 平均PV | 当たり率 |")
    L.append("|---|---|---|---|---|")
    for t in ["数字先頭型", "疑問形", "その他"]:
        s = stats_line([x["pv"] for x in recs if x["ttype"] == t])
        L.append(f"| {t} | {' | '.join(s)} |")
    L.append("\n※タイトル比較週（12/5〜12/11）の記事は、公開8〜14日後になる12/18・12/25の集計で判定します。")

    L.append("\n## 5. PV上位10本\n")
    L.append("| 順位 | 分野 | タイトル | PV |")
    L.append("|---|---|---|---|")
    for i, x in enumerate(sorted(recs, key=lambda z: -z["pv"])[:10], 1):
        L.append(f"| {i} | {x['cat']} | {x['title']} | {x['pv']} |")

    unmatched = [x for x in recs if x["cat"] == "よいニュース便" and x["date"] is None]
    if unmatched:
        L.append(f"\n※公開日を推定できなかったよいニュース便：{len(unmatched)}本（古い記事や、公開時にタイトルを変えた記事）")

    L.append("\n## 6. 気づきと来週やること\n")
    L.append("- （集計後に記入）")

    rep = os.path.join(OUT_DIR, f"{today}_週次レポート.md")
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(rep)


if __name__ == "__main__":
    main()
