---
name: vet-opportunity
description: Vet a job opportunity (agent 案件 / JD) as a sounding board — research the company, assess fit against the user's career data and positioning, surface risks and the positioning gap, and produce a vetting checklist and interview framing. Use when the user pastes a job posting, forwards an agent's 案件, or asks to analyze/研究/壁打ち a role or company. Writes companies/<slug>/research.md and opportunities/<slug>.md in this repo's format. For generating a tailored CV, use tailor-cv instead.
---

# vet-opportunity

Reproduce a rigorous "壁打ち" (sounding-board) analysis of a job opportunity and
record it in the repo. The goal is a clear-eyed read of fit **and** risk, anchored
to the user's own positioning — not a sales pitch for the role.

> Agent-neutral: this procedure works whether you are Claude or Codex. "Skill" just
> means this document. Use whatever web-search / browsing tools you have.

## Inputs to gather
- **The 案件 / JD**: pasted text, a URL, or an `opportunities/<slug>.md` file.
- **Company name** and **agent / agent company** if known (ask if the JD hides them).
- A **slug** for the company and opportunity (e.g. `acme`, `acme-corporate-it`).

## Read first (the analysis axis)
1. `data/positioning.md` — the user's target, differentiators, must-checks, and
   dealbreakers. **This is the axis for every judgment below.**
2. `data/career.en.yaml` / `data/career.ja.yaml` and `data/profile.*.yaml` — to
   assess requirement coverage and gaps against real history.
3. `data/retirement-plan.md` — **if it exists**, its 足切り conditions are *necessary*
   conditions. Judge in two stages: the financial 足切り decides whether the role is a
   candidate at all, then `positioning.md` ranks it. A role failing a 足切り is 見送り
   however attractive the work is.
4. If a `companies/<slug>/research.md` already exists, update it rather than dup.

## Steps
1. **Company research** — **start with the HERP Career MCP when the company is on HERP**
   (`HERP_Career_MCP_Server`), then fill the rest from the open web.
   - `get_company(slug)` returns the profile **plus the full job list, directors,
     funding history and number-of-employees history** — the 規模・資金・体制 facts this
     skill otherwise has to guess at. The `slug` is the `companySlug` from `search_jobs`,
     and also the slug in a `herp.careers` URL.
   - `get_job(id)` returns the clean JD (salary range, required/preferred skills,
     locations, remote-work type) — prefer it over re-reading rendered HTML.
   - The **full job list** is a signal in itself: what else the company is hiring for
     shows where the money and the org's weight are going.
   - Cite HERP links as Markdown, never raw URLs:
     `https://herp.careers/careers/companies/{companySlug}?utm_source=herp_career_mcp`.
   - ⚠️ **Never call `update_user_career_preferences` from this skill.** It writes to the
     user's live HERP profile; vetting is read-only.
   - **稼働の公的データを先に引く**（日本企業） — `python scripts/company_treatment.py <社名|法人番号>`
     （初回は `--refresh`）。しょくばらぼ・女性活躍DB の平均残業・有休取得率・平均勤続・
     定年／継続雇用を**出典と集計時点つき**で `research.md` に写す。求人票に稼働が書いて
     いなくても、企業単位の値で「残業が読める／読めない」を応募前に分けられる。
     該当なし・未公表は「未公表」と書き、推測で埋めない。平均年収（EDINET）は
     API キーが要るので、有価証券報告書を EDINET 画面で手で見る。
   Then use WebSearch/WebFetch for what HERP does not carry: financials/credit rating,
   the local office's role and strategic weight, precedents of closures / layoffs /
   consolidation, and technology/AI posture. Prefer primary sources; note when only
   secondary sources exist. **Never invent facts or figures** — mark unknowns as
   "要確認". When HERP and another source disagree, **record both and mark 要確認**
   rather than silently picking one.
