---
name: dev-workflow
description: 複数工程を伴う開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の入口として使う。単発工程の依頼は対象 Skill のみを使い、T3 Code での自動段階実行（サブエージェントによる自動進行）には使わない。
---

# 開発ワークフロー（唯一の入口）

本 Skill は開発・レビュー・Issue/PR 運用のオーケストレーターである。該当する Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。

- 対象 Skill が明らかなら本ファイルと同一ターンで並列読込する。運用手順不要の単発読み取り・要約・案作成は対象 Skill のみでよい。
- 着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。
- **読み込みの差分化**: 鮮度 OK な調査パック・設計メモがある工程では確定済み範囲を再読込せず、未決と差分のみ読む。委譲時は Issue コメント URL と未決一覧に絞る。

## 入口ゲート（停止条件）

変更を伴う依頼は、先に以下のゲートを判定する。

1. **例外（Issue 不要）**: 読み取り調査・質問回答・差分レビューのみ、またはユーザーが「Issue 不要で直接やって」と明示した場合は Issue 不要（着手承認も兼ねゲート 4 免除）。
2. **要望・気づき（実装の明示依頼なし）**: 起票→事前調査（省略可は軽量レーン）→ `issue-refinement` による精査（`refining` → `ready`）で**停止**し、実装へ進まない。
3. **実装依頼**: 対応 Issue がなければ起票→事前調査→精査する。既存 Issue（番号・URL 指定）があれば使う。
4. **着手承認**: 受領時の Issue 状態と依頼種別（実装か起票・精査のみか）を記録する。受領時に `ready`（`complexity:high` は `split:checked` も）で依存解決済みなら、実装依頼は承認済み。精査で条件が揃った場合は未決ゼロ・AC・範囲外・INV・分割結果を提示して承認を得る。未決は選択肢を提示して解消する。

## 着手前チェック（事前調査・精査・分割。工程 2〜3 のゲート）

設計・Red 前に一度実施して Issue コメントへ記録する。不足は補って再チェックする。`ready` は「やりたいこと（目的・業務例・AC・範囲外・適用 INV・分割要否）」が明確になった時点で付与し、実装設計の完了は条件にしない。`ready`（対象なら `split:checked`）と承認後、工程 4〜9 を PR まで進める。すでに `ready`（かつ調査パック鮮度 OK）で渡された Issue は既存調査パックの鮮度確認のみで工程 4（実装設計）から開始できる。ラベル判定は [label-and-complexity.md](references/label-and-complexity.md) を参照。

- **未決**: 振る舞いに影響する論点は選択肢 2〜3 件と推奨、AC・範囲への影響を示して選択を得る。反映後、AC・INV・難易度・分割を再確認。
- **事前調査**: 既存パックを base SHA と本文版で検証し、影響がなければ再利用、差分だけ補う。局所修正で省略する場合は設計メモに理由・前提・検証方法を記す。
- **分割**: 成果の単一性・独立判定・1 PR 完結・難易度根拠を確認。`complexity:high` で `split:checked` がなければ調査・分割チェックを行う。

## 依頼タイプ別の入口（単発・部分依頼）

| 依頼内容 | 呼び出す Skill | 併せて参照するリポジトリ情報 |
| --- | --- | --- |
| docs整備・OKF移行 | [docs-maintenance.md](references/docs-maintenance.md)（`pnpm check:docs` / `pnpm gen:docs-index` 等） | `docs/INDEX.md` |
| ドメイン型変更・用語集同期 | `ddd-onion-bestpractices` | `docs/INDEX.md`、`pnpm gen:docs-index`、`pnpm check:docs-glossary` |
| Issue 参照・要約・起票・分割 | `github-issue-workflow` | `.agents/project-context.md` |
| Issue の対話精査（`refining` → `ready`） | `issue-refinement` | `.github/ISSUE_TEMPLATE/work_item.yml` |
| 要求分析・AC精査・変更影響分析 | `requirements-management` | 既存の正本・仕様・関連 Issue |
| 事前調査パック作成（読み取り専用） | `pre-impl-research` | 対象 Issue・下の Skill 選択表 |
| AC 別テスト設計・Red 作成 | `test-design` | 対象 Issue・設計メモ・`.agents/verification.md` |
| E2E テスト・Playwright・ブラウザ検証 | `e2e-testing` | `.agents/verification.md` |
| TDD の Green 実装・検証 | `tdd-green-impl` | 対象 Issue・設計メモ・Red 結果・領域 Skill |
| 差分の独立コードレビューのみ | `code-review` | `.agents/project-context.md` |
| コミットメッセージ案作成・コミット実行 | `git-commit`（実行時は `code-review` → `git-commit`） | ステージ済み差分 |
| PR レビュー指摘の確認・対応・返信 | `github-issue-workflow`（PR レビュー対応節） | 対象 PR 番号・`.agents/project-context.md` |

