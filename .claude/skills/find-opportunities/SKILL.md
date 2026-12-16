---
name: find-opportunities
description: Source new job openings that match the user's positioning — search job boards, ATS pages and (when connected) the HERP Career or LinkedIn MCP, filter out noise, and produce a positioning-ranked shortlist. Use when the user asks to find/search/探す new 求人 or 案件, scan job boards, or wants "よさげな求人" surfaced. This is the top of the funnel: hand promising hits to vet-opportunity for a full 壁打ち, and to tailor-cv for a CV. For vetting a single already-found role, use vet-opportunity instead.
---

# find-opportunities

Source and shortlist job openings that fit the user's own axis — **not** whatever
a feed pushes. The output is a ranked shortlist tied to `data/positioning.md`, with
a clean primary link per role, ready to hand to `vet-opportunity`.

> Agent-neutral: this procedure works whether you are Claude or Codex. "Skill" just
> means this document. Use whatever web-search / browsing tools you have.

## Read first (the axis)
1. `data/positioning.md` — target "form", differentiators, compensation anchor,
   must-checks, and **dealbreakers**. Every include/exclude decision ties back here.
   The salary floor and the commute/remote constraint written there are the two
   filters that cut the most noise — apply them at the source, not at the end.
2. `data/retirement-plan.md` — **if it exists**, its 足切り conditions are hard filters
   applied *before* ranking: a role that fails one is not a candidate, however well it
   fits the axis. Its 順位付け conditions are tie-breakers in the scoring step.
3. `data/search.yaml` — the user's **search keywords**, the job-title patterns for the
   watchlist scan, and the commute prefectures. Build every query from
   `search_keywords` (several narrow queries, one keyword each) rather than from the
   examples in this document, which use the sample persona's corporate-IT role.
4. Run `python scripts/list_pipeline.py` — one-shot view of existing opportunities,
   agents' `introduced_companies`, and `opportunities/seen.yaml` (roles already
   surfaced/passed on). Use it to **dedupe**: don't re-surface roles already
   introduced, applied to, 見送り, or previously shown in a shortlist.
   滞留の棚卸しは `python scripts/list_pipeline.py --stale 30` → `python scripts/check_liveness.py`
   （`unknown` は終了扱いにしない）。

## Sources & how to use them

The layers below do **not** overlap much: a board-only search misses the companies
that publish through an ATS, and an ATS-only search misses the ones that only sit on
a board. Run several layers per session and record which ones you ran, including the
ones that returned **zero** — a 0 is information, not a failed search.

The URL shapes and per-site quirks below were probed in **2026-08** against a Japanese
corporate-IT search. If one has moved, find the current one rather than silently
dropping the source. The keywords in the examples (情報システム, コーポレートIT …) are
the sample persona's; substitute the user's `search_keywords` from `data/search.yaml`
and keep the retrieval mechanics.

### HERP Career MCP (primary, when connected) — structured, ad-free
Small startups are buried under promoted ads on the big platforms but are exactly
what HERP indexes. When the `HERP_Career_MCP_Server` tools are available, **use them
before scraping board HTML** — they return structured fields instead of rendered pages.

- `search_jobs(...)` → companies (each with a few representative jobs) + pagination.
  Useful filters: `keyword`, `jobRoleIds`, `prefCodes` / `cityCodes`, `employeeRanges`,
  `remoteworks`, `salary`, `employmentTypeId`, `sort`, `page`, `limit`.
  Map the axis onto the filters (`salary` = the floor from `positioning.md`,
  `employeeRanges` = the org-size band, `remoteworks` / `prefCodes` = the commute
  constraint), and run **several narrow queries** rather than one broad one, then
  merge and dedupe.
- `get_job(id)` → full JD: salary range, **required/preferred skills**, locations,
  remote-work type, company info. Pull this for every candidate you intend to
  shortlist — never rank on a search snippet alone.
