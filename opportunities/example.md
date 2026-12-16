---
slug: example
company: example                   # companies/example/ に対応
title: コーポレートIT / 情報システム（架空・フォーマット見本）
agent: （要確認）
agent_company: （要確認）
status: 検討中                     # 検討中 / 応募前 / 書類選考中 / 面接中 / 内定 / 見送り
# 見送りにするときだけ次の3つを埋める（理由を status に括弧書きしない）:
# outcome: 未応募                  # 未応募 / 不採用 / 辞退
# closed_reason: 見送りの理由を一行で（経緯は選考ログへ）
# closed_date: 2026-01-31
employment: 正社員
location: 東京都内
salary: 600〜800万（求人票の記載・架空）
report_line: （要確認）
team_size: IT 2名
jd_url: https://example.com/careers/corporate-it
applied_date:
cv:                               # tailor-cv で生成したら出力先を記入（例: cv/output/example/）
updated: 2026-01-01
# 待遇の構造化（任意。AGENTS.md §6）。本文・求人票に根拠のある値だけを書き、無ければ 要確認
# （salary_* は不明なら空）。python scripts/list_pipeline.py --treatment が横並びにする。
treatment:
  salary_min: 600                 # 万円（求人票のレンジ。不明は空）
  salary_max: 800
  fixed_overtime_hours: 0         # 固定／みなし残業の内包時間（月h）。裁量労働は 裁量
  overtime_actual: 20未満         # 公開されている実残業（月h の数値、または 20未満 / 20程度 / 20前後）
  remote: 週2出社                 # 自由記述（短く）
  commute_ok: true                # true / false / 要確認
  health_insurance: 要確認        # 組合健保(付加給付あり) / 組合健保 / 協会けんぽ / その他 / 要確認
  dc: 要確認                      # あり(マッチング可) / あり / なし / 要確認
  reemployment_65: 要確認         # あり / なし / 要確認
  education_req: なし             # なし（記載なし） / 満たす / 満たさない / 要確認
  checked: 2026-01-01             # 値を確かめた日
---

# コーポレートIT / 情報システム（株式会社サンプルテック）

> これは `vet-opportunity` スキルが生成する案件ファイルの**書式サンプル**です（架空）。
> 企業調査は [[companies/example/research]] を参照。

## ポジション概要
- 何をする席か（役割の「形」）を JD から要約。

## 求める経験
- JD の要件を箇条書き。本人が未経験の項目には「← 橋渡しが必要」と注記。

## 魅力
- この案件の良い点。

## 懸念・リスク
- レベル・待遇・構造リスクなど、率直な懸念。

## 確認チェックリスト（案件ごとに具体化）
- [ ] 案件・エージェントの素性（直接取引か／紹介実績／年収内訳）
- [ ] 雇用主体・待遇（賞与・みなし残業・退職金・福利厚生）
- [ ] ポジションの実態（レベリング・裁量・オンコール）
- [ ] 成長ストーリー（昇格の器・前任の離任理由）
- [ ] 使用ツール・AI 環境のポリシー

## 面接での聞き方メモ
- センシティブな確認事項を中立的な言い回しに変換したメモ。

## 判断軸
- [[positioning]] の判断軸に照らして「受けるか／見送るか」。

## 面接
- [[interviews/example-r1]] — 一次（first）/ 2026-02-10 / 予定
- 事前ブリーフ: `python scripts/interview_brief.py --opportunity example --round 1`

## 選考ログ
- 2026-01-01: （見本）案件を登録。企業調査・リスク分析を実施。
