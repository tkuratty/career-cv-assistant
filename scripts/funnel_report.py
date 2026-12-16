#!/usr/bin/env python3
"""Funnel report: where opportunities drop out, in one command (read-only).

- Opportunities (opportunities/*.md + opportunities/archive/*.md): status ×
  outcome counts, 応募数 (records with applied_date), 書類通過数 (opportunities
  that have at least one interviews/*.md record), and the stage at which each
  不採用 happened (面接 if an interview record exists, 書類 if closed_reason says
  so, otherwise 要確認).
- opportunities/seen.yaml: counts by reasons[] code, by source, and by month of
  `date`. `source` is optional; when absent it is derived from the URL
  (source_of). An entry may carry several reasons, so the reason counts add up
  to more than the number of entries.

The reasons / source vocabularies live here and scripts/validate_data.py
imports them, so the report and the check cannot drift apart.

Usage:
    python scripts/funnel_report.py
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import yaml

import search_profile

ROOT = Path(__file__).resolve().parent.parent
OPPORTUNITIES = ROOT / "opportunities"
INTERVIEWS = ROOT / "interviews"

# Why a role was passed on (seen.yaml reasons[]). user_ng = 本人判断・理由不詳.
# Role-specific codes go in data/search.yaml extra_seen_reasons, merged in below;
# validate_data.py imports the merged vocabulary.
SEEN_REASONS = {
    "salary_floor": "レンジが足切り未満",
    "fixed_overtime": "固定残業・裁量労働の内包",
    "salary_undisclosed": "年収非開示",
    "education": "学歴要件",
    "location": "通勤圏外",
    "onsite": "原則出社",
    "requirement_gap": "必須要件の未充足",
    "role_mismatch": "職務の形が positioning と合わない",
    "people_mgmt": "人管理が主務",
    "level_low": "求める役割よりレベルが下",
    "client_site": "SIer・コンサル・常駐",
    "anonymous": "社名非開示",
    "closed": "掲載終了・実在せず",
    "employment_type": "雇用形態",
    "user_ng": "本人判断・理由不詳",
    "other": "その他",
}
BASE_SEEN_REASONS = dict(SEEN_REASONS)
try:
    SEEN_REASONS.update({str(k): str(v) for k, v in
                         (search_profile.load().get("extra_seen_reasons") or {}).items()})
except (yaml.YAMLError, AttributeError):
    pass  # validate_data.py reports a broken data/search.yaml
SEEN_SOURCES = ("herp", "watchlist", "talentio", "hrmos", "directscout",
                "linkedin", "mynavi", "agent", "other")

# URL substring -> source. Only hosts that identify the channel unambiguously.
_URL_SOURCES = (
    ("herp.careers", "herp"),
    ("talentio.com", "talentio"),
    ("hrmos.co", "hrmos"),
    ("directscout.recruit.co.jp", "directscout"),
    ("linkedin", "linkedin"),
    ("mynavi.jp", "mynavi"),
)

# Windows consoles often use a legacy codepage that cannot print Japanese.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def source_of(entry: dict) -> str:
    """Explicit `source`, else derived from the URL, else 'other'."""
    if entry.get("source"):
        return str(entry["source"])
    url = str(entry.get("url") or "").lower()
    for needle, source in _URL_SOURCES:
        if needle in url:
            return source
    return "other"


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


def show_counter(title: str, counter: Counter, labels: dict | None = None) -> None:
    print(f"\n{title}")
    for key, n in counter.most_common():
        label = f"  ({labels[key]})" if labels and key in labels else ""
        print(f"  {str(key):<20} {n:>4}{label}")


def report_opportunities() -> None:
    paths = sorted(OPPORTUNITIES.glob("*.md")) + sorted(
        (OPPORTUNITIES / "archive").glob("*.md"))
    paths = [p for p in paths if p.name != "README.md"]
    interviewed = Counter()
    for iv in sorted(INTERVIEWS.glob("*.md")) if INTERVIEWS.is_dir() else []:
        opp = front_matter(iv).get("opportunity")
        if opp:
            interviewed[opp] += 1

    matrix = Counter()
    applied = passed = 0
    rejected = Counter()
    for path in paths:
        fm = front_matter(path)
        slug = fm.get("slug") or path.stem
        status = fm.get("status") or "-"
        outcome = fm.get("outcome") or "-"
        matrix[(status, outcome)] += 1
        if fm.get("applied_date"):
            applied += 1
        if interviewed[slug]:
            passed += 1
        if outcome == "不採用":
            if interviewed[slug]:
                rejected["面接"] += 1
            elif "書類" in str(fm.get("closed_reason") or ""):
                rejected["書類"] += 1
            else:
                rejected["要確認"] += 1

    print(f"== 案件（opportunities/ + archive/、{len(paths)} 件）==")
    print("\nstatus × outcome")
    for (status, outcome), n in sorted(matrix.items()):
        print(f"  {status:<8} {outcome:<6} {n:>4}")
    print(f"\n応募数（applied_date あり）   {applied:>4}")
    print(f"書類通過数（interviews/ あり）{passed:>4}")
    show_counter("不採用になった段階", rejected)


def report_seen() -> None:
    path = OPPORTUNITIES / "seen.yaml"
    if not path.is_file():
        return
    entries = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("seen") or []
    reasons, sources, months = Counter(), Counter(), Counter()
    passed_on = tagged = 0
    for entry in entries:
        codes = entry.get("reasons") or []
        if "見送り" in str(entry.get("verdict") or ""):
            passed_on += 1
            tagged += bool(codes)
        reasons.update(codes)
        sources[source_of(entry)] += 1
        months[str(entry.get("date") or "-")[:7]] += 1

    print(f"\n== 提示済み求人（seen.yaml、{len(entries)} 件）==")
    print(f"\nreasons 付与率（verdict に「見送り」）: {tagged}/{passed_on}")
    show_counter("reasons 別（1 件に複数付く）", reasons, SEEN_REASONS)
    show_counter("source 別（未記入は URL から判定）", sources)
    print("\n月別の提示数")
    for month, n in sorted(months.items()):
        print(f"  {month:<8} {n:>4}")


def main() -> None:
    report_opportunities()
    report_seen()


if __name__ == "__main__":
    main()
