# このリポジトリ固有の開発手順・規約・PR 運用

汎用 Skill を他プロジェクトでも使い回せるよう、このリポジトリ固有のテンプレート・ラベル・規約・PR 運用をここに集約する。

## 1. Issue テンプレートとラベル運用

GitHub Issue を新規起票する直前に、目的に合うテンプレートを開いて必須項目と既定ラベルを確認し、起票後は GitHub 上の本文とラベルを確認する。

- **バグ報告**: [bug_report.yml](../../../../.github/ISSUE_TEMPLATE/bug_report.yml) — 再現手順、期待する動作、実際の動作を記録する。
- **機能追加・改善要望**: [feature_request.yml](../../../../.github/ISSUE_TEMPLATE/feature_request.yml) — Business（背景・業務課題、実現したいこと、対象範囲・業務制約）→ 技術（技術メモ・実現方法の案・技術的制約）→ 受け入れ（受入条件、根拠・参照先、未決事項）の順で分離して記録する。
- **作業タスク**: [work_item.yml](../../../../.github/ISSUE_TEMPLATE/work_item.yml) — Business（解決したい業務課題・背景、業務上のゴール）→ 技術（技術方針・変更範囲・成果物、依存関係・技術的制約・未決事項）→ 受け入れ（Business 受入条件、System / Security 受入条件・テストケース案、親 Issue・参照先）の順で分離して記録する。サブ Issue に分ける場合は、対応する親 Issue や合意済みの要求を参照する。
- 既存 Issue をテンプレート刷新や分割で書き換える場合は、元の受入条件・テストケース案を削減・省略せず、すべての項目がいずれかの Issue へ引き継がれていることを対応表で確認する。

### ラベル運用

- リポジトリ定義済みのラベル（`gh label list` で確認。例: `bug` / `enhancement` / `documentation` / `accessibility` / `question` など）から選び、勝手に新しいラベルを作成しない。
- 主たる種別は 1 つ（例: バグなら `bug`、機能追加・改善なら `enhancement`、ドキュメントなら `documentation`）を付ける。
- アクセシビリティに関わる場合は `accessibility`、追加情報が必要なら `question` など、補助ラベルは必要時のみ追加する。
- `.github/ISSUE_TEMPLATE/*.yml` に `labels:` が設定されている場合はそれを必ず付与する。

### T3 Code の着手とモデル選択

- [難易度ラベルの判定と付与](../../github-issue-workflow/SKILL.md#難易度ラベルの判定と付与)に従い、難易度ラベルが付いた実装単位の Issue を作業候補にする。
- サブ Issue の起票後に親子関係と依存関係を確認し、依存する先行作業が完了して着手承認を得た Issue を `issue-router` に明示的に渡す。
- `complexity:trivial` は GPT-6 Luna、`complexity:low` と `complexity:mid` は Muse Ember 1.1 を使う。`complexity:high` は人間の事前承認後に GPT-6.2 Sol を推論設定 `high` で起動する。

## 2. コードレビュー時に渡すプロジェクト固有情報

`code-review` Skill を実行する際は、汎用観点に加えて以下のプロジェクト固有コンテキストを渡す。

- **機械検出済みの静的検査（`pnpm check`）**: Biome / Ruff / mypy / `import-linter` / `check:deps` / `check:paths` / `check:frontend-boundaries` / `check:api-types` で機械検出できる項目は繰り返さず、静的ツールが拾えない観点に集中する。
- **適用すべきリポジトリ規約**: [変更領域別の Skill 選択表](../SKILL.md#変更領域別の-skill-選択表オンデマンド読込) に従い、差分に該当する Skill と規約をレビューの入力に追加する。

## 3. PR 提出・Stacked PR・CI 確認の手順

- 個別に作業単位（Issue / サブ Issue）の着手を依頼された場合は、各単位の実装・検証・コミットが完了し次第、追加の承認を待たずに作業ブランチを push し、対応する PR を提出または更新する。複数のサブ Issue がある場合も、担当する単位が完了した時点で提出する。
- push 前に `pnpm check` と対象ブランチを確認し、`git push <remote> <branch>` のように対象を明示する。
- 提出前にベースブランチとの差分を確認し、担当 Issue の成果物と検証だけを含める。他のサブ Issue の差分が混ざっていたら、担当ブランチへ分ける。サブ Issue や Stacked PR に分割する場合でも、各 PR が単独で既定ブランチにマージされた時点で既存ルートや既存機能の契約が壊れない状態を保つ。
- PR のベースは原則として既定ブランチ（`main`）とする。本文に担当 Issue、変更内容、受入条件ごとの検証結果と未確認の範囲を記す。既定ブランチ向けの PR は `Closes #番号` で担当 Issue に紐付ける。親 Issue は関連先として記載し、全体の完了は親 Issue で判定する。
- 未マージの先行 PR に依存する場合は、そのブランチをベースとする PR を使ってよい。本文に先行 PR と担当 Issue を明記する。先行 PR のマージ後にベースを既定ブランチに切り替え、差分と `Closes #番号` による紐付けを確認する。
- 既存 PR 本文を更新する際、`gh pr edit` が GraphQL エラー（旧 Projects `projectCards` 廃止等）で失敗する場合は REST API（`gh api --method PATCH repos/<owner>/<repo>/pulls/<number> -F body=@<file>`）で更新し、コマンド成功と本文反映を確認する（`gh issue view` が同様の GraphQL エラーを出す場合も `gh api repos/<owner>/<repo>/issues/<number>` を用いる）。
- `gh issue create --body-file` や `gh pr create --body-file`、REST API 更新で使う一時本文ファイルは、リポジトリ作業ツリー外（スクラッチディレクトリ等）に作成し、`pnpm check:paths` 違反や未追跡ファイル混入を防ぐ。
- Stacked PR の先行ブランチに修正が入った場合は、force-push を避け、先行ブランチを後続ブランチにマージして同期する。後続 PR のベースに対する差分が担当範囲だけであることを確認し、影響する検証を再実行してから後続ブランチを push する。
- PR 作成後に対象 Issue・ベース・差分を確認する。PR 作成後と PR ブランチへの追加 push 後は、そのコミットの CI を `gh pr checks <番号> --watch` などで確認する（作成・push 直後はワークフロー登録前で `no checks reported` になることがあるため、数秒待ってから実行する）。失敗または実行待ちのチェックがあれば、対応が必要なものと結果を記録する。
- PR 作成後や追加 push 後の確認では、CI 監視（`gh pr checks <番号> --watch`）が完了した**直後**にも `gh api repos/<owner>/<repo>/pulls/<number>/comments` および `reviews` を実行し、CI 実行中に到着した自動レビュー（Codex 等）を含む未対応の指摘がないかを確認してから完了報告する。
- **Stacked PR の順次マージ手順**:
  - 先行 PR と後続 PR を順にマージするときは、必ず既定ブランチ（`main`）をベースとする PR に切り替えてからマージする（旧作業ブランチ向けのままマージしない）。
  - Stacked PR の履歴整合を保つためマージ方式は通常のマージコミット（`--merge`）を使い、1 件マージするごとに次の PR のベースを `main` へ切り替え、`mergeable: clean`・CI 全通過・PR 本文の `Closes #番号` 確定を確認してから次をマージする。
  - マージ完了後は対象 Issue が `closed` になっているか確認し、親 Issue は配下の全サブ Issue が `main` へ反映・クローズされたことを確認してから閉じる。
