# このリポジトリ固有の開発手順・規約・PR 運用

汎用 Skill を他プロジェクトでも使い回せるよう、このリポジトリ固有のテンプレート・ラベル・規約・PR 運用・汎用 Skill への上書きルールをここに集約する。

## 0. 有効スキルと固有規約・正本の対応表

汎用スキル本体は `.agent-kit/skills/`（外部共有リポジトリから `git subtree` で同期する読み取り専用層・CI は `guard.allowCommitTrailer: false` で直接編集を拒否し、緊急のローカル整備時のみ `ALLOW_AGENT_KIT_EDIT=1` を使用）に配置し、`.agents/skills/` および `.claude/skills/` の薄いラッパーを `pnpm gen:skill-wrappers`（設定: [config/agent-kit.json](config/agent-kit.json)）で生成する。

- **INV 正本定義**: [work_item.yml](../.github/ISSUE_TEMPLATE/work_item.yml)（`INV-E1〜E6`・`INV-T1`・`INV-A1`・`INV-C1`・`INV-S1`・`INV-D1`・`INV-X1`）
- **PR テンプレート**: [PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md)
- **コメント・docstring 言語規約**: コードやテスト内のコメントおよび docstring は **すべて日本語** で記述する（リンター抑制コメントの理由説明も含む）。
- **ドキュメント保守**: 仕様の正本と参照順・実行コマンドは [docs/INDEX.md](../docs/INDEX.md) と [docs/reference/manifest.yaml](../docs/reference/manifest.yaml) に従う（設定: `.agents/config/okf.config.json` / `.agents/config/okf-migration-targets.json`、スクリプト所在: `.agent-kit/scripts/docs-okf/`、`.agent-kit/scripts/mask-code.mts`、`scripts/check-glossary-sync.py`）。
- **Backend 変更・レビュー**: [backend-architecture.md](rules/backend-architecture.md)
- **Frontend 変更・レビュー**: [frontend-architecture.md](rules/frontend-architecture.md)
- **認可・テナント境界・機密データ（固有補足）**:
  - 法人をテナントの分離単位とする。[テナント・法人アクセス仕様](../docs/pharmacy/01-organization/tenant-access.md) を正本とする。
  - 患者・処方情報や秘密情報は目的に必要な範囲で扱い、応答・エラー・ログ・監査・テスト証跡に不要な機密値・認証生値を記録しない。
- **AST コードモッド**: [codemods.md](references/codemods.md)
- **軽量形式検証（Z3 SMT ソルバー）**: [formal-verification.md](references/formal-verification.md)
- **scripts カタログ**: [scripts-catalog.md](references/scripts-catalog.md)
- **検証手順**: [verification.md](verification.md)
- **層 7 判定の運用方針**: PR 本文やテスト名の定型文だけを縛る手続き門番は機械強制を増やさず、独立レビュー（層 7）に委ねる（#640・#658）。
- **`gh-stack` スキルの本リポジトリ上書きポリシー**:
  - **No force-push synchronization**: 公開済みの先行層が変わった場合は rebase + force-push せず、先行ブランチを後続ブランチへマージして同期する。
  - **Sequential merges only**: 1 PR ずつ `--merge`（通常のマージコミット）で順次マージし、次 PR のベースを `main` に切り替え、CI・`mergeable: clean`・`Closes #番号` 確定を確認してから次をマージする。

## 1. Issue テンプレートとラベル運用

GitHub Issue を新規起票する直前に、目的に合うテンプレートを開いて必須項目と既定ラベルを確認し、起票後は GitHub 上の本文とラベルを確認する。