## 標準開発フロー（着手〜PR）

工程間の受け渡しは [agent-delegation.md](../../references/agent-delegation.md) に従う。

1. **起票（軽い・自由形式）**: 目的・課題を自由形式で起票（`refining`）。既存 Issue があれば使い、`github-issue-workflow` で重複・親子を確認。
2. **事前調査（下位可・読み取り専用）**: `pre-impl-research` で現状・規約・テスト・未決・分割候補を調べパックを Issue コメントへ記録。局所修正は理由 1 行で省略可。既存 `ready`（パック鮮度 OK）は鮮度確認のみで工程 4 へ。
3. **精査・`ready` 確定・承認（上位）**: パック（省略時は理由・前提）を根拠に `requirements-management`・`github-issue-workflow`・`issue-refinement` で業務例・AC・範囲外・INV・分割を確定し、機械検査後に `ready`（high は `split:checked` も）と承認を得る。仕様変更は [仕様を先に記載する](../../../docs/INDEX.md#仕様を先に記載する) に従う。
4. **実装設計（上位）**: 変更境界・方針・AC とテスト・技術検証入口を確定し、設計メモを**対象 Issue のコメントのみ**へ記録（コード・テストなし）。既存パックは差分のみ記録し、Red 担当が推測せずテストできる状態にする。
5. **Red（上位、設計と別担当）**: `test-design` に沿ってテストを作り、期待理由で失敗することを確認。保護領域外の low/trivial は設計担当が Red まで続けてよい。1 Issue＝1 worktree、`main`（依存時は先行ブランチ）起点。中間コミットは日本語 Conventional Commits。
6. **Green（下位可）**: `tdd-green-impl` と領域 Skill に沿い、Red を再現して実装。既存テスト・Red は変えず、詰まれば上位へ。
7. **検証・振り返り**: `.agents/verification.md` と [verification-evidence.md](references/verification-evidence.md) に従い `pnpm check` を確認し、PR テンプレート形式で記録。`.agents/skills/` または `.agents/scripts/` を変更した PR では、提出前に `node .agents/scripts/check-skills.mts && node .agents/scripts/sync-skill-references.mts --check` も実行して証拠に記録する。
8. **レビュー・コミット**: ステージ済み差分（Red 中間コミットがあれば累計差分）を `code-review` へ渡す。[review-eligibility-and-retrospective.md](references/review-eligibility-and-retrospective.md) で自己レビュー可・目視確認可と判定した場合以外は独立レビューし、`git-commit` でコミット。
9. **PR・CI・レビュー対応（上位）**: 1 作業単位＝1 PR（依存時は [stacked-pr.md](../../references/stacked-pr.md)）。本文と CI は `.agents/project-context.md`、指摘返信は `github-issue-workflow`（PR レビュー対応節）に従う。

### 軽量レーン（trivial/low・局所修正の省略条件）

対象は `complexity:trivial` / `complexity:low` で、`domain/`・認証/認可・DB・公開契約・UseCase 等の保護領域に触れない局所修正。

- **省略可**: 工程 2（事前調査。理由を 1 行記録）と、`code-review` が許可した工程 8 の独立レビュー（インライン自己レビューに代替）。分割チェックは必須。
- **省略不可**: push 前の全量 `pnpm check`、Red（挙動不変の CI・設定・文書のみ理由 1 行で免除）、AC 別検証記録、1 Issue＝1 PR、CI 緑。

## 規約追加時の 7 層優先判定

新しい規約は文章追記前に、層 1（形）→ 層 2（静的解析）→ 層 3（テスト）→ 層 4（形式手法）→ 層 5（ランタイム）→ 層 6（CI）で機械強制できないか先に判定し、判定できない業務仕様・設計判断のみ層 7（Skill/レビュー）に残す。

## 変更領域別の Skill 選択表（オンデマンド読込）

| 対象領域・論点 | Skill または参照先 |
| --- | --- |
| Backend・ドメイン型・用語集同期の変更・レビュー | `ddd-onion-bestpractices` |
| 認可・テナント境界・機密データ・ドメイン不変条件 | `code-review`（セキュアバイデザイン観点・`references/security-by-design.md`） |
| Frontend・Material Design 3 の変更・レビュー | `frontend-development` |
| Vercel へのデプロイ | `.agents/references/deploy-to-vercel.md` |
| 追加規約・ツール（AST コードモッド、形式検証等） | `.agents/project-context.md` |
