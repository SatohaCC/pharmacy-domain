# このリポジトリの開発手順・規約・PR 運用

このリポジトリのテンプレート・ラベル・PR 運用・固有規約の参照先をまとめる。

## 0. 有効スキルと固有規約・正本の対応表

スキル本体は `.agents/skills/` に配置する。

- **INV 正本定義**: [work_item.yml](../.github/ISSUE_TEMPLATE/work_item.yml)（`INV-E1〜E6`・`INV-T1`・`INV-A1`・`INV-C1`・`INV-S1`・`INV-D1`・`INV-X1`）
- **PR テンプレート**: [PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md)
- **コメント・docstring 言語規約**: コード・テスト内のコメントおよび docstring は **すべて日本語** で記述する（リンター抑制理由も含む）。
- **ドキュメント保守**: [docs/INDEX.md](../docs/INDEX.md) / [docs/reference/manifest.yaml](../docs/reference/manifest.yaml)
- **認可・テナント境界・機密データ**: 法人をテナント分離単位とする（[tenant-access.md](../docs/pharmacy/01-organization/tenant-access.md)）。不要な機密値・認証生値を応答・ログ・テスト証跡に記録しない。
- **リファレンス**: [codemods.md](references/codemods.md) / [formal-verification.md](references/formal-verification.md) / [scripts-catalog.md](references/scripts-catalog.md) / [verification.md](verification.md)
- **層 7 判定の運用方針**: PR 本文やテスト名の定型文だけを縛る手続き門番は機械強制を増やさず、独立レビュー（層 7）に委ねる。

## 1. Issue テンプレートとラベル運用

新規起票時は目的に合うテンプレート（[bug_report.yml](../.github/ISSUE_TEMPLATE/bug_report.yml) / [feature_request.yml](../.github/ISSUE_TEMPLATE/feature_request.yml) / [work_item.yml](../.github/ISSUE_TEMPLATE/work_item.yml) / [maintenance.yml](../.github/ISSUE_TEMPLATE/maintenance.yml)）の必須項目と既定ラベルを確認する。

- **ラベル**: 定義済みラベル（`gh label list`）から選び、勝手に新規作成しない。主たる種別は 1 つ（`bug` / `enhancement` / `documentation`）を付ける。
- **精査状態（`refining` / `ready`）・`split:checked`**: `complexity:high` は `ready` 遷移時に `split:checked` を同時付与する。遷移条件・機械検査（`check-readiness.mts`）は `issue-refinement` を正本とする。

## 2. コードレビュー時に渡すリポジトリ規約

- **静的検査との住み分け**: `pnpm check`（Biome / Ruff / mypy / `import-linter` / `check:deps` / `check:paths` / `check:frontend-boundaries` / `check:api-types`）で機械検出できる項目は繰り返さず、静的ツールが拾えない観点に集中する。
- **適用規約**: 差分に該当する領域 Skill と本ファイルの固有規約をレビュー入力に追加する。

## 3. PR 提出・Stacked PR・CI 確認の手順

- 各作業単位の実装・検証・コミット完了後、作業ブランチを `git push <remote> <branch>` で push し、PR を提出・更新する。
- **push 前の全量検査と CI の区別**:
  - **反復中**: 対象テストおよび `pnpm check:changed` を利用できる。
  - **push 前（文書のみを含む全変更で必須）**: 最終 push 対象に対する `pnpm check` 成功を事前に確認する（`check:changed`・`check:light`・CI は代替不可）。先行工程で成功した `pnpm check` を再利用できるのは、最終 push 対象のツリー ID と実行条件が一致することを証跡で確認できる場合のみ。レビュー修正・競合解消・依存/設定変更・証跡不足・前回失敗時は再実行が必須。
  - **CI の `full` / `light`**: CI の `Check` は変更パスに応じて `full`（`pnpm check`）または `light`（`pnpm check:light`）で実行される。最終 head に対する `Check` 成功確認は PR 統合前のゲートであり、push 前の `pnpm check` とは別である。
- **PR 作成・更新**: ベースは原則 `main`（依存 PR 時は先行ブランチ）。`Closes #番号` を記載し、一時本文ファイルは作業ツリー外に作る。`gh pr edit` が GraphQL エラーで失敗する場合は REST API（`gh api --method PATCH repos/<owner>/<repo>/pulls/<number> -F body=@<file>`）を使う。
- **CI・レビュー監視**: PR 作成・追加 push 後は `gh pr checks <番号> --watch` 等で CI を確認し、完了直後に `comments` / `reviews` および未解決スレッドを確認する。依存 PR の同期・順次マージは [stacked-pr.md](references/stacked-pr.md) を参照する。

### PR 本文の AC 別検証・証拠管理

- [PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md) に沿い、`Closes`、変更内容、未確認・残件、AC 別の検証結果（AC / 操作・入力またはテスト / 期待・実際の結果 / 判定・理由 / 証拠 ID）、検証証拠、INV、振り返りを記載する。
- 検証証拠は一意の ID ごとに一度だけ記し、対象 commit/tree、実行範囲、コマンド/CI URL、状態を明示する。`pnpm check`・ローカルテスト・CI ジョブを区別し、部分実行や CI 待ちを全量成功としない。レビュー修正時は本文と現 head SHA/tree を同期する。

### マージ直前確認・チェック状態・未解決スレッド照合

マージ直前に、①対象 PR 番号・ブランチ、②`main` 最新化、③確認結果が現在の head SHA に対するものであること、④必要なチェック集合がすべて登録・成功していること（`no checks reported` や一部未登録は未完了扱い）、⑤承認済みかつ未解決スレッド（解決状態付き一覧で全件照合）が 0 件であることを確認する。

### Red の変更

テスト仕様不備・fixture 不備等で Red テストを変更・削除する場合は、実装側で勝手に書き換えず上位担当へ返し、対象 Issue コメントに「変更理由・旧期待値・新期待値」を記録してから修正する。
