# opportunities/archive/

**未応募のまま見送った案件**（`status: 見送り` / `outcome: 未応募`）を退避する場所。
現役の一覧を短く保つためのもので、記録は消さずに残す。

- `validate_data.py`・`list_pipeline.py`・`check_liveness.py` の glob は
  `opportunities/*.md`（非再帰）なので、ここに置いた案件は**検証対象からも一覧からも
  自動的に外れる**。`funnel_report.py` と `scan_watchlist.py` の既知タイトル判定は
  archive も読む。
- 対応する企業調査は `companies/archive/<slug>/` に移す。
  ただし**同じ企業に現役の案件が残っている場合は `companies/` に置いたまま**にする。
- 移したら `[[opportunities/<slug>]]` 形式のリンクを `[[opportunities/archive/<slug>]]` に直す。
- 復活させるときは、ファイルを `opportunities/` に戻し、front-matter の
  `status` を `検討中` へ、`outcome` / `closed_reason` / `closed_date` を空へ戻す。
  リンクも合わせて戻すこと。
- `find-opportunities` の重複チェックは `list_pipeline.py` に出ないこのフォルダも
  社名で grep する（再掲された求人を見落とさないため）。

理由は各ファイルの `closed_reason` と「選考ログ」に記録する。
