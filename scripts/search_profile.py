"""Load data/search.yaml — the user's target role and area for the sourcing tools.

Keeps the role- and area-specific values (search keywords, job-title patterns,
commute prefectures, extra pass-on reasons) out of the scripts, so the same
tools work for any target role. scripts/validate_data.py checks the file.

Used by scan_watchlist.py (title_patterns), company_treatment.py (commute_prefs)
and funnel_report.py (extra_seen_reasons); find-opportunities reads
search_keywords.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "data" / "search.yaml"
TIERS = ("domain", "treatment")


def load() -> dict:
    """The parsed file, or {} when it does not exist. YAML errors propagate."""
    if not PATH.is_file():
        return {}
    return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}


def title_patterns(profile: dict) -> dict[str, re.Pattern]:
    """{tier: compiled pattern}. treatment = domain patterns + treatment patterns."""
    pats = profile.get("title_patterns") or {}
    domain = list(pats.get("domain") or [])
    if not domain:
        raise SystemExit(f"{PATH.relative_to(ROOT).as_posix()}: title_patterns.domain が空です。"
                         "狙う職種のタイトルを書いてください（setup-profile が作ります）")
    treatment = domain + list(pats.get("treatment") or [])
    return {"domain": re.compile("|".join(domain), re.IGNORECASE),
            "treatment": re.compile("|".join(treatment), re.IGNORECASE)}
