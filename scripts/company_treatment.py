#!/usr/bin/env python3
"""Look up a company's treatment-side public data (実残業・有休取得率・平均勤続年数・平均年収).

求人票から読めない「稼働」を、企業単位の公的データで先に引くためのツール
（find-opportunities の treatment 層の抽出、vet-opportunity の稼働確認）。
値には必ず出典（データセット名・URL・ファイル日付・集計時点）を付けて返す。

Sources (2026-11 に取得可否を確認。詳細は .claude/skills/find-opportunities/SKILL.md):
- shokuba   : しょくばらぼ（厚労省 職場情報総合サイト）CSV 一括ダウンロード。
              https://shokuba.mhlw.go.jp/shokuba/utilize/download010?lang=JA （ZIP・Shift_JIS・約50MB）
              月平均所定外労働時間・平均残業時間・有休取得率・正社員の平均継続勤務年数・平均年齢・
              定年／継続雇用上限・再雇用の実績。
- positivedb: 女性の活躍推進企業データベース オープンデータ（全企業）。
              https://positive-ryouritsu.mhlw.go.jp/positivedb/opendata/download_nb.html?w=99
              （ZIP・UTF-8・約11MB）平均残業時間・有休取得率・市場区分・データ集計時点。
- EDINET    : 平均年間給与・平均勤続年数は有価証券報告書（API v2）にあるが、API は
              Subscription-Key 必須。このスクリプトは使わず、**取得不可**として表示する
              （キーを登録するかどうかは利用者の判断）。

Bulk files are downloaded to a git-ignored cache (default `.cache/company_treatment/`) and
reduced to a slim UTF-8 CSV of the columns used here. Nothing is committed; the downloads
are only parsed as CSV (never executed or extracted to disk).

Usage:
    python scripts/company_treatment.py --refresh                 # download / rebuild the cache
    python scripts/company_treatment.py <社名>                     # 社名（部分一致）
    python scripts/company_treatment.py <法人番号13桁>
    python scripts/company_treatment.py --candidates              # watchlist treatment 層の候補抽出
    python scripts/company_treatment.py --candidates --prefs 大阪府,京都府 --max-overtime 15 \
        --min-employees 3000 --exclude '現職の社名|除外したい社名'
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

import search_profile

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE = ROOT / ".cache" / "company_treatment"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
TIMEOUT = 300

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# slim column name -> header in the source CSV (first occurrence wins; positivedb repeats
# sub-headers such as 「女性(%)」, but none of the ones used here).
SOURCES = {
    "shokuba": {
        "title": "しょくばらぼ（厚生労働省 職場情報総合サイト）CSV一括ダウンロード",
        "page": "https://shokuba.mhlw.go.jp/shokuba/utilize/utilize010.do",
        "url": "https://shokuba.mhlw.go.jp/shokuba/utilize/download010?lang=JA",
        "encoding": "cp932",
        "columns": {
            "corp_no": "法人番号",
            "name": "企業名",
            "pref": "都道府県",
            "address": "所在地",
            "employees": "企業規模",
            "industry": "業種",
            "recruit_page": "採用ページ",
            "avg_age": "従業員の平均年齢",
            "avg_tenure": "正社員の平均継続勤務年数",
            "overtime_scheduled": "月平均所定外労働時間",
            "overtime": "対象労働者全体の月平均の法定時間外労働時間と法定休日労働時間の合計-平均残業時間（詳細）",
            "overtime_scope": "対象労働者全体の月平均の法定時間外労働時間と法定休日労働時間の合計-範囲（詳細）",
            "over60h_workers": "平均の法定時間外労働60時間以上の労働者の数",
            "leave_rate": "年次有給休暇取得率（全体）-取得率",
            "leave_days": "正社員の有給休暇取得日数",
            "retire_age": "定年制-定年年齢1",
            "rehire_max_age": "定年制-継続雇用制度-上限年齢1",
            "rehire_record": "再雇用の実績-種別",
        },
    },
    "positivedb": {
        "title": "女性の活躍推進企業データベース オープンデータ（厚生労働省）",
        "page": "https://positive-ryouritsu.mhlw.go.jp/positivedb/opendata/",
        "url": "https://positive-ryouritsu.mhlw.go.jp/positivedb/opendata/download_nb.html?w=99",
        "encoding": "utf-8",
        "columns": {
            "corp_no": "法人番号",
            "name": "企業名",
            "pref": "都道府県",
            "size_band": "企業規模",
            "industry": "業種",
            "market": "市場区分",
            "overtime": "6.一月当たりの労働者の平均残業時間-平均残業時間(時間)",
            "overtime_scope": "6.一月当たりの労働者の平均残業時間-公表する範囲",
            "leave_rate": "8.(1)年次有給休暇の取得率-対象労働者(%)",
            "as_of": "16.データ集計時点-データ集計時点",
            "updated": "データの最終更新日",
        },
    },
}

LABELS = {
    "overtime": "平均残業時間（月・法定時間外＋休日）",
    "overtime_scope": "　└ 対象範囲",
    "overtime_scheduled": "月平均所定外労働時間",
    "over60h_workers": "法定時間外 60h 以上の労働者数",
    "leave_rate": "年次有給休暇取得率",
    "leave_days": "正社員の有給休暇取得日数",
    "avg_tenure": "正社員の平均継続勤務年数",
    "avg_age": "従業員の平均年齢",
    "retire_age": "定年年齢",
    "rehire_max_age": "継続雇用制度の上限年齢",
    "rehire_record": "再雇用の実績",
    "employees": "従業員数（企業規模）",
    "size_band": "企業規模",
    "market": "市場区分",
    "as_of": "データ集計時点",
    "updated": "データの最終更新日",
}
EDINET_NOTE = ("取得不可 — EDINET API v2 は Subscription-Key 必須（本スクリプトは未対応）。"
               "有価証券報告書「従業員の状況」を EDINET 画面で手で確認する: "
               "https://disclosure2.edinet-fsa.go.jp/")



def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"株式会社|有限会社|合同会社|\(株\)|（株）", "", s)
    return re.sub(r"[\s・．.,、]", "", s).lower()


def num(s: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", unicodedata.normalize("NFKC", s or "").replace(",", ""))
    return float(m.group(0)) if m else None


def clean_pref(s: str) -> str:
    return re.sub(r"^\d+:", "", s or "")


# ---------------------------------------------------------------- cache build

def refresh(cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    meta = {}
    for key, src in SOURCES.items():
        zpath = cache / f"{key}.zip"
        print(f"downloading {key}: {src['url']}", file=sys.stderr)
        req = urllib.request.Request(src["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, open(zpath, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        with zipfile.ZipFile(zpath) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            rows = build_slim(zf, member, key, cache)
        file_date = re.search(r"(\d{8})", member)
        meta[key] = {
            "member": member,
            "file_date": file_date.group(1) if file_date else "要確認",
            "downloaded": date.today().isoformat(),
            "rows": rows,
        }
        print(f"  {member}: {rows} rows", file=sys.stderr)
    (cache / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def build_slim(zf: zipfile.ZipFile, member: str, key: str, cache: Path) -> int:
    src = SOURCES[key]
    cols = src["columns"]
    with zf.open(member) as raw, open(cache / f"{key}.slim.csv", "w", encoding="utf-8", newline="") as out:
        reader = csv.reader(io.TextIOWrapper(raw, encoding=src["encoding"], errors="replace", newline=""))
        header = next(reader)
        pos = {}
        for slim, name in cols.items():
            if name not in header:
                raise SystemExit(f"{key}: column not found in CSV header: {name}")
            pos[slim] = header.index(name)
        writer = csv.writer(out)
        writer.writerow(cols.keys())
        n = 0
        for row in reader:
            if len(row) < len(header):
                continue
            writer.writerow([row[pos[k]].strip() for k in cols])
            n += 1
    return n


def load(cache: Path, key: str) -> list[dict]:
    path = cache / f"{key}.slim.csv"
    if not path.is_file():
        raise SystemExit(f"cache not found: {path}\n  先に `python scripts/company_treatment.py --refresh` を実行する。")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_meta(cache: Path) -> dict:
    path = cache / "meta.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


# ---------------------------------------------------------------- lookup

def find(tables: dict[str, list[dict]], query: str) -> dict[str, dict[str, dict]]:
    """{法人番号: {source: row}}. An exact (normalized) name match in any source wins over substrings."""
    all_rows = [r for rows in tables.values() for r in rows]
    if re.fullmatch(r"\d{13}", query):
        wanted = {query}
    else:
        q = norm(query)
        wanted = ({r["corp_no"] for r in all_rows if norm(r["name"]) == q}
                  or {r["corp_no"] for r in all_rows if q in norm(r["name"])})
    by_corp: dict[str, dict[str, dict]] = {}
    for key, rows in tables.items():
        for r in rows:
            if r["corp_no"] in wanted:
                by_corp.setdefault(r["corp_no"], {})[key] = r
    return by_corp


def cite(key: str, meta: dict, row: dict) -> str:
    src = SOURCES[key]
    m = meta.get(key, {})
    parts = [src["title"], src["page"], f"ファイル {m.get('member', '要確認')}（取得 {m.get('downloaded', '要確認')}）"]
    if key == "positivedb":
        parts.append(f"データ集計時点 {row.get('as_of') or '要確認'}／最終更新 {row.get('updated') or '要確認'}")
    else:
        parts.append("項目ごとの集計時点は CSV に無い（企業の公表値。基準年は要確認）")
    return " ／ ".join(parts)


def show(query: str, cache: Path, limit: int) -> int:
    meta = load_meta(cache)
    by_corp = find({key: load(cache, key) for key in SOURCES}, query)
    if not by_corp:
        print(f"{query}: しょくばらぼ・女性活躍DB のどちらにも該当なし（社名の表記ゆれ・法人番号で再検索）")
        return 1
    if len(by_corp) > limit:
        print(f"{query}: {len(by_corp)} 社が該当。上位 {limit} 社のみ表示（社名を絞るか法人番号で指定）")
    for corp_no, recs in list(by_corp.items())[:limit]:
        name = next(iter(recs.values()))["name"]
        print(f"\n■ {name}（法人番号 {corp_no}）")
        for key, r in recs.items():
            print(f"  [{key}] 出典: {cite(key, meta, r)}")
            if key == "shokuba":
                print(f"    所在地: {clean_pref(r['pref'])} {r['address']}")
            for field in SOURCES[key]["columns"]:
                if field in LABELS and field not in ("as_of", "updated"):
                    print(f"    {LABELS[field]}: {r[field] or '未公表'}")
        print(f"  [EDINET] 平均年間給与・平均勤続年数: {EDINET_NOTE}")
    return 0


# ---------------------------------------------------------------- candidates

def merged(cache: Path) -> list[dict]:
    """One record per 法人番号, shokuba first (superset), positivedb filling gaps."""
    pos = {r["corp_no"]: r for r in load(cache, "positivedb")}
    out = []
    for s in load(cache, "shokuba"):
        p = pos.get(s["corp_no"], {})
        ot, ot_src, ot_scope = num(s["overtime"]), "shokuba", s["overtime_scope"]
        if ot is None and p:
            ot, ot_src, ot_scope = num(p.get("overtime", "")), "positivedb", p.get("overtime_scope", "")
        leave = num(s["leave_rate"]) if s["leave_rate"] else num(p.get("leave_rate", ""))
        out.append({
            "corp_no": s["corp_no"], "name": s["name"], "pref": clean_pref(s["pref"]),
            "address": s["address"], "employees": num(s["employees"]), "industry": s["industry"],
            "market": p.get("market", ""), "overtime": ot, "overtime_src": ot_src,
            "overtime_scope": ot_scope, "leave": leave, "tenure": num(s["avg_tenure"]),
            "as_of": p.get("as_of", ""),
        })
    return out


def candidates(cache: Path, args: argparse.Namespace) -> None:
    excl = re.compile(args.exclude) if args.exclude else None
    rows = []
    for r in merged(cache):
        if r["pref"] not in args.prefs.split(","):
            continue
        if r["overtime"] is None or r["overtime"] > args.max_overtime:
            continue
        if args.min_overtime is not None and r["overtime"] < args.min_overtime:
            continue  # 0h 等の不自然な申告を落とすための下限（任意）
        if r["employees"] is None or r["employees"] < args.min_employees:
            continue
        if args.listed_only and not r["market"]:
            continue
        if args.min_leave is not None and (r["leave"] is None or r["leave"] < args.min_leave):
            continue
        if excl and excl.search(unicodedata.normalize("NFKC", r["name"])):
            continue
        rows.append(r)
    rows.sort(key=lambda r: (r["overtime"], -(r["employees"] or 0)))
    print(f"# treatment 候補: {len(rows)} 社（都道府県 {args.prefs}／平均残業 ≤ {args.max_overtime}h／"
          f"従業員 ≥ {args.min_employees}{'／上場のみ' if args.listed_only else ''}"
          f"{f'／有休 ≥ {args.min_leave}%' if args.min_leave is not None else ''}）")
    print("# 平均年収は EDINET（API キー必須）のため未判定。資本系列はデータに無く、除外は --exclude か手で行う。")
    print("残業h\t出典\t有休%\t勤続年\t従業員\t市場区分\t都道府県\t企業名\t法人番号\t業種")
    for r in rows[: args.limit]:
        print("\t".join([
            f"{r['overtime']:g}", r["overtime_src"], f"{r['leave']:g}" if r["leave"] is not None else "-",
            f"{r['tenure']:g}" if r["tenure"] is not None else "-", f"{r['employees']:g}",
            r["market"] or "-", r["pref"], r["name"], r["corp_no"], r["industry"],
        ]))


def main() -> None:
    ap = argparse.ArgumentParser(description="企業の公的な稼働データ（実残業・有休・勤続）を出典つきで引く。")
    ap.add_argument("query", nargs="?", help="社名（部分一致）または法人番号（13桁）")
    ap.add_argument("--refresh", action="store_true", help="一括データをダウンロードしてキャッシュを作り直す")
    ap.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE, help=f"キャッシュ置き場（既定 {DEFAULT_CACHE.relative_to(ROOT)}）")
    ap.add_argument("--limit", type=int, help="表示する社数の上限（既定: 社名検索 5／候補抽出 200）")
    ap.add_argument("--candidates", action="store_true", help="treatment 層の候補を閾値で抽出する")
    ap.add_argument("--prefs", help="本社都道府県（カンマ区切り）。既定は data/search.yaml の commute_prefs")
    ap.add_argument("--max-overtime", type=float, default=20.0, help="平均残業時間の上限（h/月）")
    ap.add_argument("--min-overtime", type=float, default=None, help="平均残業時間の下限（任意）")
    ap.add_argument("--min-employees", type=int, default=1000, help="従業員数の下限")
    ap.add_argument("--min-leave", type=float, default=None, help="有休取得率の下限（%%、任意）")
    ap.add_argument("--listed-only", action="store_true", help="女性活躍DB に市場区分がある企業のみ")
    ap.add_argument("--exclude", default="", help="社名で除外する正規表現（現職・避けたい企業など）")
    args = ap.parse_args()

    if args.refresh:
        refresh(args.cache_dir)
    if args.candidates:
        args.limit = args.limit or 200
        # 通勤圏は本社所在地の都道府県でしか判定できない点に注意。
        args.prefs = args.prefs or ",".join(search_profile.load().get("commute_prefs") or [])
        if not args.prefs:
            sys.exit("--prefs を指定するか、data/search.yaml に commute_prefs を書いてください")
        candidates(args.cache_dir, args)
    elif args.query:
        sys.exit(show(args.query, args.cache_dir, args.limit or 5))
    elif not args.refresh:
        ap.print_help()


if __name__ == "__main__":
    main()
