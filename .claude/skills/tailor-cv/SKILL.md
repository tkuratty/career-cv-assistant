---
name: tailor-cv
description: Generate a job-tailored CV (Japanese 職務経歴書 or English resume) from this repo's structured career data. Use when the user provides a job description / JD, points to an opportunities/<slug>.md file, or asks to build or customize a CV for a specific role or 案件. Produces a selection.yaml plus Markdown/PDF/docx via scripts/build_cv.py.
---

# tailor-cv

Turn a job description into a tailored CV by **selecting and reordering** existing
career highlights — never by inventing new facts.

> Agent-neutral: this procedure works whether you are Claude or Codex. "Skill" just
> means this document.

## Inputs to gather
- **JD source**: pasted text, a URL, or an `opportunities/<slug>.md` file.
- **Language**: `ja` (職務経歴書) or `en` (resume). Ask if unclear.
- **Formats**: default `md,pdf,docx`. Confirm if the user only needs some.
- **Output slug**: derive from the opportunity/company (e.g. `acme-senior`).

## Steps
1. **Read the career data**: `data/career.ja.yaml` and `data/career.en.yaml`
   (same `id` scheme across both) and `data/skills.yaml`. Each highlight has
   language-neutral `tags`.
2. **Score & select**: match the JD against `highlights[].tags` and text.
   Choose the most relevant positions and highlights, and order them
   strongest-first. Drop weak/irrelevant highlights rather than padding.
3. **Read the company's messages** (if `companies/<slug>/messages.yaml` exists):
   ```
   python scripts/company_message_fit.py --company <slug> --lang <ja|en>
   ```
   This tells you which of the company's values/OKR/行動指針 the user's history
   actually backs, and the phrasing ceiling for each. Prefer highlights that back a
   `strong`/`partial` message when two candidates are otherwise equal. If the file
   does not exist and the user wants this alignment, run **align-company-message**.
4. **Draft a summary**: write a `summary_override` (1–3 sentences) aimed at this
   role, and — for `ja` — optionally a `self_pr_override` replacing the profile's
   default 自己PR, using only facts already present in the data. You may borrow the company's
   **vocabulary** from messages with `strength: strong` (assertive) or `partial`
   (only with a limiting qualifier — 「小規模ながら」「〜の範囲で」). Never write
   toward a message with `strength: none`, and never add evaluative words
   (主導・全社・大幅) that `data/` does not support.
5. **Write the selection file** to `cv/output/<slug>/selection.yaml`:
   ```yaml
   name: acme-senior
   lang: ja                       # informational; pass --lang to the script
   summary_override: |
     決済基盤のテックリードとして…（この案件向けに調整）
   self_pr_override: |
     …（任意。ja テンプレートの「自己PR」セクションを差し替える。
     省略すると data/profile.ja.yaml の self_pr がそのまま出る）
   positions:
     - id: acme-senior-eng
       highlights: [acme-cost-reduction, acme-team-lead]   # subset + order
     - id: globex-backend
       highlights: [globex-microservices]
   ```
   Omit `positions` to include everything in default order; omit a position's
   `highlights` to keep all of that position's highlights.
6. **Validate & build**:
   ```
   python scripts/validate_data.py --selection cv/output/<slug>/selection.yaml
   python scripts/build_cv.py --lang <ja|en> \
       --selection cv/output/<slug>/selection.yaml --formats md,pdf,docx
   ```
   The validator catches unknown position/highlight ids (typos) before the build.
7. **Report**: show which highlights were chosen and why they fit the JD, and
   list the generated files under `cv/output/<slug>/`.

## 提出前チェックリスト（build 後・本人が提出する前に通す）

書類選考で落ちる原因の多くは、CV の中身ではなく JD との**対応の見えにくさ**にある。
各項目の結果を `opportunities/<slug>.md` の「選考ログ」に残す（✕ があれば理由も）。

1. **必須要件ごとに CV の該当行を指せるか。** JD の必須・業務の中核を 1 行ずつ列挙し、
   生成した `*.md` の行番号を対応表にする。「いずれか」「複数」の構造も確認する。
