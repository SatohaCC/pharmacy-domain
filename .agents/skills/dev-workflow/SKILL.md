---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

この Skill は開発・レビュー・Issue/PR 運用のオーケストレーターである。該当する Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。

- 対象 Skill が明らかな場合は本ファイルと対象 Skill を同一ターンで並列読込する。運用手順不要の読み取り・案作成のみの単発依頼は対象 Skill のみ、運用手順が必要な単発依頼は対象 Skill と `.agents/project-context.md` / `.agents/verification.md` を並列読込してよい。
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

## 標準開発フロー（着手〜PR）

モデル分担や外部エージェント（`codex exec` 等）への委譲手順は [agent-delegation.md](../../references/agent-delegation.md) を参照する。単一モデルで実行する場合も、同じ工程分離と Red 改変禁止ルールを守る。

1. **要求分析・仕様確認**: [requirements-management](../requirements-management/SKILL.md) で目的・範囲・制約・観測可能な AC・未決事項を整理する。認可・テナント境界・機密・ドメイン不変条件は許可・拒否時の結果を AC に含める。業務仕様の変更を伴う場合は `docs/INDEX.md` と [docs-maintenance](../docs-maintenance/SKILL.md) に従い仕様を先に更新する。
2. **Issue 準備・精査**: [github-issue-workflow](../github-issue-workflow/SKILL.md) と `.agents/project-context.md` に従い 1 作業単位＝1 Issue（複数なら親＋サブ Issue 紐付け）を用意し、[issue-refinement](../issue-refinement/SKILL.md) で未決ゼロ化（`refining` → `ready`）する。
3. **ケース設計と着手承認**: [test-design](../test-design/SKILL.md) で AC ごとのケース案を整理し、入口ゲートに従い `ready` 判定を提示して着手承認を得る。
4. **事前調査（軽量モデル可・読み取り専用）**: [pre-impl-research](../pre-impl-research/SKILL.md) で関連ファイル・類似実装・横断呼び出し元を調査パック化する（局所修正は省略可）。
5. **最小設計（上位モデル）**: 1 作業ブランチ＝1 Issue で `main`（依存 PR がある場合は先行ブランチ）から作業ブランチを切る（worktree 禁止等の Git 制約は `AGENTS.md` に従う）。調査パックの認可境界（`INV-A1`）・横断影響（`INV-C1`）を裏取りし、下の Skill 選択表から該当する領域 Skill を読んで最小設計メモと契約骨格を用意する（局所修正は 2〜3 行メモ可）。最小設計メモはファイルまたは Issue コメントとして残す（モデル間で文脈が共有されないため、会話内だけの受け渡しにしない）。
6. **Red テスト実装・コミット（上位モデル）**: [test-design](../test-design/SKILL.md)（ブラウザ経路は [e2e-testing](../e2e-testing/SKILL.md)）に従い、意図したアサーションで失敗する Red テストを実装・失敗確認し、契約骨格とあわせて [git-commit](../git-commit/SKILL.md) でコミットする（この中間コミットは独立レビュー不要）。
7. **Green 実装（下位モデル可）**: 設計メモ・契約骨格・Red テストを入力に、[tdd-green-impl](../tdd-green-impl/SKILL.md) に従いプロダクションコードのみ実装して Red を通す（既存テスト・Red 改変禁止。やむを得ず Red を変更・削除する場合は `.agents/project-context.md` の「Red の変更」節に従い対応 Issue へ記録する。未決の重要論点を黙って先送りしない）。下位モデルでテスト失敗が続く等で詰まった場合は、自己判断で粘らず上位モデルへエスカレーションするか、止めて報告する。
8. **検証・振り返りチェック**: `.agents/verification.md`（利用者経路をまたぐ場合は [e2e-testing](../e2e-testing/SKILL.md)）に沿って実行し、移行対象文書やドメイン型を変更した場合は [docs-maintenance](../docs-maintenance/SKILL.md) に従い `pnpm gen:docs-index` と `pnpm check:docs` を通す。確認できない条件と理由を残し、実装者の振り返りチェック（[code-review](../code-review/SKILL.md#独立レビュー前の振り返りチェック)）を [PULL_REQUEST_TEMPLATE.md](../../../.github/PULL_REQUEST_TEMPLATE.md) 形式で記録する。
9. **レビュー・コミット（設計・実装と別主体）**: `git status`・`git diff --cached` と `pnpm check` 通過を確認し、ステージ済み差分と確認証跡を [code-review](../code-review/SKILL.md) に渡す。レビュー主体は設計・実装と別主体（上位モデルまたは独立レビュワー）とし、独立性を要とする（`complexity:trivial` / `low` かつ保護領域外・局所修正は軽量レーン＝インライン自己レビュー可）。Blocking 修正後は再ステージ・再検証し、同じレビュワーで再確認したうえで [git-commit](../git-commit/SKILL.md)（Conventional Commits 1.0.0・日本語）でコミットする。
10. **PR 提出・CI/レビュー対応**: 1 作業単位＝1 PR（依存 PR 時は [stacked-pr.md](../../references/stacked-pr.md)）。提出・CI 確認は `.agents/project-context.md`、指摘返信は [github-pr-review-response](../github-pr-review-response/SKILL.md) に従う。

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
| 追加規約・ツール（AST コードモッド、形式検証等） | `.agents/project-context.md` |
| 文体レビュー | [文体レビューの参照先](../frontend-development/references/frontend.md#文体レビュー) |

## 合意済み要求の変更・検証報告

- 合意済み AC・範囲の変更が必要なら [requirements-management の変更影響分析](../requirements-management/SKILL.md) を行い、合意後に正本・Issue・テスト・PR を更新する。
- 結果は AC ID ごとにケース・コマンド・観測結果・未確認範囲を簡潔に示し、Issue と PR の URL をペアで記載する。
