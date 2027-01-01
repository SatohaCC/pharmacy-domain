# このリポジトリの開発手順・規約・PR 運用

このリポジトリのテンプレート・ラベル・PR 運用・固有規約の参照先をここにまとめる。

## 0. 有効スキルと固有規約・正本の対応表

スキル本体は `.agents/skills/` に配置する。

- **INV 正本定義**: [work_item.yml](../.github/ISSUE_TEMPLATE/work_item.yml)（`INV-E1〜E6`・`INV-T1`・`INV-A1`・`INV-C1`・`INV-S1`・`INV-D1`・`INV-X1`）
- **PR テンプレート**: [PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md)
- **コメント・docstring 言語規約**: コードやテスト内のコメントおよび docstring は **すべて日本語** で記述する（リンター抑制コメントの理由説明も含む）。
- **ドキュメント保守**: [docs-maintenance](skills/docs-maintenance/SKILL.md) / [docs/INDEX.md](../docs/INDEX.md) / [docs/reference/manifest.yaml](../docs/reference/manifest.yaml)
- **Backend 変更・レビュー**: [backend-architecture.md](skills/ddd-onion-bestpractices/references/backend-architecture.md)
- **Frontend 変更・レビュー**: [frontend-development](skills/frontend-development/SKILL.md)
- **認可・テナント境界・機密データ（固有補足）**:
  - 法人をテナントの分離単位とする。[テナント・法人アクセス仕様](../docs/pharmacy/01-organization/tenant-access.md) を正本とする。
  - 患者・処方情報や秘密情報は目的に必要な範囲で扱い、応答・エラー・ログ・監査・テスト証跡に不要な機密値・認証生値を記録しない。
