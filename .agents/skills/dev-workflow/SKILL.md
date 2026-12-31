---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

この Skill は開発・レビュー・Issue/PR 運用のオーケストレーターである。該当する Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。

- 対象 Skill が明らかな場合は本ファイルと対象 Skill を同一ターンで並列読込する。運用手順不要の読み取り・要約・案作成のみの単発依頼（例: 既存 Issue 要約 → [github-issue-workflow](../github-issue-workflow/SKILL.md) のみ）は対象 Skill のみを参照してよく、`agent-delegation.md` や `.agents/project-context.md` / `.agents/verification.md` の読込は不要とする。運用手順が必要な単発依頼は対象 Skill と `.agents/project-context.md` / `.agents/verification.md` を並列読込する。複数工程を伴う通常開発では本ファイルを入口として [agent-delegation.md](../../references/agent-delegation.md) および工程別・変更領域別の Skill と必要なリファレンスを参照する。
- 着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。

## 入口ゲート（停止条件）

変更を伴う依頼は、先に以下のゲートを判定する。

1. **例外（Issue 不要）**: 読み取り調査・質問回答・差分レビューのみ、またはユーザーが「Issue 不要で直接やって」と明示した場合は Issue 不要（後者は着手承認も兼ねゲート 4 免除）。
2. **要望・気づき（実装の明示依頼なし）**: Issue 起票と [issue-refinement](../issue-refinement/SKILL.md) による精査（`refining` → `ready`）で**停止**し、実装へ進まない。
3. **実装依頼**: 対応 Issue がなければ先に起票・精査する。既存 Issue（番号・URL 指定）があれば使う。
4. **着手前の承認ゲート**: 実装着手前に `ready` 判定結果（未決ゼロ・AC・範囲外・INV 発動判定。分割時は親子 URL・ケース案を含む）を提示し承認を得る。既に `ready` 状態の Issue を指定した着手依頼は承認済みとみなす。

## ラベル運用と精査正本

