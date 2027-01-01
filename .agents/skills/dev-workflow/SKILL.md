---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

本 Skill は開発・レビュー・Issue/PR 運用のオーケストレーターである。該当する Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。

- 対象 Skill が明らかな場合は本ファイルと対象 Skill を同一ターンで並列読込する。運用手順不要の読み取り・要約・案作成のみの単発依頼は対象 Skill のみを参照してよい。
- 着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。
- **読み込みの差分化**: 鮮度 OK な調査パック・設計メモがある工程では確定済み範囲を再読込せず、未決と差分のみ読む。委譲時は Issue コメント URL と未決一覧に絞る。

## 入口ゲート（停止条件）

変更を伴う依頼は、先に以下のゲートを判定する。

1. **例外（Issue 不要）**: 読み取り調査・質問回答・差分レビューのみ、またはユーザーが「Issue 不要で直接やって」と明示した場合は Issue 不要（着手承認も兼ねゲート 4 免除）。
2. **要望・気づき（実装の明示依頼なし）**: Issue 起票と `issue-refinement` による精査（`refining` → `ready`）で**停止**し、実装へ進まない。
3. **実装依頼**: 対応 Issue がなければ先に起票・精査する。既存 Issue（番号・URL 指定）があれば使う。
4. **着手前の承認ゲート**: 依頼受領時点の Issue 状態と依頼種別（実装着手か起票・精査のみか）を保持する。受領時点で着手に必要なラベル（`ready`、`complexity:high` ではさらに `split:checked`）が揃い、依存が解決済みなら承認済みとみなす。受領時点で不足し精査で揃った場合は、判定結果（未決ゼロ・AC・範囲外・INV 発動判定・分割結果）を提示して着手承認を得る。未決がある場合は「未決の解消」で選択肢を表示して解決し、承認を得る。

## 着手前チェック（事前調査・分割。工程 2〜4 のゲート）

設計・Red に進む前に 1 回実施し、結果を対象 Issue のコメントへ記録する。不足が見つかってもその場で補って再チェックする。`ready` と（対象なら）`split:checked` が揃い承認を得たら、工程 5〜10 は PR 提出まで順次進める。ラベル判定は [label-and-complexity.md](references/label-and-complexity.md) を参照する。

- **未決の解消**: 振る舞いに影響する未決は「論点・選択肢 2〜3 件（推奨明示）・AC と範囲への影響」を提示して人の選択を得る。選択結果を反映し、AC・INV・難易度・分割を再チェックする。
- **事前調査チェック**: 既存パックは base SHA と本文版で鮮度検証し、影響がなければ再利用、差分があれば該当箇所だけ補う。局所修正で省略時は設計メモへ理由・前提・検証方法を記す。
- **分割チェック**: ①単一成果、②独立完了判定、③1 PR 完結、④難易度根拠の整合を確認する。`complexity:high` で `split:checked` がない場合は自動で事前調査と分割チェックを実施する。

## 依頼タイプ別の入口（単発・部分依頼）

| 依頼内容 | 呼び出す Skill | 併せて参照するリポジトリ情報 |
| --- | --- | --- |
| docs整備・OKF移行 | `docs-maintenance` | `docs/INDEX.md` |
| ドメイン型変更・用語集同期 | `domain-glossary-sync` | `docs/INDEX.md`、`pnpm gen:docs-index` |
| Issue 参照・要約・起票・分割 | `github-issue-workflow` | `.agents/project-context.md` |
| Issue の対話精査（`refining` → `ready`） | `issue-refinement` | `.github/ISSUE_TEMPLATE/work_item.yml` |
| 要求分析・AC精査・変更影響分析 | `requirements-management` | 既存の正本・仕様・関連 Issue |
| 事前調査パック作成（読み取り専用） | `pre-impl-research` | 対象 Issue・下の Skill 選択表 |
| AC 別テスト設計・Red 作成 | `test-design` | 対象 Issue・設計メモ・`.agents/verification.md` |
| E2E テスト・Playwright・ブラウザ検証 | `e2e-testing` | `.agents/verification.md` |
| TDD の Green 実装・検証 | `tdd-green-impl` | 対象 Issue・設計メモ・Red 結果・領域 Skill |
| 差分の独立コードレビューのみ | `code-review` | `.agents/project-context.md` |
| コミットメッセージ案作成・コミット実行 | `git-commit`（実行時は `code-review` → `git-commit`） | ステージ済み差分 |
| PR レビュー指摘の確認・対応・返信 | `github-pr-review-response` | 対象 PR 番号・`.agents/project-context.md` |

## 標準開発フロー（着手〜PR）

工程間の引き継ぎは [agent-delegation.md](../../references/agent-delegation.md) を参照する。

