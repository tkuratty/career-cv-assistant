#!/usr/bin/env python3
"""Scan the careers pages in data/watchlist.yaml for openings in the user's target role.

Keyword searches on job boards only find what is *titled* with the user's keywords;
companies in the target domain often post the same role under another name (e.g.
"IT Systems Manager" or "IT担当" instead of 情シス). This script goes company-first
instead: it fetches each watchlist company's own ATS page, keeps only titles that
match the role pattern, and marks the ones already recorded in opportunities/ or
opportunities/seen.yaml.

The title patterns (IT_RE / TREATMENT_RE below) are tuned for the sample persona's
target, corporate IT / 情報システム. **Edit them for your own target role.**

Per-ATS extraction:
- herp   : HERP Hire public page (herp.careers/v1/<slug>) — <a href><h2>title</h2></a>
- hrmos  : hrmos.co/pages/<slug>/jobs — same anchor+h2 shape
- lever      : jobs.lever.co/<site> — read via the public API api.lever.co/v0/postings/<site>
- greenhouse : boards.greenhouse.io/<board> — read via boards-api.greenhouse.io/v1/boards/<board>/jobs
- recruitee  : <company>.recruitee.com or a custom domain — read via <careers>/api/offers/
               (the three JSON ATSs render client-side, so their HTML has no titles)
- html   : anything else — the visible text is regex-scanned, so hits are snippets and
           may include prose (e.g. a 業務内容 line), not only titles. A page whose visible
           text is almost empty (JS-rendered: Workday / SuccessFactors / i-web 等) is reported
           as 取得不可・手動確認, never as 該当なし.

Tiers (`tier` in the watchlist; default domain) switch the title pattern:
- domain    : role-shaped titles only (IT_RE) — companies picked for their domain.
- treatment : a wider net (TREATMENT_RE = IT_RE plus IT企画／基幹／ERP／DX推進／業務改革 等)
              for companies picked by public overtime data
              (scripts/company_treatment.py --candidates) rather than by domain.

Read-only: it fetches and prints. Nothing is written — except with --diff, which
overwrites its own state file (default .cache/scan_watchlist/state.json; .cache is
git-ignored, never commit it).

Usage:
    python scripts/scan_watchlist.py            # matches only
    python scripts/scan_watchlist.py --all      # every title per company (debug)
    python scripts/scan_watchlist.py --only sample-robotics,sample-space
    python scripts/scan_watchlist.py --tier treatment
    python scripts/scan_watchlist.py --json     # machine-readable result
    python scripts/scan_watchlist.py --diff     # only titles that appeared / disappeared
                                                # since the previous --diff run
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST = ROOT / "data" / "watchlist.yaml"
OPPORTUNITIES = ROOT / "opportunities"
DEFAULT_STATE = ROOT / ".cache" / "scan_watchlist" / "state.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
JSON_ATS = ("lever", "greenhouse", "recruitee")
TIMEOUT = 20

# Titles that mean "corporate IT" in the wild (the sample persona's target — replace
# for your own role). Deliberately wide: companies write IT Systems Manager / IT担当 /
# Corporate Engineer, not 情シス.
# "IT" is anchored with a lookbehind instead of \b: requisition prefixes such as
# "309_IT担当" put a word character right before "IT", so \b never fires there.
IT_RE = re.compile(
    r"情シス|情報システム|社内\s*(?:SE|IT)|コーポレート\s*(?:IT|エンジニア)|"
    r"\bCorporate\s*(?:IT|Engineer|Security)|(?<![A-Za-z])IT\s*(?:Systems?|Manager|Administrator|"
    r"Infrastructure|Operations|Support|Analyst|担当|インフラ|管理)|ITアドミン",
    re.IGNORECASE,
)
# treatment tier: a wider net — anything on the 社内IT / 基幹 / 業務改革 side, not only 情シス titles.
TREATMENT_RE = re.compile(
    IT_RE.pattern
    + r"|(?<![A-Za-z])IT\s*(?:企画|戦略|推進)|システム企画|基幹|(?<![A-Za-z])(?:SAP|ERP)(?![A-Za-z])|"
    r"(?<![A-Za-z])DX|デジタル\s*(?:推進|変革|戦略|企画)|業務改革|業務改善|業務プロセス",
    re.IGNORECASE,
)
TIER_RE = {"domain": IT_RE, "treatment": TREATMENT_RE}
# An html page with less visible text than this is rendered client-side (or only links out).
MIN_HTML_TEXT = 300
# <a href="…"> … <h2>title</h2> … </a> — HERP Hire and HRMOS both render job cards this way.
CARD_RE = re.compile(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
H2_RE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S)

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()
        # some ATS pages (e.g. jposting) are EUC-JP / Shift_JIS, not UTF-8
        meta = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", raw[:4096], re.I)
        charset = resp.headers.get_content_charset() or (meta.group(1).decode() if meta else "utf-8")
    try:
        return raw.decode(charset, "ignore")
    except LookupError:
        return raw.decode("utf-8", "ignore")


def strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def cards(page: str, base: str) -> list[tuple[str, str]]:
    """(title, url) for every anchor that wraps an <h2>."""
    out = []
    for href, inner in CARD_RE.findall(page):
        h2 = H2_RE.search(inner)
        if not h2:
            continue
        title = strip_tags(h2.group(1))
        if not title:
            continue
        if href.startswith("/"):
            href = re.match(r"https?://[^/]+", base).group(0) + href
        out.append((title, href))
    return out


def api_jobs(ats: str, careers: str) -> list[tuple[str, str]]:
    """(title — location, url) from the public JSON API of lever / greenhouse / recruitee."""
    name = careers.rstrip("/").split("?")[0].rsplit("/", 1)[-1]
    if ats == "lever":
        data = json.loads(fetch(f"https://api.lever.co/v0/postings/{name}?mode=json"))
        return [(f"{p['text']} — {p.get('categories', {}).get('location', '')}", p["hostedUrl"]) for p in data]
    if ats == "greenhouse":
        data = json.loads(fetch(f"https://boards-api.greenhouse.io/v1/boards/{name}/jobs"))["jobs"]
        return [(f"{j['title']} — {(j.get('location') or {}).get('name', '')}", j["absolute_url"]) for j in data]
    base = re.match(r"https?://[^/]+", careers).group(0)  # recruitee
    data = json.loads(fetch(f"{base}/api/offers/"))["offers"]
    return [(f"{o['title']} — {o.get('location', '')}", o["careers_url"]) for o in data]


def visible_text(page: str) -> str:
    return strip_tags(re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S))


def text_hits(text: str, pattern: re.Pattern) -> list[tuple[str, str]]:
    """Regex hits with ±40 chars of context, for pages without a card structure."""
    out, last_end = [], -100
    for m in pattern.finditer(text):
        if m.start() - last_end < 40:  # collapse overlapping hits
            continue
        last_end = m.end()
        out.append((text[max(0, m.start() - 40): m.end() + 40], ""))
    return out


def known_titles() -> set[str]:
    """Titles already tracked in opportunities/ (incl. archive) and seen.yaml."""
    titles: set[str] = set()
    for md in list(OPPORTUNITIES.glob("*.md")) + list(OPPORTUNITIES.glob("archive/*.md")):
        head = md.read_text(encoding="utf-8").split("---", 2)
        if len(head) < 3:
            continue
        m = re.search(r"^title:\s*(.+)$", head[1], re.M)
        if m and len(norm(m.group(1))) >= 4:
            titles.add(norm(m.group(1)))
    seen = OPPORTUNITIES / "seen.yaml"
    if seen.is_file():
        for entry in (yaml.safe_load(seen.read_text(encoding="utf-8")) or {}).get("seen", []):
            if isinstance(entry, dict) and len(norm(str(entry.get("title", "")))) >= 4:
                titles.add(norm(str(entry["title"])))
    return titles


def norm(s: str) -> str:
    return re.sub(r"[\s（）()「」【】\"']", "", s).lower()


def code(s: str) -> str:
    """Inline code for the diff report: no Markdown / @mention rendering of scraped text."""
    return "`" + s.replace("`", "'") + "`"


def diff_report(prev: list[dict] | None, cur: list[dict]) -> tuple[str, list[dict]]:
    """(report, new state). Public info only: company, title, URL.

    An unreadable company keeps its previous titles in the state, so a broken page is
    reported once as 取得不可 instead of as "every title disappeared".
    """
    prev_by = {r["slug"]: r for r in prev or []}
    new, gone, broke, fixed = [], [], [], []
    for r in cur:
        p = prev_by.get(r["slug"])
        if r["status"] != "ok":
            r["hits"] = p["hits"] if p else []
            if not p or p["status"] == "ok":
                broke.append(r)
            continue
        if p and p["status"] != "ok":
            fixed.append(r)
        before = {h["title"] for h in p["hits"]} if p else set()
        after = {h["title"] for h in r["hits"]}
        new += [(r, h) for h in r["hits"] if h["title"] not in before]
        if p:
            gone += [(r, h) for h in p["hits"] if h["title"] not in after]
    state = list({**prev_by, **{r["slug"]: r for r in cur}}.values())

    if not (new or gone or broke or fixed):
        still = sum(r["status"] != "ok" for r in cur)
        tail = f"（取得不可 {still} 社は前回から継続。採用ページを手で確認）" if still else ""
        return f"新着なし{tail}", state
    out = []
    if prev is None:
        out.append("前回の状態なし — 今回の全ヒットを新着として出す（基準作成）\n")
    for heading, rows in (("watchlist 新着", new), ("watchlist 掲載が消えた", gone)):
        if rows:
            out.append(f"**{heading} {len(rows)} 件**")
            out += [f"- {r['company']} — {code(h['title'])} — {h['url'] or r['careers']}"
                    for r, h in rows]
            out.append("")
    for heading, rows in (("取得不可になった（採用ページを手で確認）", broke), ("取得が復旧した", fixed)):
        if rows:
            out.append(f"**{heading} {len(rows)} 社**")
            out += [f"- {r['company']} — {r['careers']}" for r in rows]
            out.append("")
    return "\n".join(out).rstrip(), state


def main() -> None:
    ap = argparse.ArgumentParser(description="Scan watchlist careers pages for target-role openings.")
    ap.add_argument("--all", action="store_true", help="print every title, not only pattern matches")
    ap.add_argument("--only", help="comma-separated slugs to scan")
    ap.add_argument("--tier", choices=sorted(TIER_RE), help="scan only this tier (default: all)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--diff", nargs="?", const=str(DEFAULT_STATE), metavar="STATE",
                    help="print only titles that appeared / disappeared since the previous run, "
                         "then overwrite STATE (default .cache/scan_watchlist/state.json; keep it out of git)")
    args = ap.parse_args()
    quiet = args.json or args.diff is not None
    say = (lambda *a, **k: None) if quiet else print
    results: list[dict] = []

    entries = (yaml.safe_load(WATCHLIST.read_text(encoding="utf-8")) or {}).get("watchlist", [])
    if args.only:
        wanted = set(args.only.split(","))
        entries = [e for e in entries if e.get("slug") in wanted]
    if args.tier:
        entries = [e for e in entries if e.get("tier", "domain") == args.tier]

    known = known_titles()
    total_hits = 0
    unreadable = 0
    for e in entries:
        tier = e.get("tier", "domain")
        pattern = TIER_RE[tier]
        label = f"{e['company']} [{e['slug']}] ({tier}／{e.get('domain', '')}／{e.get('location', '')})"
        try:
            if e["ats"] in JSON_ATS:
                found = api_jobs(e["ats"], e["careers"])
            else:
                page = fetch(e["careers"])
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            say(f"! {label}: 取得不可・手動確認 — fetch failed ({exc})\n      → {e['careers']}")
            results.append({"slug": e["slug"], "company": e["company"], "careers": e["careers"],
                            "status": "取得不可", "hits": []})
            unreadable += 1
            continue

        if e["ats"] in JSON_ATS:
            hits = found if args.all else [(t, u) for t, u in found if pattern.search(t)]
            suffix = f"{len(found)} 件掲載"
        elif e["ats"] in ("herp", "hrmos"):
            found = cards(page, e["careers"])
            hits = found if args.all else [(t, u) for t, u in found if pattern.search(t)]
            suffix = f"{len(found)} 件掲載"
        else:
            text = visible_text(page)
            if len(text) < MIN_HTML_TEXT:
                say(f"! {label}: 取得不可・手動確認 — 本文 {len(text)} 字（JS 描画か、一覧が別ページ）"
                    f"\n      → {e['careers']}")
                results.append({"slug": e["slug"], "company": e["company"], "careers": e["careers"],
                                "status": "取得不可", "hits": []})
                unreadable += 1
                continue
            hits = text_hits(text, pattern)
            suffix = f"html 走査・本文 {len(text)} 字。一覧が別ページなら手で確認"

        results.append({"slug": e["slug"], "company": e["company"], "careers": e["careers"],
                        "status": "ok", "hits": [{"title": t, "url": u} for t, u in hits]})
        if not hits:
            say(f"- {label}: 該当なし（{suffix}）")
            continue
        total_hits += len(hits)
        say(f"* {label}: {suffix}")
        for title, url in hits:
            flag = " ★既知" if any(k in norm(title) for k in known) else ""
            say(f"    {title}{flag}")
            if url:
                say(f"      {url}")
            elif e["ats"] == "html":
                say(f"      → {e['careers']}")

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    if args.diff is not None:
        state_path = Path(args.diff)
        prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else None
        report, state = diff_report(prev, results)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(report)
        return

    print(f"\nscan_watchlist: {len(entries)} 社走査、ヒット {total_hits} 件、取得不可 {unreadable} 社"
          f"（★既知 = opportunities/ か seen.yaml に同じタイトルあり。取得不可は採用ページを手で確認する）")


if __name__ == "__main__":
    main()