- `get_company(slug)` → company profile **plus the full job list, directors, funding
  history and number-of-employees history**. This answers the 規模・資金・体制
  questions board HTML hides, and `vet-opportunity` reuses it (see that skill's step 1).
- **Links must be Markdown, never raw URLs** (the MCP requires this):
  求人 `https://herp.careers/careers/companies/{companySlug}/jobs/{id}?utm_source=herp_career_mcp`,
  企業 `https://herp.careers/careers/companies/{companySlug}?utm_source=herp_career_mcp`.
- `get_user_profile()` is read-only; use it to cross-check what HERP knows about the
  user. **`data/positioning.md` remains the axis** — if they disagree, the repo wins
  and the gap is worth mentioning.
- ⚠️ **`update_user_career_preferences` writes to the user's real HERP account** and can
  trigger 面談オファー from companies. Treat it as an outward-facing action:
  **never call it on your own initiative.** Only when the user explicitly asks — and
  then `get_user_profile()` first, merge rather than overwrite, show the exact text,
  and get an explicit 「保存してよいですか?」 yes.

### Watchlist — company-first scan (`data/watchlist.yaml` + `scripts/scan_watchlist.py`)
Keyword search only finds what is *titled* with the user's keywords. Companies in the
target domain often post the same role under another name (a 情シス role as
**"IT Systems Manager"**, **"IT担当"** or **"IT Administrator"**), so they surface only
by accident. The watchlist goes company-first: a curated list of on-domain companies
with their **primary ATS page**, scanned for role-shaped titles. The title patterns are
`title_patterns` in `data/search.yaml` (`domain`, plus `treatment` as a wider net for
`tier: treatment` companies). When a scan misses a role because the company used yet
another title, add that title to `title_patterns.domain`.

```bash
python scripts/scan_watchlist.py            # パターンに当たる掲載だけ。★既知 = opportunities/ か seen.yaml にあるタイトル
python scripts/scan_watchlist.py --all      # 全タイトル（デバッグ）
python scripts/scan_watchlist.py --only <slug>,<slug>
python scripts/scan_watchlist.py --tier treatment
python scripts/scan_watchlist.py --diff     # 前回の --diff 実行からの新着／消えたタイトルだけ（状態は .cache/、git 管理外）
```
- Run it **every time** the watchlist is non-empty, right after the HERP MCP queries.
  It is read-only.
- `ats: herp` / `hrmos` entries yield clean titles + job URLs. So do `lever` / `greenhouse` /
  `recruitee`, which are read through their public JSON APIs (their pages render
  client-side, so an `html` entry pointing at them — or at a company page that only links
  to them — finds **nothing**). When adding a company, follow its careers-page links to
  the real ATS and register that. `ats: html` entries are a regex over page text, so a hit
  is a **snippet** — open the page before ranking. A page with almost no visible text is
  reported as **取得不可・手動確認**, never silently as 該当なし.
- HERP-hosted hits: pull the full JD with `get_job(id)` (the id is the last path segment
  of the printed `herp.careers/v1/<slug>/<id>` URL) and `get_company(slug)` as usual.
- **Adding a company**: put the *primary* careers page (HERP Hire `herp.careers/v1/<slug>`,
  `hrmos.co/pages/<slug>/jobs`, `jobs.lever.co/<site>`, `boards.greenhouse.io/<board>`, a
  Recruitee domain, or — only if none of those — the company's own page as `html`),
  `curl` it for a 200 first, then run `python scripts/validate_data.py`
  (`check_watchlist`). Candidates come from domain-specific company directories, agents'
  `introduced_companies`, vet-opportunity research, and `company_treatment.py --candidates`
  (`tier: treatment`, see below). Respect the dealbreakers in `positioning.md` when adding.

### Public treatment data — 企業単位の稼働データ（`scripts/company_treatment.py`）
求人票から読めない「稼働」（実残業・有休・勤続）を、**企業単位の公的データ**で先に絞る。
残業や働き方が `positioning.md` / `retirement-plan.md` の軸に入っているときに使う。

```bash
python scripts/company_treatment.py --refresh        # 一括データを .cache/company_treatment/ に落とす（git 管理外・数十秒）
python scripts/company_treatment.py <社名|法人番号>    # 値ごとに出典・集計時点を付けて返す
python scripts/company_treatment.py --candidates     # 本社 = search.yaml の commute_prefs（--prefs で上書き）／平均残業 ≤ 20h／従業員 ≥ 1000
```

| ソース | 可否 | 取得方法・利用条件 | 使える項目 |
| --- | --- | --- | --- |
| しょくばらぼ（厚労省 職場情報総合サイト） | **可** | CSV 一括 `shokuba.mhlw.go.jp/shokuba/utilize/download010?lang=JA`（ZIP・Shift_JIS・約 50MB）。案内ページは `/shokuba/utilize/utilize010.do`。`/shokuba/opendata` は直接アクセス禁止を返す（入口ではない） | 平均残業時間（法定時間外＋休日）・月平均所定外労働時間・60h 超の人数・有休取得率／日数・正社員の平均継続勤務年数・平均年齢・定年／継続雇用上限・再雇用の実績・採用ページ URL。**集計時点の列は無い**（企業の公表値） |
| 女性の活躍推進企業データベース（厚労省） | **可** | オープンデータ `positive-ryouritsu.mhlw.go.jp/positivedb/opendata/download_nb.html?w=99`（全企業・ZIP・UTF-8・約 11MB）。政府標準利用規約 2.0（出典明記・加工の旨を記載） | 平均残業時間・有休取得率・市場区分・**データ集計時点**・最終更新日 |
| EDINET（有価証券報告書） | API キー必須 | API v2 は `Subscription-Key` 必須（無しで 401）。給与・勤続は書類本体（XBRL）にしかない。キー登録は利用者の判断 | 平均年間給与・平均勤続年数・退職給付（DB/DC）。キーが無ければ EDINET 画面で手で見る |
| gBizINFO（経産省） | トークン必要 | API・一括ダウンロードともアクセストークン登録が必要。職場情報はしょくばらぼと同源なので優先度は低い | — |
| 各社の採用ページ・統合報告書 | 手動 | 健保組合名・定年／再雇用・DC は企業ごとに書き方が違う。vet 時に一次情報で確認する | — |

- **数値は「公表値」であって実態の保証ではない。** 範囲（正社員／その他）と集計時点を
  必ず一緒に読む。「その他」範囲は非正規を含み低く出やすい。**0h** の申告は未入力・
  誤入力の可能性が高く、候補にしない（`--min-overtime` で落とせる）。
- **平均年収では絞れない**（EDINET 未接続）。年収の足切りは求人票・有報で個別に行う。
- 抽出結果から現職・避けたい企業を除く（`--exclude` は社名の正規表現。資本系列の列は無い）。
- 抽出した企業は watchlist の `tier: treatment` 層に `corp_no`（法人番号）つきで入れる
  （下記 Watchlist）。数値は watchlist に重複して書かず、`company_treatment.py <corp_no>` で引く。

### B1. Role-specific job boards
Use web search / fetch. Ask, per posting, for: company, title, location, salary if
shown, remote/出社 policy, and the **business domain**.
- **HERP Careers (HTML)** — `https://herp.careers/careers/jobs?job-role-ids=<role>`
  (fallback when the MCP is not connected).
- **SYNCA** — corporate/back-office board. ⚠️ As of 2026-08, `synca.net` /
  `candidate.synca.net` refused both curl and browser navigation; only WebSearch
  snippets are reachable. Chase anything interesting to the company's own page.
- 日経転職版 (startup filter), コトラ (ハイクラス), plus any domain-specific board.

### B2. ATS cross-search via `site:` — reaches what the boards do not index
Talentio / HRMOS / Jobcan have **no public cross-search** (`hrmos.co/pages/search`
is 404, `recruit.jobcan.jp/search` is 400). Hit the per-company pages through
**WebSearch `site:` queries** instead:
- `site:open.talentio.com <役割キーワード>` / `site:hrmos.co <役割キーワード>` /
  `site:recruit.jobcan.jp <役割キーワード>`
- English / foreign-capital roles: `site:boards.greenhouse.io <role> Japan` /
  `site:jobs.lever.co <role> Tokyo`
- **リクルートダイレクトスカウト** — `site:directscout.recruit.co.jp <役割キーワード>`.
  The job pages (`directscout.recruit.co.jp/job_descriptions/<id>`) read **without a login
  via curl** and show the company name, salary range, duties and requirements — agency
  postings that would otherwise be anonymous become scorable. The list-search URL is 404,
  so `site:` is the only entry point.
- **engage（エン）** — `site:en-gage.net <役割キーワード>`. A free ATS, so it carries
  **small companies that are on neither HERP nor HRMOS**; salary is shown. Check the
  headcount — many are very small.
- **Notion 採用ページ** — `site:notion.site <役割キーワード> 採用`. Small startups often
  publish careers pages on Notion; WebFetch may get no body (JS-rendered), so open hits
  with a browser tool.

This layer is where the roles that appear on **no board at all** come from — in the
2026-08 run it was the only source for several well-funded startups. Always open the
JD itself for title, salary and 出社頻度; **never rank on the search snippet**. The
retrieval differs per ATS, and getting this wrong looks like "the page is empty":
- **Talentio does not work with WebFetch.** The page is fully client-rendered and
  WebFetch returns little more than the logo. The JD is embedded in the HTML as
  **escaped JSON**: fetch with curl → `html.unescape` → pick out the
  `"name":"…","value":"…"` pairs. Salary, location, work style, requirements and
  benefits all come back keyed.
- **HRMOS reads fine with WebFetch.**
- **Jobcan search snippets go stale.** Postings 404, and a role the snippet implies
  may not exist at all — **confirm on the company's own job list** before shortlisting.
- **Greenhouse / Lever carry very few Japan-based corporate roles.** Lowest priority.
- ⚠️ **`site:` snippets are stale across the board.** In one 2026-09 run, all 11 Talentio /
  HRMOS / Jobcan hits turned out to be 「募集終了」 or 404. A hit only says "this company
  has hired for this role before" — **confirm on the company's own job list**, and if the
  role exists, treat the company as a watchlist candidate.

### B3. Public listings of foreign-capital recruiting agencies — off by default
Probed in 2026-08 and **structurally unusable** for this workflow: the large agency
sites either list every role under an anonymised employer label, render the list only
via JS, or return 403 to fetching. ⚠️ A posting whose employer is hidden cannot be
scored on **any** axis, and long-running anonymous listings are often
母集団形成 (pipeline-building) rather than a real opening. Run this layer **only when
the user explicitly asks** to target that market; otherwise spend the time on B2/B4.

### B4. English-language boards in Japan — salary and remote are usually stated
- **TokyoDev** — `https://www.tokyodev.com/jobs?q=<keyword>`
- **Japan Dev** — `https://japan-dev.com/jobs?tag=<tag>`

Their value is that most listings state a **salary range and a remote policy**, so the
floor and the commute constraint can be applied on the first pass. They are dev-heavy,
though — a 0 for a non-dev role is normal, not a failure.
- **TokyoDev: the list reads with WebFetch, but job detail pages sit behind
  Cloudflare (403, curl included)** — open details with a browser tool, and only for
  candidates that already survived the list-level filter.
- **Japan Dev: both list and detail read with WebFetch.**

### B5. Aggregators — leftover check only
- **求人ボックス** — `https://求人ボックス.com/{キーワード}の仕事` (percent-encode the host).
- **Indeed** — `https://jp.indeed.com/jobs?q={キーワード}&l={勤務地}` (percent-encode). The
  list answers curl with 200; detail pages may hit bot protection, so go to the company's
  primary window for details.
- **マイナビ転職** — `https://tenshoku.mynavi.jp/list/kw{キーワード}/p13/` (`p13` = 東京都).
  List and detail are public with salary; mostly large / mid-size operating companies —
  a layer that does not overlap with the B2 ATSs.

Noisy and duplicated: run it **after** B1–B4 as a "did we miss anything" pass, and
still trace every hit back to a primary source before shortlisting. Wantedly / Green
are off by default because **most postings hide salary**, which disables the floor
filter (use them only on explicit request).

### LinkedIn MCP (complementary) — only when the MCP is connected
- ⚠️ **This repo ships no LinkedIn setup, on purpose.** There is no official LinkedIn MCP
  server; third-party ones are mostly scrapers, and using one may violate LinkedIn's terms
  of service and put the user's account at risk. Do **not** recommend or install one — if
  the user connects a tool themselves, that call (and its risk) is theirs. Everything
  below applies only once such a tool is already connected.
- `search_jobs(keywords, location, ...)` → a page **plus `job_ids`**.
  ⚠️ **The result list is ad-polluted**: the top rows are almost always
  「プロモーション」 (promoted big-company ads). Do **not** treat them as the best
  matches. In the 2026-08 run, a role-specific Tokyo query returned **11 rows that were
  all promoted and all unrelated** (kitchen, night shift, executive assistant) and
  **zero organic hits** — an empty LinkedIn pass is normal.
- Scan the returned `job_ids` / titles, pick the **organic, on-axis** ones, and call
  `get_job_details(job_id)` for the **clean full JD**, company size/industry and the
  hiring contact.
- **Keyword tips** (the JP index is weak on colloquial / compound terms):
  prefer **single tokens** over two-word ANDs and slang; add **English role-level
  terms** (`Head of IT`, `Corporate Engineer`, `IT Manager`).
- **Never enter credentials yourself.** If sign-in is required, ask the user to do it,
  then retry the same call.

## Steps
1. **Frame the search** from `positioning.md` (form, domain, salary floor, commute/
   remote, dealbreakers). State the query set you'll run.
2. **Run the searches**, in this order of yield:
   1. **HERP Career MCP** — several narrow `search_jobs` queries, then `get_job` on the
      on-axis hits. Skip only if the MCP is not connected.
   2. **Watchlist scan** — `python scripts/scan_watchlist.py` (when `data/watchlist.yaml`
      has entries). Company-first; catches on-domain roles whose title is not the keyword.
   3. **B1 → B2 → B4** (boards → ATS `site:` search → English-language boards).
      B2 and B4 do not overlap with the MCP layer, so they matter most on a thin run.
   4. **LinkedIn MCP** in parallel if it is connected (`get_job_details` only for
      on-axis `job_ids`).
   5. **B5** as the final leftover check. **B3** only on explicit request.
   Record which sources you ran and what each returned, **including the zeros**.
3. **Dedupe** against the `list_pipeline.py` output (introduced companies, existing
   opportunities, and `seen.yaml`) **and `opportunities/archive/`** — the pipeline view does
   not list archived records, so grep the archive by company name too (a re-published
   posting of an archived role is easy to re-surface by mistake).
4. **Apply the mechanical cut-offs below first**, then **score against positioning** and rank. For each candidate note: domain fit, role
   "form" (owner vs helpdesk/analyst vs people-manager), which differentiators it uses,
   salary vs the user's floor, commute/remote, and any dealbreaker hit.
5. **Report a shortlist** — strongest-first, grouped, each with a **clean primary link**
   and a one-line why/risk.
6. **Hand off** — offer to run `vet-opportunity` on the top pick(s) and `tailor-cv`
   once a target is chosen.

## JD を開いたら最初に当てる機械的足切り
`seen.yaml` の見送り理由の大半は、JD 本文だけで判定できる機械的な条件になる。
**順位付け（Step 4）より前に**、次の順で当て、1 つでも該当したら即見送り:
1. **学歴要件** — 応募資格の学歴欄（「大卒以上」等）を `data/education.*.yaml` と照合する。
   満たさなければ書類で機械的に落ちる。大手の求人に多い。
2. **年収レンジと固定残業／裁量労働の内包** — レンジが `positioning.md` / `retirement-plan.md`
   の下限を満たすか。固定残業・みなし残業・裁量労働手当が含まれる提示は**その分を引いて**
   判定する。年収の記載が無ければ「要確認」。
3. **勤務地／出社** — 通勤圏・出社頻度・客先常駐を `positioning.md` の Dealbreakers で判定。
4. **必須要件の未充足** — 必須要件を `data/career.*.yaml`・`data/skills.yaml` の事実で
   満たすか（特定資格・特定製品の実務・年数など）。満たさない必須要件があれば機械的に落ちる。

該当して見送ったものは、`seen.yaml` の `reasons`（`education` / `salary_floor` /
`fixed_overtime` / `location` / `onsite` / `requirement_gap` …）に付けて残す。

## 掲載日の取り方（求人票に日付が無いとき）

「この枠はいつから空いているか」は `vet-opportunity` の確認チェックリスト①の中身であり、
**古い＝終了ではない**が、**1年開いている枠は聞くべきことが変わる**。
求人票に掲載日が無くても、多くの ATS は機械可読な形で持っている。

**⚠️ Wayback Machine は当てにならない**（2026-08 に実測）:
- ATS の個別求人ページ（BambooHR・HRMOS）は**スナップショットが 0 件**のことが多い。
- SPA の一覧ページはスナップショットがあっても**中身はシェルだけ**で、求人データが入っていない。
- そもそも Wayback が答えるのは「いつアーカイブされたか」であって「いつ募集が開いたか」ではない。
  **無いことは何の証明にもならない**（クローラが来ていないだけ）。

代わりに、**この順で当てる**:

1. **求人票の明示** — "Posted Date" を表示する採用サイトもある。まずページを見る。
2. **JSON-LD の `datePosted`**（Google しごと検索向けの構造化データ）。HRMOS・HERP・
   Talentio・Ashby などが出している。curl して grep するだけでよい:
   ```bash
   curl -sL "https://hrmos.co/pages/<company>/jobs/<id>" | grep -o '"datePosted"[^,]*'
   ```
   `python scripts/check_liveness.py --url <URL>` も同じ値を `posted` 列に出す。
3. **ATS の JSON API** — BambooHR は `/careers/<id>/detail` が `datePosted` を返す
   （`curl -sL -H "Accept: application/json" "https://<company>.bamboohr.com/careers/<id>/detail"`、
   `/careers/list` で全求人）。Workday は `/wday/cxs/<tenant>/<site>/job/<path>` が `startDate`、
   Lever は `api.lever.co/v0/postings/<site>/<id>` の `createdAt`、Greenhouse は
   `boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>` の `first_published`。
4. **取れないこともある** — JSON-LD も API も日付を持たない採用サイトはある。その場合は
   「不明」と書き、面接で聞く。**推測で「新しい」「古い」と書かない。**

⚠️ `datePosted` は **ATS が記録した初回公開日**であって、「ずっと開いていた」のか
「一度閉じて再掲したか」は区別できない。経過期間は**そのまま減点にせず、チェックリスト①の
質問に変換する**——「この枠はいつから空いていますか」「募集背景（増員／欠員／再編）は今も有効ですか」。

## Rules
- **Anchor to `data/positioning.md`.** Rank by "can the user keep building here" — not by
  brand, apply-ability, or title. Drop dealbreaker roles or flag them explicitly.
- **No fabrication.** Company/role facts come from the JD or cited board pages. Mark
  unknowns (salary, level, team size) as **要確認** — don't guess.
- **A posting with no employer name cannot be scored.** Say so and park it, rather than
  ranking it on the agency's blurb.
- **Balanced, not promotional.** Name the level/comp/structural risk next to the appeal.
- **Dedupe** so the user isn't shown roles already introduced/applied/見送り.
- **Prefer the primary application route as the link.** Use the window the user can
  actually apply through (company careers page / ATS) over a board listing. A board's
  "last updated" is the day the posting text was edited, **not** proof that the opening
  is alive or dead — so don't call an old posting closed, or a fresh one live.
  Confirming freshness and the application route is `vet-opportunity` step 2;
  here, **don't state as settled what you have not settled**.
- **Read-only sourcing.** Do **not** apply, save, or message a recruiter on the user's
  behalf — surface the link and let the user act. (Sign-in is the user's too.) This
  includes **`update_user_career_preferences`**, which edits the user's live HERP
  profile: explicit request + shown text + explicit consent, or not at all.
- This skill **finds and ranks**; it does not write repo files, with two exceptions.
  (a) `data/watchlist.yaml`: when a run turns up an on-domain company that is not yet
  listed (from a board hit, an agent's introduction, or a vet), add it — primary ATS URL,
  curl-verified — so the next scan covers it. (b) `opportunities/seen.yaml`:
  after the user reacts to the shortlist, append the roles they pass on (and, if they
  want, the surfaced-but-parked ones) so later runs don't re-surface them:
  ```yaml
  seen:
    - { company: 株式会社◯◯, title: 情報システム, url: https://…, date: 2026-01-01, reasons: [fixed_overtime, salary_floor], verdict: 見送り（固定残業45h込みで足切り未満） }
    # reasons: 見送りの理由コード（複数可）。語彙は scripts/funnel_report.py の SEEN_REASONS。
    # verdict の文面に書いた理由だけを付け、書いていない理由は推測しない（本人判断なら user_ng）。
    # source:（任意）herp / watchlist / talentio / hrmos / directscout / linkedin / mynavi / agent / other。
    # URL から判定できるもの（herp・hrmos・talentio・linkedin 等）は省略してよい。
    # ⚠️ URL にクエリ文字列（`?`）が入るときは必ずクォートする。`{...}` のフロー形式では
    # `?` が YAML の予約文字なので、裸で書くと **ファイル全体がパース不能**になる。
    - { company: 株式会社△△, title: 社内SE, url: "https://example.com/job.phtml?job_code=1", date: 2026-01-01, verdict: 見送り }
  ```
  Then run `python scripts/validate_data.py` — its `check_seen` verifies the syntax,
  the required fields, the date format and the reasons/source vocabulary (and warns
  when a 見送り entry has no reasons). A broken `seen.yaml` fails silently otherwise:
  nothing reads it until the next run, which then loses the whole dedupe log.
  Records proper are created by `vet-opportunity` (companies/opportunities) and
  `tailor-cv` (selection/CV).
