#!/usr/bin/env python3
"""Check whether the jd_url of each live opportunity is still open.

A 検討中 record that has not moved for months is either a job that already closed
or a decision nobody made. This script separates the two by fetching each live
record's jd_url and classifying it:

- alive   : the posting is there (JSON-LD JobPosting, an ATS API hit, or a page
            with real body text and no "closed" wording)
- closed  : HTTP 404 / 410, or the visible text (on a 200, or a 403 — HERP Hire
            answers 403 「この求人は現在非公開」) says 募集終了 / 募集停止 /
            見つかりません / no longer / Page not found …
- unknown : anything we cannot read reliably — JS-rendered shells, 403 / 429 / 5xx,
            timeouts, a jd_url that is not a URL, LinkedIn (its status codes for
            logged-out clients are random). **unknown is NOT closed**; open it
            in a browser before deciding anything.

Per-ATS handling (same knowledge as scan_watchlist.py / find-opportunities SKILL):
- lever      : jobs.lever.co/<site>/<id> → api.lever.co/v0/postings/<site>/<id>
               (the page renders client-side). createdAt → posted date.
- greenhouse : boards.greenhouse.io/<board>/jobs/<id> →
               boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>. first_published → posted.
- HRMOS / HERP / Talentio / Ashby / others : the HTML itself. HRMOS, HERP, Talentio
  and Ashby embed a JSON-LD JobPosting whose datePosted is printed as the posted date
  (Talentio's visible HTML is nearly empty, so JSON-LD is what proves it is alive).
  Keyword matching runs on the visible text only — <script> bundles contain strings
  like "Page not found" even on live pages (seen on HERP).

datePosted is the ATS's first-publication date; it cannot tell "open all along" from
"closed and reposted". Read-only: GET requests only, nothing is written — except with
--diff, which overwrites its own state file (default .cache/check_liveness/state.json;
.cache is git-ignored, never commit it).

Usage:
    python scripts/check_liveness.py                       # every live record
    python scripts/check_liveness.py --only slug1,slug2
    python scripts/check_liveness.py --url https://hrmos.co/pages/<co>/jobs/<id>
    python scripts/check_liveness.py --json
    python scripts/check_liveness.py --diff   # only verdicts that changed since the previous --diff run
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OPPORTUNITIES = ROOT / "opportunities"
DEFAULT_STATE = ROOT / ".cache" / "check_liveness" / "state.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
TIMEOUT = 20
CLOSED_STATUSES = ("見送り",)
# Wording that means "this posting is gone", matched on visible text only.
CLOSED_RE = re.compile(
    r"募集終了|募集を終了|募集は終了|募集停止|掲載終了|掲載を終了|公開終了|受付終了|非公開になって|"
    r"見つかりません|存在しません|no longer|page not found|job not found",
    re.IGNORECASE,
)
DATE_POSTED_RE = re.compile(r'"datePosted"\s*:\s*"([^"]+)"')
MIN_TEXT = 500  # visible chars below this = JS shell / login wall → unknown

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        return yaml.safe_load(text[3:end]) or {}
    except yaml.YAMLError:
        return {}


def get(url: str) -> tuple[int, str]:
    """(status, body). HTTP errors return their status instead of raising."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status, resp.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "ignore")


def visible_text(page: str) -> str:
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()


def by_status(code: int) -> tuple[str, str] | None:
    if code in (404, 410):
        return "closed", f"HTTP {code}"
    if code != 200:
        return "unknown", f"HTTP {code}"
    return None


def check_lever(m: re.Match) -> dict:
    code, body = get(f"https://api.lever.co/v0/postings/{m['site']}/{m['id']}?mode=json")
    verdict = by_status(code)
    if verdict:
        return {"verdict": verdict[0], "note": f"Lever API {verdict[1]}"}
    created = json.loads(body).get("createdAt")
    posted = (datetime.fromtimestamp(created / 1000, timezone.utc).date().isoformat()
              if created else "")
    return {"verdict": "alive", "note": "Lever API", "posted": posted}


def check_greenhouse(m: re.Match) -> dict:
    code, body = get(f"https://boards-api.greenhouse.io/v1/boards/{m['board']}/jobs/{m['id']}")
    verdict = by_status(code)
    if verdict:
        return {"verdict": verdict[0], "note": f"Greenhouse API {verdict[1]}"}
    return {"verdict": "alive", "note": "Greenhouse API",
            "posted": (json.loads(body).get("first_published") or "")[:10]}


def check_html(url: str) -> dict:
    code, page = get(url)
    text = visible_text(page)
    hit = CLOSED_RE.search(text)
    if hit and code in (200, 403):  # HERP Hire answers 403 +「現在非公開」for a withdrawn job
        return {"verdict": "closed", "note": f"HTTP {code}・本文に「{hit.group(0)}」"}
    verdict = by_status(code)
    if verdict:
        return {"verdict": verdict[0], "note": verdict[1]}
    posted = DATE_POSTED_RE.search(page)
    if posted:
        return {"verdict": "alive", "note": "JSON-LD JobPosting",
                "posted": posted.group(1)[:10]}
    if len(text) >= MIN_TEXT:
        return {"verdict": "alive", "note": f"本文 {len(text)} 字・終了表記なし"}
    return {"verdict": "unknown", "note": f"本文 {len(text)} 字（JS レンダリング／ログイン壁の疑い）"}