- 難易度（`complexity:*`）・種別ラベルは [github-issue-workflow](../github-issue-workflow/SKILL.md#難易度ラベルの判定と付与) と `.agents/project-context.md` に従う。
- `refining` ↔ `ready` の遷移条件と差し戻し手順は [issue-refinement](../issue-refinement/SKILL.md#ラベル遷移と差し戻しルール) を正本とする。

## 依頼タイプ別の入口（単発・部分依頼）

| 依頼内容 | 呼び出す Skill | 併せて参照するリポジトリ情報 |
| --- | --- | --- |
| docs整備・OKF移行 | [docs-maintenance](../docs-maintenance/SKILL.md) | `docs/INDEX.md` |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集同期 | [domain-glossary-sync](../domain-glossary-sync/SKILL.md) | `docs/INDEX.md`、`pnpm gen:docs-index`、`pnpm check:docs-glossary` |
| Issue の参照・要約・進捗確認 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | — |
| Issue の下書き・起票・分割 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | `.agents/project-context.md` |
| Issue の対話精査（`refining` → `ready`） | [issue-refinement](../issue-refinement/SKILL.md) | [work_item.yml](../../../.github/ISSUE_TEMPLATE/work_item.yml) |
| 要求分析・仕様化・AC精査・変更影響分析 | [requirements-management](../requirements-management/SKILL.md) | 既存の正本・仕様・関連 Issue |
| ケース設計・単体/統合/ブラウザテスト | [test-design](../test-design/SKILL.md) | 担当 AC、`.agents/verification.md` |
| E2E テスト設計・Playwright 実装・ブラウザ検証 | [e2e-testing](../e2e-testing/SKILL.md) | `.agents/verification.md` |
| 実装前の事前調査パック作成（読み取り専用） | [pre-impl-research](../pre-impl-research/SKILL.md) | 対象 Issue・下の Skill 選択表 |
| TDD の Red（失敗テスト）作成 | [test-design](../test-design/SKILL.md) | 対象 Issue・調査パック・`.agents/verification.md` |
| TDD の Green 実装・検証・証跡（テスト改変禁止） | [tdd-green-impl](../tdd-green-impl/SKILL.md) | 対象 Issue・設計メモ・Red 結果・領域 Skill |
| 差分の独立コードレビューのみ | [code-review](../code-review/SKILL.md) | `.agents/project-context.md` |
| コミットメッセージ案の作成・修正のみ | [git-commit](../git-commit/SKILL.md) | ステージ済み差分・変更内容 |
| Git コミットの実行 | [code-review](../code-review/SKILL.md) → [git-commit](../git-commit/SKILL.md) | — |
| PR レビュー指摘の確認・対応・返信 | [github-pr-review-response](../github-pr-review-response/SKILL.md) | 対象 PR 番号・リポジトリ |
| PR のマージ（単独・複数・依存あり） | [github-pr-review-response](../github-pr-review-response/SKILL.md)（未解決指摘がある場合） | 通常 PR は [project-context.md](../../project-context.md) の「PR 提出・Stacked PR・CI 確認の手順」、依存 PR は [stacked-pr.md](../../references/stacked-pr.md) |

T3 Code で `issue-router` の利用を明示された場合のみ、[issue-router](../issue-router/SKILL.md) にサブエージェント（`delegate_task`）による工程ルーティングを委ねる。委譲された各担当は以下の標準工程のうち指定された範囲を実行する。

## 標準開発フロー（着手〜PR）

モデル分担と工程間の引き継ぎは [agent-delegation.md](../../references/agent-delegation.md) に従う。

1. **要求分析・仕様確認（上位モデル）**: [requirements-management](../requirements-management/SKILL.md) で目的・範囲・制約・観測可能な AC・未決事項を整理する。認可・テナント境界・機密・ドメイン不変条件は許可・拒否時の結果を AC に含める。業務仕様を変える場合は [仕様を先に記載する](../../../docs/INDEX.md#仕様を先に記載する) 手順に従う。
2. **Issue 準備・精査（上位モデル）**: [github-issue-workflow](../github-issue-workflow/SKILL.md) と [project-context.md](../../project-context.md) に従い、1 作業単位＝1 Issue（複数なら親＋サブ Issue）を用意する。[issue-refinement](../issue-refinement/SKILL.md) で未決を解消し、`refining` から `ready` へ進める。
3. **ケース設計と着手承認（上位モデル）**: [test-design](../test-design/SKILL.md) で AC ごとのケース案を整理し、入口ゲートに従い `ready` 判定を提示して着手承認を得る。
4. **事前調査（軽量モデル可）**: [pre-impl-research](../pre-impl-research/SKILL.md) に沿って読み取り専用で調査し、影響範囲・類似実装・検証経路を引き継ぐ。局所修正では事前調査工程を省略できる。
5. **最小設計（上位モデル）**: [requirements-management](../requirements-management/SKILL.md) と変更領域の Skill に沿って、変更境界・実装方針・AC とテストの対応を定める。あわせて **既存データ・設定との互換**（旧形式で新機能が使えるか、保存だけで意図しない値に変わらないか）と **可視性**（権限なし・別店舗・認証再確認中に一覧・検索・キャッシュから漏れないか）を 1 行ずつ確認して記録する。記録先は **対象 Issue のコメントのみ** とし（チャット出力のみ・リポジトリ内ファイル保存での引き継ぎは不可）、次の担当へ渡す成果物と参照先の詳細は [agent-delegation.md](../../references/agent-delegation.md) を正本とする。
6. **Red テスト実装・コミット（上位モデル）**: [test-design](../test-design/SKILL.md) に従って Red テストを作成し、期待した理由で失敗することを確認する。アプリの挙動を変更しない作業で Red が該当しない場合は、その理由と代わりの検証を記録する。1 Issue＝1 worktree とし、Issue 専用の worktree を用意してその中で `main`（依存 PR がある場合は先行ブランチ）から作業ブランチを切る。以降の工程は同一 worktree 内で順次進め、別 Issue の worktree は使わない。Red の中間コミットは意図的な失敗テストを含むため、[git-commit](../git-commit/SKILL.md) の前提のうちテスト通過とコミット前レビューを例外として免除し、ステージ内容確認と Conventional Commits 1.0.0（日本語）のみを適用する（独立レビューは工程9で累計差分として実施する）。工程別にコミット権限が指定されている場合は、指定された工程へ引き渡す。
7. **Green 実装（下位モデル可）**: [tdd-green-impl](../tdd-green-impl/SKILL.md) と変更領域の Skill に従い、Red を再現してから実装する。既存テスト・Red は改変しない。テスト失敗が続くなど下位モデルが詰まった場合は、上位モデルにエスカレーションするか、停止して報告する。Red の変更・削除が必要な場合は上位担当へ返し、[project-context.md の「Red の変更」](../../project-context.md#red-の変更) に従い対応 Issue に記録する。
8. **検証・振り返りチェック（実装担当。Green を担当した下位モデルも可）**:
   - [verification.md](../../verification.md)（利用者経路をまたぐ場合は [e2e-testing](../e2e-testing/SKILL.md)）に沿って検証し、確認できない条件と理由を残す。移行対象文書またはドメイン型（Entity・VO・Primitive・Identifier）を追加・改名・削除した場合は、[domain-glossary-sync](../domain-glossary-sync/SKILL.md)・[docs-maintenance](../docs-maintenance/SKILL.md) および AGENTS.md に従って用語集を更新し、`pnpm gen:docs-index`・`pnpm check:docs-glossary`・`pnpm check:docs` を実行する。
   - `git status`・差分と `pnpm check` 通過を確認し、実装者の振り返りチェック（[code-review](../code-review/SKILL.md#独立レビュー前の振り返りチェック)）を [PULL_REQUEST_TEMPLATE.md](../../../.github/PULL_REQUEST_TEMPLATE.md) 形式で記録する。
9. **レビュー・コミット（レビューは設計・実装と別主体の上位モデルまたは独立レビュワー。コミットは実装担当）**:
   - ステージ済み差分を [code-review](../code-review/SKILL.md) に渡す（`complexity:trivial` / `low` かつ保護領域外・局所修正は軽量レーン＝インライン自己レビュー可）。 工程6に独立レビュー未実施の Red 中間コミットがある場合は、ステージ済み差分に加え、Red テストと契約骨格を含む累計差分（例: ベースブランチとの分岐点からステージ済みの状態までの差分）も渡す。Blocking 修正後は再ステージ・再検証し、同じレビュワーで再確認する。
   - [git-commit](../git-commit/SKILL.md) に従い Conventional Commits 1.0.0（日本語）でコミットする。
10. **PR 提出・CI/レビュー対応（上位モデル）**: 1 作業単位＝1 PR（依存 PR 時は [stacked-pr.md](../../references/stacked-pr.md)）。提出・CI 確認は [project-context.md](../../project-context.md)、指摘返信は [github-pr-review-response](../github-pr-review-response/SKILL.md) に従う。マージを依頼された場合は、提出・CI 確認に加えて [project-context.md](../../project-context.md) のマージ直前確認・チェック状態判定・未解決スレッド照合・順次マージの再評価と最終報告に従う（依存 PR では [stacked-pr.md](../../references/stacked-pr.md) の各層手順と併用し、各層にも共通基準を適用する）。

### 軽量レーン（trivial/low・局所修正の省略条件。AC-06）

対象は `complexity:trivial` / `complexity:low` かつ保護領域外（`domain/`・認証/認可・DB マイグレーション・公開 API 契約に触れない）の局所修正とする。

- **省略可**: 工程 4（事前調査。影響範囲が差分から自明な場合）、工程 9 の独立サブエージェントレビュー（[code-review](../code-review/SKILL.md) の軽量レーン＝インライン自己レビューで代替）、ローカル全量の `pnpm check`（`pnpm check:changed`＋CI 全量で代替。詳細は [verification.md](../../verification.md)）。
- **省略不可**: Red テストの作成（アプリ挙動不変の CI・設定・文書のみの変更は理由 1 行の記録で免除。工程 6 参照）、受入条件ごとの検証記録、ドメイン型変更時の用語集・索引の同 PR 更新、1 Issue＝1 PR、CI 緑。

## 規約追加時の 7 層優先判定

新しい規約や再発防止策を文章追記する前に、層 1〜6 で機械強制できないか先に判定する。

1. **層 1（形）**: 型・不変条件型・モジュール境界・AST コードモッド。
2. **層 2（静的解析）**: リンター・型検査・依存境界・未使用コード検出。
3. **層 3（テスト）**: 統合・E2E・プロパティベース・ミューテーションテスト。
4. **層 4（形式手法）**: SMT ソルバー（Z3）等による網羅検証。
5. **層 5（ランタイム）**: ガード・構造化ログ・分散トレース。
6. **層 6（CI）**: CI ゲートによる自動検知。
7. **層 7（判断）**: 上記で判定できない業務仕様・設計判断・エッジケースのみ Skill/レビューに残す（定型文縛りの手続き門番は増やさない）。

## 変更領域別の Skill 選択表（オンデマンド読込）

関係する行だけを読む。コメント・docstring の言語規約は `.agents/project-context.md` に従う。

| 対象領域・論点 | Skill または参照先 |
| --- | --- |
| Backend の変更・レビュー | [ddd-onion-bestpractices](../ddd-onion-bestpractices/SKILL.md) |
| 認可・テナント境界・機密データ・ドメイン不変条件 | [secure-by-design-ddd-review](../secure-by-design-ddd-review/SKILL.md) |
| Frontend の変更・レビュー | [frontend-development](../frontend-development/SKILL.md) |
| Material Design 3 の設計・実装・レビュー | [material-design-3](../material-design-3/SKILL.md) |
| Vercel へのデプロイ | [deploy-to-vercel](../deploy-to-vercel/SKILL.md) |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集同期 | [domain-glossary-sync](../domain-glossary-sync/SKILL.md) |
| 追加規約・ツール（AST コードモッド、形式検証等） | `.agents/project-context.md` |
| 文体レビュー | [文体レビューの参照先](../frontend-development/references/frontend.md#文体レビュー) |

## 合意済み要求の変更・検証報告

- 合意済み AC・範囲の変更が必要なら [requirements-management の変更影響分析](../requirements-management/SKILL.md) を行い、合意後に正本・Issue・テスト・PR を更新する。
- 結果は AC ID ごとにケース・コマンド・観測結果・未確認範囲を簡潔に示し、Issue と PR の URL をペアで記載する。