- **AST コードモッド**: [codemods.md](references/codemods.md)
- **軽量形式検証（Z3 SMT ソルバー）**: [formal-verification.md](references/formal-verification.md)
- **scripts カタログ**: [scripts-catalog.md](references/scripts-catalog.md)
- **検証手順**: [verification.md](verification.md)
- **層 7 判定の運用方針**: PR 本文やテスト名の定型文だけを縛る手続き門番は機械強制を増やさず、独立レビュー（層 7）に委ねる（#640・#658）。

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
- **精査状態ラベル（`refining` / `ready`）**: 遷移条件と差し戻し手順は [issue-refinement](skills/issue-refinement/SKILL.md#ラベル遷移と差し戻しルール) を正本とする。通常経路と `issue-router` は同じ入力・判定を使い、親の精査担当／親スレッドが Issue を再取得して確認した後にラベルを更新する。依頼受領時の状態と依頼種別を保持し、着手に必要なラベル（`ready`、`complexity:high` ではさらに `split:checked`）が精査後に揃った場合は、新たな着手承認を得る。
- **調査・分割判定済み（`split:checked`）**: `complexity:high` の実装単位 Issue で、refining 中の事前調査・分割判定が完了し `ready` へ進める状態を示す。付与条件と担当境界は [issue-refinement](skills/issue-refinement/SKILL.md#入力取得判定ラベル更新の責任) を正本とし、調査担当は読み取り専用で親へ証拠を返す。親が調査結果と分割判定を確認し、条件充足後に `ready` と同時に付与して再取得・再検査する。`complexity:trivial` / `low` / `mid` には要求しない。
- **実装対象 Issue の選定**: [github-issue-workflow](skills/github-issue-workflow/SKILL.md#難易度ラベルの判定と付与) に従い、難易度ラベルが付いた実装単位の Issue で依存解決・着手承認済みのものを作業対象にする。

## 2. コードレビュー時に渡すリポジトリ規約

`code-review` Skill を実行する際は、以下を前提として渡す。

- **機械検出済みの静的検査（`pnpm check`）**: Biome / Ruff / mypy / `import-linter` / `check:deps` / `check:paths` / `check:frontend-boundaries` / `check:api-types` で機械検出できる項目は繰り返さず、静的ツールが拾えない観点に集中する。
- **適用すべきリポジトリ規約**: [変更領域別の Skill 選択表](skills/dev-workflow/SKILL.md#変更領域別の-skill-選択表オンデマンド読込) と本ファイルの「0. 有効スキルと固有規約・正本の対応表」に従い、差分に該当する Skill と規約をレビューの入力に追加する。

## 3. PR 提出・Stacked PR・CI 確認の手順

- 個別に作業単位（Issue / サブ Issue）の着手を依頼された場合は、各単位の実装・検証・コミットが完了し次第、追加の承認を待たずに作業ブランチを push し、対応する PR を提出または更新する。複数のサブ Issue がある場合も、担当する単位が完了した時点で提出する。
- push 前に `pnpm check` と対象ブランチを確認し、`git push <remote> <branch>` のように対象を明示する。再利用・再検査の条件と CI の `full` / `light` の区別は下記 [push 前の全量検査と CI の区別](#push-前の全量検査と-ci-の区別) を正本とする。

### push 前の全量検査と CI の区別

通常開発・`issue-router` 初回 draft PR・修正後の `finalize`・PR 指摘のまとめ push のいずれも、次の基準に従う。

- **反復中**: 対象テストおよび `pnpm check:changed` を利用できる。
- **push 前（文書のみを含む全変更で必須）**: 最終 push 対象の内容に対する `pnpm check` 成功を事前に確認する。`pnpm check:changed`・`pnpm check:light`・CI の成功は push 前の `pnpm check` の代替にしない（文書のみの変更では CI の `Check` も `pnpm check:light` を選ぶため）。
- **再利用できる条件（二重実行の削減）**: 先行工程（例: Green や検証工程）で成功した `pnpm check` について、**最終 push 対象の内容（ツリー ID / コミット）と実行条件（依存関係・ロックファイル・設定・環境）が一致することを証跡で確認できる場合のみ**、同じ検査の再実行を避けられる。
- **再検査が必須の条件**: レビュー修正、競合解消、依存・設定変更、証跡不足（基準や対象ツリー・実行条件が不明）、前回の失敗がある場合は `pnpm check` を再実行し、成功するまで push しない。
- **CI の `full` / `light` と必須チェック確認の区別**: CI の `Check` ジョブは変更パスに応じて `full`（`pnpm check`）または `light`（`pnpm check:light`、文書のみ等）で実行される。最終 head に対する必須チェック `Check` の成功確認は PR 統合前のゲートであり、push 前の `pnpm check` 成功確認とは別の確認である。
- 提出前にベースブランチとの差分を確認し、担当 Issue の成果物と検証だけを含める。他のサブ Issue の差分が混ざっていたら、担当ブランチへ分ける。サブ Issue や Stacked PR に分割する場合でも、各 PR が単独で既定ブランチにマージされた時点で既存ルートや既存機能の契約が壊れない状態を保つ。
- PR のベースは原則として既定ブランチ（`main`）とする。本文に担当 Issue、変更内容、受入条件ごとの検証結果と未確認の範囲を記す。既定ブランチ向けの PR は `Closes #番号` で担当 Issue に紐付ける。親 Issue は関連先として記載し、全体の完了は親 Issue で判定する。
- 未マージの先行 PR に依存する場合は、そのブランチをベースとする PR を使ってよい。本文に先行 PR と担当 Issue を明記する。先行 PR のマージ後にベースを既定ブランチに切り替え、差分と `Closes #番号` による紐付けを確認する。
- 既存 PR 本文を更新する際、`gh pr edit` が GraphQL エラー（旧 Projects `projectCards` 廃止等）で失敗する場合は REST API（`gh api --method PATCH repos/<owner>/<repo>/pulls/<number> -F body=@<file>`）で更新し、コマンド成功と本文反映を確認する（`gh issue view` が同様の GraphQL エラーを出す場合も `gh api repos/<owner>/<repo>/issues/<number>` を用いる）。
- `gh issue create --body-file` や `gh pr create --body-file`、REST API 更新で使う一時本文ファイルは、リポジトリ作業ツリー外（スクラッチディレクトリ等）に作成し、`pnpm check:paths` 違反や未追跡ファイル混入を防ぐ。
- Stacked PR の先行ブランチに修正が入った場合は、force-push を避け、先行ブランチを後続ブランチにマージして同期する。後続 PR のベースに対する差分が担当範囲だけであることを確認し、影響する検証（少なくとも `pnpm check`）を再実行してから後続ブランチを push する。
- PR 作成後に対象 Issue・ベース・差分を確認する。PR 作成後と PR ブランチへの追加 push 後は、そのコミットの CI を `gh pr checks <番号> --watch` などで確認する（作成・push 直後はワークフロー登録前で `no checks reported` になることがあるため、数秒待ってから実行する）。失敗または実行待ちのチェックがあれば、対応が必要なものと結果を記録する。
- PR 作成後や追加 push 後の確認では、CI 監視（`gh pr checks <番号> --watch`）が完了した**直後**にも `gh api repos/<owner>/<repo>/pulls/<number>/comments` および `reviews` を実行し、CI 実行中に到着した自動レビュー（Codex 等）を含む未対応の指摘がないかを確認してから完了報告する。なお、未解決スレッドの有無は REST の comments / reviews だけでは判定できないため、下記「チェック状態の判定と未解決スレッドの照合」のとおり、解決状態付きのスレッド一覧を全件確認する。
- 未マージの先行 PR に依存する Stacked PR の提出・同期・順次マージ（ネイティブ `gh stack` / 手作業フォールバック）は [stacked-pr.md](references/stacked-pr.md) を参照する。依存 PR でもマージ直前確認・チェック状態の判定・未解決スレッドの照合・競合解消後の再検証・順次マージの再評価は、以下の共通基準を各層に適用する。

### 通常 PR のマージ直前確認

PR をマージする直前に、1 件ごとに次を確認する。1 項目でも満たさなければマージせず、不足の解消を先行する。

- **対象**: マージ対象の PR 番号・タイトル・ベースブランチ・head ブランチを取り違えていないか。
- **最新ベース**: `main`（既定ブランチ）を fetch し、ベースが最新であること。先行 PR のマージでベースが進んでいれば、続行前に最新ベースを取り込む（下記「同一 Issue の複数 PR 突合と競合解消後の再検証」参照）。
- **現在の head**: 確認した CI・レビュー結果が現在の head SHA に対するものであること。head が更新されたら、旧 head の結果は無効として再確認する。
- **CI 結果**: 下記「チェック状態の判定と未解決スレッドの照合」の分類で、必要なチェックが現在の head で通過していること。
- **レビュー状態**: 必要な承認があり、変更を要する指摘が残っていないこと。
- **未解決スレッド**: 未解決のレビュー指摘がないか（照合手順は下記）。

### チェック状態の判定と未解決スレッドの照合

チェックを判定する前に、対象差分に対して実行されるはずの必要なチェックの集合を先に特定する（変更ファイルに適用されるワークフローのパスフィルターと対象範囲、およびブランチ保護で必須とされるチェック）。次に、現在の head で実際に登録されたチェックを名前単位で一覧化し、期待する集合と照合する。一部のジョブだけが先に登録・成功した状態では、表示された結果だけでは残りの必要なチェックの未登録を判定できないため、一覧に欠ける必要なチェックは他の結果にかかわらず未登録として止める。ブランチ保護で強制されないチェックも、この照合で必要な集合に含まれれば同じ扱いとする。

チェックの状態は次に区別する。分類できない状態は「未完了」として扱う。

- **未登録**: 必要なチェックが現在の head にまだ登録されていない（`no checks reported` の全件未登録だけでなく、上記の照合で一覧に欠くと判明した一部未登録も含む）。登録されるまで待ってから再確認する。通過扱いにしない。
- **実行中**: 実行中・実行待ち（pending / in_progress / queued 等）。完了を待つ。
- **失敗**: 失敗したチェックがある。原因に対応し、現在の head で再実行して通過するまでマージしない。
- **対象外スキップ**: パスフィルター等で対象外となり意図的にスキップされたチェックで、上記の必要なチェックの集合に含まれないもの。これは通過扱いでよい。必要なチェック自体が対象外スキップで消えている場合は未登録・未完了として扱う。

旧ベース・旧 head 時点の成功表示や、「競合なし」（mergeable: clean）という表示だけでは続行しない。ベースが進んだ後は最新ベースを取り込み、現在の head でチェックを再実行してから判定する。

未解決スレッドは、REST の comments / reviews だけでは解決状態を取得できないため、GitHub UI または解決状態付きのレビュー スレッド一覧（GraphQL の `reviewThreads` の `isResolved` 等）を全件取得する（ページをまたぐ場合は最後まで取得する）。未解決のスレッドを指摘内容と現在の head の修正内容と 1 件ずつ照合し、解決済みのスレッドは再処理しない。返信手順は指摘への返信・解消に使い、解決状態の判定には使わない。

- 修正済みの指摘: 修正内容を確認し、[github-pr-review-response](skills/github-pr-review-response/SKILL.md) の手順で返信・解消する。対応後はスレッド一覧を再取得し、解決状態を確認する。
- 要対応の指摘（未修正、または修正が指摘内容と一致しない）: マージを止め、修正と返信・解消を先行する。対応後はスレッド一覧を再取得し、未解決が残っていないことを確認してからマージする。

### 同一 Issue の複数 PR 突合と競合解消後の再検証

同一 Issue に対する PR が複数ある場合は、先行する PR のマージ状態から順に次を突合する。

1. **既存の統合内容**: 先行 PR が既に `main` へ統合した内容を、最新ベースとの差分で特定する。
2. **固有差分**: 後続 PR に残る、ベースへ未統合の固有の変更範囲を特定する。
3. **回帰テスト**: 固有差分に対応する既存テスト・回帰テストがあるかを確認する。

突合の結果、後続 PR が既存の統合内容の重複だけであればマージせず、重複である根拠を示してクローズする。固有差分がある場合は二重マージや巻き戻しにならないよう、最新ベースを取り込んで再検証してから扱う。既に統合済みの内容を逆向きに取り込んだり、統合済みの実装を削除・巻き戻したりしない。

競合を解消した後は、通常の提出・同期時と同じ確認に加えて次を行う。

1. 解消後の差分を、最新ベースとの差分として再確認する（解消時に意図しない変更が入っていないか）。
2. 解消内容に応じて必要なレビューを再度受ける。
3. 影響範囲の検証を再実行する（少なくとも `pnpm check`）。
4. push 後は新しい head に対する CI を確認し、必要なチェックがすべて通過することと未解決スレッドの照合を終えてからマージする。

### 順次マージの再評価と最終報告

複数 PR を順次マージする場合は、1 件マージするごとに後続 PR の確認をやり直す。前の PR で確認したベース・head・CI・レビューの結果は使い回さず、後続 PR ごとに「通常 PR のマージ直前確認」から再評価する。依存 PR（Stacked PR）は [stacked-pr.md](references/stacked-pr.md) の各層の手順に従い、各層でもこの再評価を行う。

全件の処理が終わったら、次を最終報告として整理する。

- **マージ結果**: PR ごとに、マージ済み／保留・見送りとその理由。
- **残件**: 未マージの PR、未解決スレッド、対応が必要な後続作業（フォローアップ）。
- **未検証事項**: 確認できなかった項目と、その理由（チェック未登録のまま終了したもの、再検証できなかったもの等）。

### main の必須チェック

`main` の[ルールセット](https://github.com/SatohaCC/pharmacy-domain/rules/30823158)は、GitHub Actions が報告する `Check` を必須とし、マージ前に最新の `main` への追随を求める。管理者を含めバイパスは設定していない。先行 PR でベースが進んだら作業ブランチを更新し、新しい組み合わせの結果を確認する。

- [CI](../.github/workflows/ci.yml) の `Check` は文書だけの PR でも実行する。条件付きジョブは必須チェックに含めない。ジョブ名や実行元を移行するときは、新しいチェックが PR に報告されることを確認してからルールを切り替える。
- 実効状態は `gh api repos/SatohaCC/pharmacy-domain/rules/branches/main` で確認する。`required_status_checks` に `Check`（GitHub Actions、App ID 15368）があり、`strict_required_status_checks_policy` が `true` であることを確認する。適用対象と例外は上記ルールセットで確認する。
- 設定変更の切り戻しが必要なときは、管理者が変更前の内容を確認して該当ルールセットだけを復元する。初回導入前はこのルールがなかったため、導入自体を戻す場合は無効化し、実効状態を再確認する。

## Red の変更

- 実装前に失敗を確認したテストを変更・削除する場合は、対応 Issue に対象ファイルとテスト名、変更理由、変更前の失敗証跡を記録してから進める。記録に承認は不要。
- 独立レビューでは、記録のないテストの削除、skip 化、期待値の緩和を Blocking とする。