2. **掲載鮮度と応募導線の確認** — 応募判断の前に、その求人が**今も生きているか**と
   **どこから応募するのか**を確定する。ボードの掲載だけを見て進めると、既に締まった枠に
   出したり、応募できない掲載に時間を使ったりする。
   - **掲載日と最終更新日**を取る（HERP なら `get_job` のメタデータ）。放置期間を出す。
     求人票に日付が無くても、**多くの ATS は機械可読な形で持っている**——
     HRMOS は JSON-LD の `datePosted`、BambooHR は `/careers/<id>/detail` の `datePosted`、
     Workday は `/wday/cxs/…` の `startDate`。取り方は
     `.claude/skills/find-opportunities/SKILL.md`「掲載日の取り方」を参照。
     ⚠️ **Wayback Machine は当てにならない**（ATS の個別ページは未クロールが多く、SPA の一覧は
     シェルのみで求人データが入っていない）。取れないときは「不明」と書き、推測しない。
     ⚠️ 最終更新日は**求人票の本文が編集された日**であって、募集の生死とは別。
   - **一次窓口で生存を確認**する。企業の採用ページに同じ職種が今も載っているか。
     載っていればゴースト求人ではない。
     機械判定は `python scripts/check_liveness.py --url <URL>`（`alive / closed / unknown`。
     **`unknown` は終了扱いにしない** — ブラウザで確認する）。
   - **応募導線を確定**する。ボードから応募できるか（HERP なら
     `companyIsApplicationEnabled`）、できなければ自社採用ページか ATS のどれか。
     確定した窓口を `jd_url` に置き、ボードの掲載はコメントで併記に落とす。
   - **掲載一覧の性格**を見る。全求人を常時掲載している企業の1件と、数件に絞られた
     一覧の1件とでは、掲載の古さの意味が違う。
   - **古さ単独を減点材料にしない。** 使うなら他の検討中案件と同じ物差しで並べる
     （片方だけに厳しく当てない）。残った疑問——この枠はいつから空いているか、
     募集背景（増員 / 欠員 / 再編）は今も有効か——は**確認チェックリスト①に落とす**。
     掲載鮮度は「聞くべきこと」に変換して初めて判断材料になる。
3. **企業メッセージの収集** — while researching, capture the company's **own words**:
   ミッション/ビジョン/バリュー, 行動指針・クレド, 全社 OKR・中期目標, カルチャー,
   代表/CTO メッセージ, 採用ページの「求める人物像」. Record them with sources in
   `companies/<slug>/messages.yaml` (format: `companies/example/messages.yaml`),
   map each to the user's real highlight ids as `evidence`, and set `strength`
   from the evidence count (`strong` ≥2 / `partial` 1 / `none` 0). Quote verbatim
   or leave `quote` empty — never paraphrase into a fake quote. Details and the
   phrasing ceiling: `.claude/skills/align-company-message/SKILL.md`.
4. **Fit analysis** — map JD requirements to the user's career data: what is clearly
   covered, and the **explicit gaps** (e.g. no financial-industry experience). Propose
   how to **bridge** each gap using existing facts (regulated-industry controlled ops,
   ISMS/ISO27001, change management), without fabricating.
5. **Positioning gap** — compare the role's level/autonomy to `positioning.md`'s target
   (e.g. Head of IT vs an Analyst seat under a Manager). State plainly if it is a
   sideways/down move and hypothesize *why the agent proposed it*.
6. **Risk analysis** — structural risks: local-function consolidation/offshore, on-call
   for market/regulatory systems, shadow-IT/governance friction for the user's
   automation style, AI-tooling constraints (approved agentic path vs blocked public AI),
   retention/tenure, employing-entity/severance ambiguity.
7. **Vetting checklist** — instantiate the template below with company-specific items.
8. **Interview framing** — neutral phrasings for sensitive risks; how to bridge gaps;
   and the reminder to **sell the judgment layer, not the AI tool** (avoid a
   "can't work without Claude" framing — reframe as "governed value creation").
   Run `python scripts/company_message_fit.py --company <slug>` and fold its output in:
   messages with `strength: strong/partial` give the vocabulary to echo (partial only
   with a limiting qualifier), and messages with `strength: none` become **逆質問**
   instead of claims.
9. **Optional (if requested)** — draft agent questions (leveling check + ask for a
   higher-level seat) and interview-answer starters.
