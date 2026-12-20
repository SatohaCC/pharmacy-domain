# このリポジトリ固有の開発手順・規約・PR 運用

汎用 Skill を他プロジェクトでも使い回せるよう、このリポジトリ固有のテンプレート・ラベル・規約・PR 運用をここに集約する。

## 1. Issue テンプレートとラベル運用

GitHub Issue を新規起票する直前に、目的に合うテンプレートを開いて必須項目と既定ラベルを確認し、起票後は GitHub 上の本文とラベルを確認する。

- **バグ報告**: [bug_report.yml](../../../../.github/ISSUE_TEMPLATE/bug_report.yml) — 概要・反例を必須とし、違反している既存の約束（ユースケース／AC／INV）、再現手順、影響範囲・緊急度、回帰 AC（反例＋同種の脇の入口）を記録する。
- **機能追加・改善要望**: [feature_request.yml](../../../../.github/ISSUE_TEMPLATE/feature_request.yml) — Business（背景・業務課題、実現したいこと、対象範囲・業務制約）→ 技術（技術メモ・実現方法の案・技術的制約）→ 受け入れ（受入条件、根拠・参照先、未決事項）の順で分離して記録する（要望段階として維持）。
- **作業タスク（ユースケース・実装単位）**: [work_item.yml](../../../../.github/ISSUE_TEMPLATE/work_item.yml) — アクターと目的を必須とし、ユースケース（前提条件・基本の流れ・例外/禁止）、受入条件（AC）、INV 発動判定（INV-E1〜E6・T1/A1/C1/S1/D1/X1 の正本定義）、未決事項、範囲外、技術方針・参照先を記録する。調査型・親 Issue 型も当面流用する。
- **保全タスク（振る舞い不変）**: [maintenance.yml](../../../../.github/ISSUE_TEMPLATE/maintenance.yml) — 目的を必須とし、変えるもの／変えないもの、保全条件・AC、INV-T1 免除理由を記録する。
- 既存 Issue をテンプレート刷新や分割で書き換える場合は、元の受入条件・テストケース案を削減・省略せず、すべての項目がいずれかの Issue へ引き継がれていることを対応表で確認する。

### ラベル運用

- リポジトリ定義済みのラベル（`gh label list` で確認。例: `bug` / `enhancement` / `documentation` / `accessibility` / `question` など）から選び、勝手に新しいラベルを作成しない。
- 主たる種別は 1 つ（例: バグなら `bug`、機能追加・改善なら `enhancement`、ドキュメントなら `documentation`）を付ける。
- アクセシビリティに関わる場合は `accessibility`、追加情報が必要なら `question` など、補助ラベルは必要時のみ追加する。
- `.github/ISSUE_TEMPLATE/*.yml` に `labels:` が設定されている場合はそれを必ず付与する。
- **精査状態ラベル（`refining` / `ready`）**:
  - 起票時は `refining`（対話精査中）を付与し、振る舞いに影響する未決事項がゼロになり全 AC・INV 発動判定・範囲外が揃ったら `refining` を外して `ready` へ遷移させる（手順は `issue-refinement` Skill 参照）。
  - 実装中に新たな未決事項や仕様上の反例が見つかった場合は、`ready` を外して `refining` へ差し戻す。
- **ラベルの機械検査**: `complexity:*` がちょうど1件（親 Issue は0件）、`refining` / `ready` が同時につかないこと、`ready` 時に未決事項なし＋難易度根拠（`changed_files_estimate` / `complexity_rationale`）があることは、issues イベントのワークフロー（`.github/workflows/issue-labels.yml`、`scripts/check-issue-labels.mts`）が検査する。要望段階（`feature_request.yml`）の Issue に精査状態・難易度ラベルを付けると失敗するため、実装へ進む場合は作業タスクへ変換・起票する。

### T3 Code の着手とモデル選択

