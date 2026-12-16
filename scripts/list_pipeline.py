#!/usr/bin/env python3
"""One-command overview of the job-search pipeline for dedupe and status checks.

Aggregates the front-matter of opportunities/*.md and agents/*.md, plus the
optional opportunities/seen.yaml (roles already surfaced/passed on by
find-opportunities), so skills don't have to re-scan every file:

- Opportunities: slug / company / title / status / outcome / agent_company /
  updated, plus a one-line tally (応募数 and how those applications ended). A
  closed record carries outcome 未応募 / 不採用 / 辞退, so 「落とされた」 and
  「自分で降りた」 stay countable apart (AGENTS.md §6)
- Agents: slug / agent_company / status / introduced_companies
- Companies: slug / name / recorded company messages by strength (strong /
  partial / none) — "none" counts messages you cannot back up with your own
  highlights, i.e. the ones that must stay out of the application documents
- Interviews: slug / opportunity / round / round_type / date / status
- Seen: company / title / verdict / date

find-opportunities and vet-agent read this output first to avoid re-surfacing
known roles and to catch 重複応募 risk (companies already entrusted to another
agent).

Usage:
    python scripts/list_pipeline.py
    python scripts/list_pipeline.py --stale 30   # 現役案件のうち N 日以上動いていないものだけ
    python scripts/list_pipeline.py --treatment   # 現役案件の待遇比較（下記）
    python scripts/list_pipeline.py --treatment --salary-floor 600

--treatment lists the live opportunities (status が 見送り 以外) from their
`treatment:` front-matter, sorted lexicographically: 足切り（年収下限・education_req・
commute_ok）→ 固定残業なし → 要確認の少なさ. The last column names the items still
要確認, i.e. what to ask next to settle the order. The salary floor (万円) is your own
足切り — pass it with --salary-floor (e.g. from data/retirement-plan.md ①); it is
deliberately not stored in the repo. Without it the 年収 column is shown as "-".
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

# Windows consoles often use a legacy codepage that cannot print Japanese.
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
    except yaml.YAMLError as exc:
        print(f"  ! {path.relative_to(ROOT).as_posix()}: bad front-matter ({exc})",
              file=sys.stderr)
        return {}


def table(rows: list[list[str]], headers: list[str]) -> str:
    rows = [headers] + rows
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(headers))]
    lines = []
    for n, row in enumerate(rows):
        lines.append("  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())
        if n == 0:
            lines.append("  ".join("-" * w for w in widths))
    return "\n".join(lines)


def show(value) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value)


def as_date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def print_stale(days: int) -> None:
    """Live records whose `updated` is >= days old, and 書類選考中 since applied_date >= days."""
    today = date.today()
    rows = []
    for path in sorted((ROOT / "opportunities").glob("*.md")):
        fm = front_matter(path)
        if fm.get("status") in ("見送り", None):
            continue
        reasons = []
        updated = as_date(fm.get("updated"))
        if updated and (today - updated).days >= days:
            reasons.append(f"updated から {(today - updated).days} 日")
        applied = as_date(fm.get("applied_date"))
        if fm.get("status") == "書類選考中" and applied and (today - applied).days >= days:
            reasons.append(f"書類選考中のまま応募から {(today - applied).days} 日")
        if reasons:
            rows.append([show(fm.get("slug")), show(fm.get("status")), show(fm.get("updated")),
                         show(fm.get("applied_date")), " / ".join(reasons)])
    print(f"## Stale（{days} 日以上動いていない現役案件）")
    print(table(rows, ["slug", "status", "updated", "applied_date", "reason"])
          if rows else "(none)")
    print(f"\n{len(rows)} 件。求人の生死は python scripts/check_liveness.py で確認する")


UNKNOWN = "要確認"
# (treatment key, column label) — the items counted when they are still 要確認.
TREATMENT_ITEMS = (("salary", "年収"), ("fixed_overtime_hours", "固定残業"),
                   ("overtime_actual", "実残業"), ("remote", "リモート"),
                   ("commute_ok", "通勤"), ("health_insurance", "健保"),
                   ("dc", "DC"), ("reemployment_65", "65再雇用"),
                   ("education_req", "学歴"))
CUT_MARK = ("ok", "?", "NG")  # 0 = 満たす / 1 = 要確認 / 2 = 満たさない


def treatment(salary_floor: float | None) -> None:
    rows = []
    for path in sorted((ROOT / "opportunities").glob("*.md")):
        fm = front_matter(path)
        if fm.get("status") in ("見送り", None):
            continue
        t = fm.get("treatment") or {}
        lo, hi = t.get("salary_min"), t.get("salary_max")
        floor = (0 if salary_floor is None
                 or lo is not None and lo >= salary_floor
                 else 2 if hi is not None and hi < salary_floor else 1)
        edu = {"なし": 0, "満たす": 0, "満たさない": 2}.get(t.get("education_req"), 1)
        commute = {True: 0, False: 2}.get(t.get("commute_ok"), 1)
        cuts = (floor, edu, commute)
        fixed = t.get("fixed_overtime_hours")
        fixed_rank = 0 if fixed == 0 else 1 if fixed in (None, "", UNKNOWN) else 2
        unknown = [label for key, label in TREATMENT_ITEMS
                   if (lo is None and hi is None if key == "salary"
                       else t.get(key) in (None, "", UNKNOWN))]
        salary = "?" if lo is None and hi is None else f"{show(lo)}~{show(hi)}"
        sort_key = (2 in cuts, sum(c == 1 for c in cuts), fixed_rank,
                    len(unknown), path.stem)
        rows.append((sort_key, [
            path.stem + ("" if t else " (treatment 未記入)"), show(fm.get("status")),
            "-" if salary_floor is None else CUT_MARK[floor],
            *(CUT_MARK[c] for c in cuts[1:]), show(fixed), salary,
            show(t.get("overtime_actual")), show(t.get("health_insurance")),
            show(t.get("dc")), show(t.get("reemployment_65")), show(t.get("remote")),
            str(len(unknown)), ", ".join(unknown) or "-"]))
    rows.sort(key=lambda r: r[0])
    print("## Treatment（現役案件。足切り → 固定残業なし → 要確認の少なさ）")
    if salary_floor is None:
        print("年収下限 = 未指定（--salary-floor <万円> で足切り列を出す）")
    else:
        print(f"年収下限 = {salary_floor:g}万: ok = 下限で超える"
              " / ? = レンジ次第・不明 / NG = 上限でも届かない")
    print(table([[str(n), *r] for n, (_, r) in enumerate(rows, start=1)],
                ["#", "slug", "status", "年収下限", "学歴", "通勤", "固定残業", "年収(万)",
                 "実残業", "健保", "DC", "65再雇用", "リモート", "要確認",
                 "要確認の項目"]) if rows else "(none)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Pipeline overview.")
    ap.add_argument("--stale", type=int, metavar="DAYS",
                    help="現役案件のうち updated / applied_date から DAYS 日以上動いていないものだけ出す")
    ap.add_argument("--treatment", action="store_true", help="現役案件の待遇比較")
    ap.add_argument("--salary-floor", type=float, metavar="MAN_YEN",
                    help="--treatment の年収足切り（万円）。repo には保存しない")
    args = ap.parse_args()
    if args.stale is not None:
        print_stale(args.stale)
        return
    if args.treatment:
        treatment(args.salary_floor)
        return
    opp_rows = []
    applied = rejected = withdrew = live = 0
    for path in sorted((ROOT / "opportunities").glob("*.md")):
        fm = front_matter(path)
        opp_rows.append([show(fm.get(k)) for k in
                         ("slug", "company", "title", "status", "outcome",
                          "agent_company", "updated")])
        if fm.get("applied_date"):
            applied += 1
        outcome = fm.get("outcome")
        rejected += outcome == "不採用"
        withdrew += outcome == "辞退"
        live += fm.get("status") not in ("見送り", None)
    print("## Opportunities")
    print(table(opp_rows, ["slug", "company", "title", "status", "outcome",
                           "agent_company", "updated"]) if opp_rows else "(none)")
    if opp_rows:
        print(f"\n応募 {applied} 件（うち不採用 {rejected} / 辞退 {withdrew}）"
              f"／進行中 {live} 件／記録 {len(opp_rows)} 件")

    agent_rows = []
    for path in sorted((ROOT / "agents").glob("*.md")):
        fm = front_matter(path)
        agent_rows.append([show(fm.get(k)) for k in
                           ("slug", "agent_company", "status", "introduced_companies")])
    print("\n## Agents")
    print(table(agent_rows, ["slug", "agent_company", "status",
                             "introduced_companies"]) if agent_rows else "(none)")

    company_rows = []
    for path in sorted((ROOT / "companies").glob("*/")):
        research = path / "research.md"
        messages = path / "messages.yaml"
        if not research.exists() and not messages.exists():
            continue
        fm = front_matter(research) if research.exists() else {}
        name = fm.get("name", "-")
        if messages.exists():
            doc = yaml.safe_load(messages.read_text(encoding="utf-8")) or {}
            msgs = doc.get("messages") or []
            per = {s: sum(1 for m in msgs if m.get("strength") == s)
                   for s in ("strong", "partial", "none")}
            company_rows.append([path.name, show(name), str(len(msgs)),
                                 str(per["strong"]), str(per["partial"]),
                                 str(per["none"]), show(doc.get("updated"))])
        else:
            company_rows.append([path.name, show(name), "-", "-", "-", "-", "-"])
    print("\n## Companies（企業メッセージの収集状況）")
    print(table(company_rows, ["slug", "name", "msgs", "strong", "partial",
                               "none", "updated"]) if company_rows else "(none)")

    interview_rows = []
    for path in sorted((ROOT / "interviews").glob("*.md")):
        fm = front_matter(path)
        interview_rows.append([show(fm.get(k)) for k in
                               ("slug", "opportunity", "round", "round_type",
                                "date", "status")])
    print("\n## Interviews")
    print(table(interview_rows, ["slug", "opportunity", "round", "round_type",
                                 "date", "status"]) if interview_rows else "(none)")

    seen_path = ROOT / "opportunities" / "seen.yaml"
    print("\n## Seen (find-opportunities で提示済み・見送り)")
    if seen_path.exists():
        seen = (yaml.safe_load(seen_path.read_text(encoding="utf-8")) or {}).get("seen", [])
        rows = [[show(s.get(k)) for k in ("company", "title", "verdict", "date")]
                for s in seen]
        print(table(rows, ["company", "title", "verdict", "date"]) if rows else "(empty)")
    else:
        print("(no opportunities/seen.yaml yet)")


if __name__ == "__main__":
    main()