10. **Write files** — create/update:
   - `companies/<slug>/research.md` — front-matter (slug, name, industry, size,
     website, updated, sources) + 概要 / 拠点の位置づけ・存続リスク / AI 活用状況 /
     企業メッセージ（要約 + `messages.yaml` へのリンク）/ 本人経歴との相性 /
     ポジショニングのギャップ / 関連案件 `[[...]]`.
   - `companies/<slug>/messages.yaml` — the structured company messages from step 3.
   - `opportunities/<slug>.md` — front-matter (slug, company, title, agent,
     agent_company, status, outcome, closed_reason, closed_date, employment, location,
     salary, report_line, team_size, jd_url, applied_date, cv, updated)
     + ポジション概要 / 求める経験 / 魅力 /
     懸念・リスク / 確認チェックリスト / 面接での聞き方メモ / 判断軸 / 選考ログ.
   - **`treatment:` を埋める**（同じ front-matter 内、任意）。本文に書いた事実だけを転記し、
     根拠の無い項目は `要確認`（`salary_*` は空）。語彙は AGENTS.md §6、書式は
     `opportunities/example.md`。書いたら
     `python scripts/list_pipeline.py --treatment --salary-floor <万円>` で現役案件の中の位置と、
     次に確認すべき項目（要確認の列）を見る。
   Use `companies/example/research.md` and `opportunities/example.md` as the
   reference format.
11. **Report** — summarize fit, the top risk, the positioning read, and the decision
   axis; then point to the files written. If the user is moving forward, hand off:
   **tailor-cv** for the application, **prep-interview** once a round is scheduled.

## 確認チェックリスト テンプレート（案件ごとに具体化）
1. **案件・エージェントの素性**: 直接取引か二次請けか / 紹介実績 / 「後任」の裏取り / 年収内訳 /
   **この枠はいつから空いているか・募集背景（増員 / 欠員 / 再編）は今も有効か**（掲載鮮度の確認から）。
2. **雇用主体**: 契約先法人格 / 退職金の有無 / 社保・DC・福利厚生。
   **健康保険の種類は個別項目として確認する**（組合健保 / 協会けんぽ）。「社会保険完備」の
   記載で済ませない — 保険料率・付加給付・健診や保養の補助で手取りが変わる。自分の足切り
   基準は `data/positioning.md` の Must-check（財務の軸を使っているなら
   `data/retirement-plan.md` の条件も）に書いておき、案件ごとに 1 項目ずつそこへ照らす。
3. **拠点・機能の存続リスク**: 集約・オフショア計画 / アウトソース置換 / redundancy 条件。
4. **ポジションの実態**: JD 記載の裏取り / オンコール頻度 / 少人数のカバー体制。
5. **成長ストーリー**: 昇格の器 / 歴代在籍年数・離任理由 / 評価の裁量。
6. **相場観**: 提示年収の根拠（自走責任 / 採りにくさ / みなし残業込みか）。
7. **AI 環境（agentic × 社内文脈）**: 公認グラウンディング経路 / データ分類ごとの投入可否 /
   自前エージェントの可否 / AU/APAC 格差 / 承認リードタイム / 運用職が対象か。

## Rules
- **Anchor to `positioning.md`.** Every fit/risk/decision statement should tie back to
  the user's target, differentiators, must-checks, or dealbreakers.
- **No fabrication.** Company facts come from cited web sources (mark 要確認 when
  unknown); fit claims come only from data in `data/`. Company messages are quoted
  verbatim with a source, and their `evidence` is limited to real highlight ids —
  `python scripts/validate_data.py` enforces both.
- **企業メッセージに寄せるのは語彙まで。** A value the user cannot back up
  (`strength: none`) must never be turned into a claim about them; it becomes a
  question for the interview.
- **Balanced, not promotional.** Name downgrade/level risks and tail risks explicitly;
  the value is honesty, not encouragement.
- Keep the employing-entity, salary breakdown, and consolidation risk as first-class
  checklist items — these are where offers to foreign-capital / small local offices bite.
- Set the opportunity `status` to `検討中` unless the user says otherwise (vocabulary:
  AGENTS.md §6 — `検討中 / 応募前 / 書類選考中 / 面接中 / 内定 / 見送り`), and link
  company↔opportunity via front-matter and `[[...]]`.
- **見送りにするときは理由を `status` に書かない。** `status: 見送り` はそのままに、
  `outcome`（`未応募` / `不採用` / `辞退`）・`closed_reason`（一行）・`closed_date` を
  埋める。応募前に自分で落としたのか、応募して落とされたのかを混ぜないための分離で、
  `scripts/list_pipeline.py` の応募後の歩留まりがこれで数えられる。経緯は選考ログへ。
  `python scripts/validate_data.py` が強制する。