- **バグ報告**: [bug_report.yml](../.github/ISSUE_TEMPLATE/bug_report.yml) — 概要・反例を必須とし、違反している既存の約束（ユースケース／AC／INV）、再現手順、影響範囲・緊急度、回帰 AC（反例＋同種の脇の入口）を記録する。
- **機能追加・改善要望**: [feature_request.yml](../.github/ISSUE_TEMPLATE/feature_request.yml) — Business（背景・業務課題、実現したいこと、対象範囲・業務制約）→ 技術（技術メモ・実現方法の案・技術的制約）→ 受け入れ（受入条件、根拠・参照先、未決事項）の順で分離して記録する（要望段階として維持）。
- **作業タスク（ユースケース・実装単位）**: [work_item.yml](../.github/ISSUE_TEMPLATE/work_item.yml) — アクターと目的を必須とし、ユースケース（前提条件・基本の流れ・例外/禁止）、受入条件（AC）、INV 発動判定（INV-E1〜E6・T1/A1/C1/S1/D1/X1 の正本定義）、未決事項、範囲外、技術方針・参照先を記録する。調査型・親 Issue 型も当面流用する。
- **保全タスク（振る舞い不変）**: [maintenance.yml](../.github/ISSUE_TEMPLATE/maintenance.yml) — 目的を必須とし、変えるもの／変えないもの、保全条件・AC、INV-T1 免除理由を記録する。
- 既存 Issue をテンプレート刷新や分割で書き換える場合は、元の受入条件・テストケース案を削減・省略せず、すべての項目がいずれかの Issue へ引き継がれていることを対応表で確認する。

### ラベル運用

- リポジトリ定義済みのラベル（`gh label list` で確認。例: `bug` / `enhancement` / `documentation` / `accessibility` / `question` など）から選び、勝手に新しいラベルを作成しない。
- 主たる種別は 1 つ（例: バグなら `bug`、機能追加・改善なら `enhancement`、ドキュメントなら `documentation`）を付ける。
- アクセシビリティに関わる場合は `accessibility`、追加情報が必要なら `question` など、補助ラベルは必要時のみ追加する。
- `.github/ISSUE_TEMPLATE/*.yml` に `labels:` が設定されている場合はそれを必ず付与する。
- **精査状態ラベル（`refining` / `ready`）**:
  - 起票時は `refining`（対話精査中）を付与し、振る舞いに影響する未決事項がゼロになり全 AC・INV 発動判定・範囲外が揃ったら `refining` を外して `ready` へ遷移させる（手順は `issue-refinement` Skill 参照）。
  - 実装中に新たな未決事項や仕様上の反例が見つかった場合は、`ready` を外して `refining` へ差し戻す。

### 実装対象 Issue の選定

- [難易度ラベルの判定と付与](../.agent-kit/skills/github-issue-workflow/SKILL.md#難易度ラベルの判定と付与)に従い、難易度ラベルが付いた実装単位の Issue を作業候補にする。
- サブ Issue の起票後は親子関係と依存関係を確認する。依存する先行作業が完了し、着手承認を得た Issue を実装対象にする。

## 2. コードレビュー時に渡すプロジェクト固有情報

`code-review` Skill を実行する際は、汎用観点に加えて以下のプロジェクト固有コンテキストを渡す。

- **機械検出済みの静的検査（`pnpm check`）**: Biome / Ruff / mypy / `import-linter` / `check:deps` / `check:paths` / `check:skill-wrappers` / `check:frontend-boundaries` / `check:api-types` で機械検出できる項目は繰り返さず、静的ツールが拾えない観点に集中する。
- **適用すべきリポジトリ規約**: [変更領域別の Skill 選択表](../.agent-kit/skills/dev-workflow/SKILL.md#変更領域別の-skill-選択表オンデマンド読込) と本ファイルの「0. 有効スキルと固有規約・正本の対応表」に従い、差分に該当する Skill と規約をレビューの入力に追加する。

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

## Red の変更

- 実装前に失敗を確認したテストを変更・削除する場合は、対応 Issue に対象ファイルとテスト名、変更理由、変更前の失敗証跡を記録してから進める。記録に承認は不要。
- 独立レビューでは、記録のないテストの削除、skip 化、期待値の緩和を Blocking とする。
- 試行 PR #613・#619 はクローズ済みで、専用ワークフローは撤去済み（#640）。専用 GitHub App のインストールはこのリポジトリの変更では解除しない。
- GitHub Actions の `red-freeze-status` 環境は残す。確認時点では当該環境にシークレット・変数はなく、リポジトリ変数にも `RED_FREEZE_` で始まる設定はなかった。