2. **満たせない必須要件があるなら、応募しない判断を本人に促す。** 書面で補う文を足さない。
   JD に代替可の但し書きがある場合だけ、その旨を添えて本人に判断を返す。
   落ちた応募で毎回未充足だった要件があれば、それを本人の記録（例: `data/positioning.md`
   の注意書き）に残し、次の案件で先に当てる。
3. **職務要約が JD の語彙で書かれているか。** JD の業務・必須の名詞を CV で全文検索し、
   事実がある経験を別の語で呼んでいないか確認する（例：JD「IDaaS」⇔ CV「SSO／ID プロビジョニング」）。
   事実の無い語は借りない。
4. **冒頭 1/3（職務要約＋直近の職歴）に、必須要件への回答が出ているか。** 日本語テンプレートの
   自己PR は末尾に出るため、JD 固有の答えを自己PR だけに置かない。
5. **年数・運用の長さを問う要件に、期間が事実で読めるか。** 要件の年数と該当職歴の在籍期間を
   突き合わせる。年数を丸めて主張しない。届かないなら 2. と同じく応募判断に回す。
6. **職位の期待（リード・1人目・立ち上げ・マネジメント）と、CV で示せる役割に差がないか。**
   役割を格上げして埋めない。差があるなら本人に返す。
7. **否定形の開示（「〜はありません」「保有していません」）を書面に置くか、本人に確認したか。**
   不記載は誇張ではない。置く場合は理由を選考ログに残す。
8. **正本で廃止・修正した表現が残っていないか。** `selection.yaml` の `summary_override`／
   `self_pr_override` は data/ の更新に追従しない。古い件数・丸めた年数などが残っていないか、
   override と生成物の両方を見る。
9. **提出した版を記録したか。** 提出後に再ビルドすると提出版が上書きされる。
   提出時点のコミットを選考ログに書く。

## 任意の派生成果物（求められたときだけ）

Some applications need prose the CV doesn't hold. Write these next to the CV in
`cv/output/<slug>/` so they stay tied to the version of the CV that was submitted.

- **`motivation.ja.md` — 志望動機・自由記述.** Open the file with a note recording
  **which vocabulary you borrowed and which you did not**: only messages the
  `company_message_fit` report marks `strong` may be echoed assertively, `partial`
  needs a limiting qualifier, and a `strength: none` message must be named as
  deliberately *not* echoed. Making that ceiling visible inside the deliverable is what
  stops the next edit from quietly crossing it. Offer a couple of lengths if the form's
  character limit is unknown.
- **`application-form.md` — 応募フォームの回答案.** Mirror the form's actual fields as a
  table, filled from `data/` where the repo holds the answer. Mark every field the repo
  cannot answer — 生年月日, 住所, and anything requiring the user's judgment — with a
  **⚠️ 本人記入** marker instead of guessing. State the application window at the top,
  and state plainly that the draft is **未送信 and that the user sends it**. Never
  submit a form on the user's behalf.

## Rules
- **No fabrication.** Only use positions/highlights/skills that exist in `data/`.
  If the JD needs something not in the data, tell the user — do not invent it.
- Keep both languages' `id`s in sync; if the user wants a highlight that only
  exists in one language file, flag the gap.
- **企業の期待に寄せても、実績は盛らない.** Aligning with a company's message means
  choosing *which* real facts to lead with and borrowing its vocabulary — never
  upgrading scope, role or scale. The `strength` ceiling in
  `companies/<slug>/messages.yaml` is the limit; when in doubt, understate.
- If the user gives an `opportunities/<slug>.md` file, read its front-matter
  (`company`, `jd_url`, etc.) and set the `cv:` field there to the output dir.
  `validate_data.py` checks that the `cv:` path actually exists.
- **Never apply on the user's behalf.** This skill produces documents; submitting them
  is the user's action.
- If `pandoc`/`typst` are missing, still write the `.md` and selection.yaml and
  tell the user how to install the toolchain (see README.md).