- [難易度ラベルの判定と付与](../../github-issue-workflow/SKILL.md#難易度ラベルの判定と付与)に従い、難易度ラベルが付いた実装単位の Issue を作業候補にする。
- サブ Issue の起票後は親子関係と依存関係を確認する。依存する先行作業が完了し、着手承認を得た Issue を実装対象にする。

## 2. コードレビュー時に渡すプロジェクト固有情報

`code-review` Skill を実行する際は、汎用観点に加えて以下のプロジェクト固有コンテキストを渡す。

- **機械検出済みの静的検査（`pnpm check`）**: Biome / Ruff / mypy / `import-linter` / `check:deps` / `check:paths` / `check:frontend-boundaries` / `check:api-types` で機械検出できる項目は繰り返さず、静的ツールが拾えない観点に集中する。
- **適用すべきリポジトリ規約**: [変更領域別の Skill 選択表](../SKILL.md#変更領域別の-skill-選択表オンデマンド読込) に従い、差分に該当する Skill と規約をレビューの入力に追加する。

## 3. PR 提出・Stacked PR・CI 確認の手順

- 個別に作業単位（Issue / サブ Issue）の着手を依頼された場合は、各単位の実装・検証・コミットが完了し次第、追加の承認を待たずに作業ブランチを push し、対応する PR を提出または更新する。複数のサブ Issue がある場合も、担当する単位が完了した時点で提出する。
- push 前に `pnpm check` と対象ブランチを確認し、`git push <remote> <branch>` のように対象を明示する。
- 提出前にベースブランチとの差分を確認し、担当 Issue の成果物と検証だけを含める。他のサブ Issue の差分が混ざっていたら、担当ブランチへ分ける。サブ Issue や Stacked PR に分割する場合でも、各 PR が単独で既定ブランチにマージされた時点で既存ルートや既存機能の契約が壊れない状態を保つ。
- PR のベースは原則として既定ブランチ（`main`）とする。本文に担当 Issue、変更内容、受入条件ごとの検証結果と未確認の範囲を記す。既定ブランチ向けの PR は単一の `Closes #番号` で担当 Issue に紐付ける。親 Issue や関連 Issue は `Refs #番号` と記載し（クローズキーワードを付けない）、全体の完了は親 Issue で判定する。
- 未マージの先行 PR に依存する場合は、そのブランチをベースとする PR を使ってよい。本文に先行 PR と担当 Issue を明記する。先行 PR のマージ後にベースを既定ブランチに切り替え、差分と `Closes #番号` による紐付けを確認する。
- 既存 PR 本文を更新する際、`gh pr edit` が GraphQL エラー（旧 Projects `projectCards` 廃止等）で失敗する場合は REST API（`gh api --method PATCH repos/<owner>/<repo>/pulls/<number> -F body=@<file>`）で更新し、コマンド成功と本文反映を確認する（`gh issue view` が同様の GraphQL エラーを出す場合も `gh api repos/<owner>/<repo>/issues/<number>` を用いる）。
- `gh issue create --body-file` や `gh pr create --body-file`、REST API 更新で使う一時本文ファイルは、リポジトリ作業ツリー外（スクラッチディレクトリ等）に作成し、`pnpm check:paths` 違反や未追跡ファイル混入を防ぐ。
- Stacked PR の先行ブランチに修正が入った場合は、force-push を避け、先行ブランチを後続ブランチにマージして同期する。後続 PR のベースに対する差分が担当範囲だけであることを確認し、影響する検証を再実行してから後続ブランチを push する。
- PR 作成後に対象 Issue・ベース・差分を確認する。PR 作成後と PR ブランチへの追加 push 後は、そのコミットの CI を `gh pr checks <番号> --watch` などで確認する（作成・push 直後はワークフロー登録前で `no checks reported` になることがあるため、数秒待ってから実行する）。失敗または実行待ちのチェックがあれば、対応が必要なものと結果を記録する。
- PR 作成後や追加 push 後の確認では、CI 監視（`gh pr checks <番号> --watch`）が完了した**直後**にも `gh api repos/<owner>/<repo>/pulls/<number>/comments` および `reviews` を実行し、CI 実行中に到着した自動レビュー（Codex 等）を含む未対応の指摘がないかを確認してから完了報告する。
### 依存 PR の提出とマージ

1. 未マージの先行 PR に依存する場合だけスタック化する。各層で Issue 起票・`ready` 判定・着手承認を済ませる。4 層以上は承認時に層数と理由を伝える。
2. `gh --version` で 2.90.0 以上、`git --version` で 2.36 以上、`gh extension list` で `github/gh-stack` を確認する。導入する場合は `gh extension install github/gh-stack` を使う。
3. 承認済みの各ブランチを直下のブランチから作り、各 PR をそのブランチ向けに提出する。下から順に `gh stack link <下層PR番号> <上層PR番号> --remote origin` で登録する。確認には GitHub のスタック表示、またはローカル追跡済みなら `gh stack view --json` を使う。
4. 先行層の変更は直下から順に`git merge --no-commit` で取り込み、振り返りと検証を済ませてコミットし、通常の push で同期する。公開済み履歴を force-push する同期は使わない。GitHub が線形履歴を求めてマージを拒否し、通常のマージで解消できない場合は、マージ済みの層がないうちにネイティブ登録を解除し、手作業スタックへ切り替える。既にマージ済みの層があって登録解除できない場合は、その時点で止める。
5. main の保護ルールは全層に適用される。最下層の CI とレビュー、マージ可否を確認して `gh stack merge <最下層PR番号> --yes --merge` を実行する。次の層のベースが main に切り替わったこと、CI とレビュー、`Closes #番号` を確認して同じ手順を繰り返す。
6. エージェントは引数なしの view、submit、init、merge や、modify、switch の対話 UI を起動しない。ネイティブスタックで `gh pr merge` は使わない。

### 手作業スタックへのフォールバック

前提ツールが未導入、または GitHub 側でスタック機能が使えない場合は、PR 本文に「手作業スタック」と理由、先行 PR、ベース付け替えと Issue 閉鎖の確認担当を記録する。

- **手作業スタックの順次マージ手順**:
  - 先行 PR と後続 PR を順にマージするときは、必ず既定ブランチ（`main`）をベースとする PR に切り替えてからマージする（旧作業ブランチ向けのままマージしない）。
  - Stacked PR の履歴整合を保つためマージ方式は通常のマージコミット（`--merge`）を使い、1 件マージするごとに次の PR のベースを `main` へ切り替え、`mergeable: clean`・CI 全通過・PR 本文の `Closes #番号` 確定を確認してから次をマージする。
  - マージ完了後は対象 Issue が `closed` になっているか確認し、親 Issue は配下の全サブ Issue が `main` へ反映・クローズされたことを確認してから閉じる。

## Red 凍結の運用

[#600](https://github.com/SatohaCC/pharmacy-domain/issues/600) の [試行 PR #619](https://github.com/SatohaCC/pharmacy-domain/pull/619) で凍結違反の拒否と独立承認の再記録後の成功を確認した。独立承認と Green の承認主体の分離は #606 の運用で検証する。

- PR 本文に担当 Issue を単一の `Closes #番号` で指定する。依存 PR でも検査はこの記載を使う。GitHub による Issue の自動クローズは既定ブランチ向けの PR で有効になる。
- 文書のみの PR は本文の独立した行に `Red-freeze-exempt: docs` を記す。対象は `README.md` と `docs/**/*.md` のみで、`AGENTS.md` や `.agents/` 配下の指示系文書は対象外（通常検査を適用する）。依存更新のみの PR は `Red-freeze-exempt: dependencies` を記す。対象は既存の `pnpm-lock.yaml` と `backend/pylock.toml` の変更。マニフェストや実行設定の変更は通常検査を適用する。自動生成 PR にも同じ記録を付ける。
- GitHub の試験マージコミットを現在のベースと head に照合する。ベース変更や依存 PR の同期後は共通祖先を取り直し、承認記録のベースと凍結対象を再判定する。新しい基点を使う際は独立したエージェントがその基点の Red を確認する。ベース側で凍結対象が更新された場合は同期し、再承認を取得する。
- 独立承認の再記録が現在の head に含まれる Red を承認する場合は、コミットの追加なしで Red freeze gate の失敗した実行を再実行する。手動実行する場合は `main` のワークフローに PR 番号を渡す。ステータスは取得し直した試験マージコミットに投稿する。ベース更新後に新しい試験マージコミットが作られた場合も同様に再検証する。

### GitHub の設定と必須化

1. 独立承認 App を対象リポジトリに Issues 書き込み権限でインストールし、独立承認専用の実行環境だけに承認用資格情報を渡す。`RED_FREEZE_APPROVER_APP_ID` に数値 App ID を設定する。独立承認の投稿にはインストールトークンを使う。Green にこの資格情報、設定変更権限、main への直接更新権限を付与しない。
2. 結果投稿用の別 App を Commit statuses 書き込み権限でインストールする。GitHub Actions の `red-freeze-status` 環境を作り、利用可能なデプロイブランチを `main` に限定し、環境の `RED_FREEZE_STATUS_CLIENT_ID` と `RED_FREEZE_STATUS_APP_KEY` を設定する。ワークフローは main の検査コードだけを実行し、PR からは Git オブジェクトを取得する。PR のチェックアウト、依存インストール、Red テストの実行はこの環境で行わない。
3. 実 PR で承認欠落・Green の投稿・凍結違反が失敗することを確認する。続けて独立承認 App の投稿を API で照合し、再記録後に同一 head の再実行が成功すること、ベース変更後に再検証されること、文書・依存更新の免除が変更範囲と一致するときだけ通ることを確認する。
4. 実地確認後に main の必須ステータスに `Red freeze` を追加し、ステータスの発行元に結果投稿 App を指定する。現在の必須ステータス・他のルール・マージ方式を保持する。他の条件が揃った試行 PR で、凍結検査の失敗時はマージ不可、同じ head の再検証成功後はマージ可能と確認する。試行 PR はマージせず閉じてよい。

関連資料: [Issue コメント API](https://docs.github.com/en/rest/issues/comments)、[ステータスの判定対象](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)。