1. **要求分析・仕様確認（上位モデル）**: `requirements-management` で目的・範囲・制約・AC・未決を整理する。業務仕様変更時は [仕様を先に記載する](../../../docs/INDEX.md#仕様を先に記載する) に従う。
2. **Issue 準備・精査（上位モデル）**: `github-issue-workflow` と `issue-refinement` に従い 1 作業単位＝1 Issue を用意し、「着手前チェック」を経て `ready`（`complexity:high` は `split:checked` も）へ進める。
3. **業務例と着手承認（上位モデル）**: AC ごとの業務例を整理し、入口ゲートに従い着手承認を得る。
4. **事前調査（軽量モデル可）**: `pre-impl-research` に沿って読み取り専用で調査し、調査パックを Issue コメントへ記録する。局所修正で自明な場合は省略理由を 1 行記録して省略可。
5. **実装設計（上位モデル）**: 変更境界・実装方針・AC とテストの対応・技術的検証入口を確定し、**対象 Issue のコメントのみ**へ設計メモを記録する（コード・テストは書かない）。既存パックがある場合は差分のみ記録し、Red 担当が推測せずテストを作れる状態を終了条件とする。
6. **Red テスト実装・コミット（上位モデル。設計とは別担当）**: `test-design` に従い Red テストを作成し、期待した理由で失敗することを確認する。軽量レーン対象（`complexity:trivial` / `low` かつ保護領域外）は設計担当が続けて Red まで実施可。1 Issue＝1 worktree で `main`（または先行ブランチ）から作業ブランチを切る。Red 中間コミットは Conventional Commits 1.0.0（日本語）で行う。
7. **Green 実装（下位モデル可）**: `tdd-green-impl` と領域 Skill に従い、Red を再現してから実装する。既存テスト・Red は改変しない。詰まった場合は上位へエスカレーションする。
8. **検証・振り返りチェック（実装担当）**: `.agents/verification.md` と [verification-evidence.md](references/verification-evidence.md) に沿って検証し、`pnpm check` 通過を確認する。振り返りチェックを `.github/PULL_REQUEST_TEMPLATE.md` 形式で記録する。
9. **レビュー・コミット（レビューは別主体、コミットは実装担当）**: ステージ済み差分（Red 中間コミットがある場合は累計差分）を `code-review` に渡す。[review-eligibility-and-retrospective.md](references/review-eligibility-and-retrospective.md) で自己レビュー可・目視確認可と判定した以外は独立レビューを実施し、`git-commit` でコミットする。
10. **PR 提出・CI/レビュー対応（上位モデル）**: 1 作業単位＝1 PR（依存 PR 時は [stacked-pr.md](../../references/stacked-pr.md)）。PR 本文・CI 確認は `.agents/project-context.md`、指摘返信は `github-pr-review-response` に従う。

### 軽量レーン（trivial/low・局所修正の省略条件）

対象は `complexity:trivial` / `complexity:low` かつ保護領域外（`domain/`・認証/認可・DB・公開契約・UseCase 等に触れない）の局所修正とする。

- **省略可**: 工程 4（事前調査。省略理由を 1 行記録）、工程 9 の独立サブエージェントレビュー（`code-review` で自己レビュー可・目視確認可と判定した場合のみインライン自己レビューで代替）。分割チェックは省略しない。
- **省略不可**: push 前の全量 `pnpm check`、Red テスト作成（挙動不変の CI・設定・文書のみは理由 1 行で免除）、AC ごとの検証記録、1 Issue＝1 PR、CI 緑。

## 規約追加時の 7 層優先判定

新しい規約は文章追記前に、層 1（形）→ 層 2（静的解析）→ 層 3（テスト）→ 層 4（形式手法）→ 層 5（ランタイム）→ 層 6（CI）で機械強制できないか先に判定し、判定できない業務仕様・設計判断のみ層 7（Skill/レビュー）に残す。

## 変更領域別の Skill 選択表（オンデマンド読込）

| 対象領域・論点 | Skill または参照先 |
| --- | --- |
| Backend の変更・レビュー | `ddd-onion-bestpractices` |
| 認可・テナント境界・機密データ・ドメイン不変条件 | `secure-by-design-ddd-review` |
| Frontend の変更・レビュー | `frontend-development` |
| Material Design 3 の設計・実装・レビュー | `material-design-3` |
| Vercel へのデプロイ | `deploy-to-vercel` |
| ドメイン型（Entity・VO・Primitive・Identifier）変更・用語集同期 | `domain-glossary-sync` |
| 追加規約・ツール（AST コードモッド、形式検証等） | `.agents/project-context.md` |