LEVER_RE = re.compile(r"https?://jobs\.lever\.co/(?P<site>[^/?#]+)/(?P<id>[0-9a-f-]{36})")
GREENHOUSE_RE = re.compile(
    r"https?://(?:boards|job-boards)\.greenhouse\.io/(?P<board>[^/?#]+)/jobs/(?P<id>\d+)")


def check(url: str) -> dict:
    if not re.match(r"https?://", url or ""):
        return {"verdict": "unknown", "note": "jd_url が URL でない"}
    if re.match(r"https?://([^/]+\.)?linkedin\.com/", url):
        # Unauthenticated fetches get 404 / 429 / 999 at random for live jobs (seen 2026-11-24).
        return {"verdict": "unknown", "note": "LinkedIn はログインなしでは判定不能"}
    try:
        if m := LEVER_RE.match(url):
            return check_lever(m)
        if m := GREENHOUSE_RE.match(url):
            return check_greenhouse(m)
        return check_html(url)
    except Exception as exc:  # one bad URL must not stop the scan
        return {"verdict": "unknown", "note": f"取得失敗: {type(exc).__name__}: {exc}"[:120]}


def live_records(only: set[str] | None) -> list[dict]:
    rows = []
    for path in sorted(OPPORTUNITIES.glob("*.md")):
        fm = front_matter(path)
        slug = fm.get("slug") or path.stem
        if only and slug not in only:
            continue
        if not only and fm.get("status") in CLOSED_STATUSES:
            continue
        rows.append({"slug": slug, "status": fm.get("status") or "",
                     "url": str(fm.get("jd_url") or "").strip(),
                     "company": str(fm.get("company") or ""), "title": str(fm.get("title") or "")})
    return rows


def table(rows: list[list[str]], headers: list[str]) -> str:
    rows = [headers] + rows
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(headers))]
    lines = []
    for n, row in enumerate(rows):
        lines.append("  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())
        if n == 0:
            lines.append("  ".join("-" * w for w in widths))
    return "\n".join(lines)


def diff_report(prev: list[dict] | None, cur: list[dict]) -> tuple[str, list[dict]]:
    """(report, new state). Public info only: company, title, URL, posted date, verdict.

    With no previous state every record is listed once (baseline). After that a record is
    listed when its verdict changed, or when it is new and not alive. A jd_url that is not
    a URL (e.g. a note about a non-public posting) is never listed.
    """
    prev_by = {r["slug"]: r for r in prev or []}
    rows = []
    for r in cur:
        p = prev_by.get(r["slug"])
        if not re.match(r"https?://", r["url"]):
            continue
        if prev is None or (p and p["verdict"] != r["verdict"]) or (not p and r["verdict"] != "alive"):
            before = f"{p['verdict']} → " if p else ""
            title = "`" + r["title"].replace("`", "'") + "`"
            rows.append(f"- {r['company']} — {title} — {before}{r['verdict']}"
                        f"（掲載日 {r['posted'] or '不明'}）— {r['url']}")
    keep = ("slug", "company", "title", "url", "verdict", "posted")
    state = list({**prev_by, **{r["slug"]: {k: r[k] for k in keep} for r in cur}}.values())
    if not rows:
        return "新着なし", state
    head = "前回の状態なし — 全件を出す（基準作成）\n" if prev is None else ""
    return (f"{head}**掲載状況の変化 {len(rows)} 件**（unknown は終了扱いにしない。ブラウザで確認する）\n"
            + "\n".join(rows)), state


def main() -> None:
    ap = argparse.ArgumentParser(description="Check jd_url liveness of live opportunities.")
    ap.add_argument("--only", help="comma-separated opportunity slugs (any status)")
    ap.add_argument("--url", action="append", help="check this URL instead (repeatable)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    ap.add_argument("--diff", nargs="?", const=str(DEFAULT_STATE), metavar="STATE",
                    help="print only records whose verdict changed since the previous run, then "
                         "overwrite STATE (default .cache/check_liveness/state.json; keep it out of git)")
    args = ap.parse_args()

    if args.url:
        records = [{"slug": "-", "status": "-", "url": u, "company": "", "title": ""} for u in args.url]
    else:
        records = live_records(set(args.only.split(",")) if args.only else None)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda r: check(r["url"]), records))
    for rec, res in zip(records, results):
        rec.update({"posted": "", **res})

    if args.json:
        print(json.dumps(records, ensure_ascii=False, indent=2))
        return
    if args.diff is not None:
        state_path = Path(args.diff)
        prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else None
        report, state = diff_report(prev, records)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(report)
        return
    print(table([[r["slug"], r["status"], r["verdict"], r["posted"] or "-", r["note"], r["url"]]
                 for r in records],
                ["slug", "status", "verdict", "posted", "note", "url"]))
    counts = {v: sum(r["verdict"] == v for r in records) for v in ("alive", "closed", "unknown")}
    print(f"\ncheck_liveness: {len(records)} 件 — alive {counts['alive']} / "
          f"closed {counts['closed']} / unknown {counts['unknown']}"
          "（unknown は終了扱いにしない。ブラウザで確認する）")


if __name__ == "__main__":
    main()
