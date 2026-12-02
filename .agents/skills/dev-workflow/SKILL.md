---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill とプロジェクト固有手順を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

この Skill は、このリポジトリにおける開発・レビュー・Issue/PR 運用のオーケストレーター兼プロジェクトアダプタである。複数工程や変更を伴う開発ではこの Skill を入口として該当する汎用 Skill とプロジェクト固有手順（`references/`）を呼び分ける。

- **並列読込と単発依頼のショートカット**: 依頼内容から対象 Skill が明らかな場合は、このファイルと対象 Skill を同一ターンで並列読込する。プロジェクト固有手順が不要な読み取り・案作成のみの単発依頼は対象 Skill のみ直接読んでよく、固有手順が必要な単発依頼は対象 Skill と該当 `references/*.md` を同一ターンで並列読込してよい。
- 依頼着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。

## 依頼タイプ別の入口（単発・部分依頼のルーティング）

フルフローではなく特定の作業だけを依頼された場合は、以下の表から必要な Skill とプロジェクト固有リファレンスだけを選んで実行する。

| 依頼内容 | 呼び出す Skill | 併せて参照するプロジェクト固有情報 |
| --- | --- | --- |
| Issue の参照・要約・進捗確認 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | — |
| Issue の下書き・起票・分割 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | [プロジェクト固有手順](references/project-context.md)（テンプレート・ラベル基準） |
| 要求の聞き取り・仕様化・変更影響分析 | [requirements-management](../requirements-management/SKILL.md) | 既存の正本・仕様・関連 Issue |
| QA 観点での要求精査・受入条件（`AC-01` 形式）化 | [qa-requirements-refiner](../qa-requirements-refiner/SKILL.md) | 既存の正本・仕様 |
| 受入条件からのテスト観点・仕様・ケース設計 | [qa-test-designer](../qa-test-designer/SKILL.md) → [test-design](../test-design/SKILL.md) | 対象の受入条件（`AC-*`）・リスク・未決事項 |
| 単体・統合・ブラウザテストの設計・レビュー | [test-design](../test-design/SKILL.md) | [検証手順](references/verification.md) |
| E2E テスト設計・Playwright 実装・自然言語ブラウザ検証 | [e2e-testing](../e2e-testing/SKILL.md) | [検証手順](references/verification.md) |
| 差分の独立コードレビューのみ | [code-review](../code-review/SKILL.md) | [プロジェクト固有手順](references/project-context.md)（規約・静的検査前提） |
| コミットメッセージ案の作成・修正のみ | [git-commit](../git-commit/SKILL.md)（Conventional Commits 節のみ） | ステージ済み差分・変更内容 |
| Git コミットの実行 | [code-review](../code-review/SKILL.md) → [git-commit](../git-commit/SKILL.md) | [リンター化判断ゲート](references/lint-review-gate.md) |
| PR レビュー指摘の確認・対応・返信 | [github-pr-review-response](../github-pr-review-response/SKILL.md) | 対象 PR 番号・リポジトリ |

## 着手から PR 提出まで（標準開発フロー）

1. **機能追加・変更の要求を分析する。**
   - [requirements-management](../requirements-management/SKILL.md) を使い、既存仕様や依頼をもとに、目的、対象の利用者と範囲、制約、受入条件、未決事項を整理する。
   - 曖昧さの解消や品質リスク・観測可能な受入条件（`AC-01` 形式）への落とし込みが必要な場合は、[qa-requirements-refiner](../qa-requirements-refiner/SKILL.md) を併用する。
   - 認可・テナント境界・機密データ・ドメイン不変条件に関わる変更では、下の選択表に従い、要求分析と設計の段階から許可・拒否時の結果を受入条件にする。
   - 既存の合意を使い、実装範囲や受入条件を左右する未決事項は、影響する作業の着手前に確認する。
2. **Issue を用意し、作業単位を決める。**
   - [github-issue-workflow](../github-issue-workflow/SKILL.md) に [プロジェクト固有手順](references/project-context.md) のテンプレート・ラベル基準を組み合わせて適用する。
   - 既存 Issue を含め、各作業単位を個別に検証・レビューできるか確認する。作業が一単位なら Issue 一件を再利用または起票する。複数なら親 Issue に全体の目的と受入条件を記し、各サブ Issue を再利用または起票して親に紐付ける。正本となる仕様があれば参照先を付ける。
   - 複数に分割する場合は、サブ Issue の起票または再利用と親子の紐付けを GitHub 上で確認した時点で作業を止める。親 Issue と各サブ Issue の URL、対象範囲、受入条件を提示し、着手するサブ Issue の承認をユーザーに求める。明示的な承認を受けたサブ Issue についてのみ工程 3 へ進む。既存のサブ Issue を指定して着手を依頼された場合は、その依頼を当該 Issue の着手承認とする。
3. **作業単位ごとに調査・設計・実装する。**
   - 作業ブランチ一つに、対象の Issue またはサブ Issue 一件を対応させる。
   - 実装前に [AGENTS.md](../../../AGENTS.md) および下の「変更領域別の規約・技術 Skill 選択表」から該当する規約と技術 Skill だけを読み、担当の完了条件に沿って進める。
   - 作業中に独立して検証・レビューできる別の成果が見つかった場合は、追加の変更を取り込む前に作業単位を見直す。
4. **テストを設計し、作業に合わせて検証する。**
   - 変更目的に合う検証方針を「作業に合わせた検証」と [検証手順](references/verification.md) から選ぶ。
   - テストを設計・追加・修正するときは [test-design](../test-design/SKILL.md) を使い、対象 Issue の受入条件から検証ケースを選ぶ（受入条件から網羅的に分解する場合は先に [qa-test-designer](../qa-test-designer/SKILL.md) を使う）。サブ Issue では親 Issue や正本を参照し、担当範囲の条件を使う。
   - ブラウザから API や保存先までなど、利用者経路がまたぐ境界を実際に通す必要がある場合は [e2e-testing](../e2e-testing/SKILL.md) と [検証手順](references/verification.md) を使う。
5. **コミット前レビュー・リンター化判断・コミットを行う。**
   - `git status` と `git diff --cached` を確認し、`pnpm check`（少なくとも `pnpm check:paths` と関連する lint / 型チェック / テスト）が通過していることを確認する。
   - [code-review](../code-review/SKILL.md) を起動し、ステージ済み差分（`git diff --cached`）と共に対象 Issue・担当受入条件・検証結果と未確認の範囲・[プロジェクト固有手順](references/project-context.md) の規約と静的検査前提を渡す。
   - 認可・テナント境界・機密データ・ドメイン不変条件に影響する差分では、下の選択表の規約とレビュー Skill をコードレビューの入力に追加する。
   - [リンター化判断ゲート](references/lint-review-gate.md) に従い、`.cache/lint-review/failure-summary.md` を確認してリンター化可否を判断し、`mark-reviewed` を実行する。
   - [git-commit](../git-commit/SKILL.md) に従い、ステージ済み差分と一致する Conventional Commits 1.0.0（日本語）メッセージでコミットする。
6. **作業単位ごとに PR を提出し、CI とレビューを確認する。**
   - 分割した場合はサブ Issue 一件につき PR を一件ずつ提出する。作業が一単位なら Issue 一件と PR 一件で完結させる。同じ作業単位のオープンな PR があれば更新する。
   - 具体的な PR 提出・ベースブランチ・Stacked PR 同期・`gh pr edit` フォールバック・CI 確認の手順は [プロジェクト固有手順](references/project-context.md) に従う。
   - 提出後や追加 push 後にレビュー指摘が見つかった場合や、既存 PR のレビュー対応を依頼された場合は、[github-pr-review-response](../github-pr-review-response/SKILL.md) を使い、各指摘の返信確認まで進める。

## 変更領域別の規約・技術 Skill 選択表（オンデマンド読込）

変更対象に関係する行だけを読む。関係ない領域の Skill は読み込まない。

| 対象領域・論点 | 読む規約（プロジェクト固有） | 呼び出す技術 Skill |
| --- | --- | --- |
| 全般（コメント・docstring） | [コーディング規約](../../rules/coding-style.md) | — |
| 認可・テナント境界・機密データ・ドメイン不変条件 | [セキュアバイデザイン規約](../../rules/security-by-design.md) | [secure-by-design-ddd-review](../secure-by-design-ddd-review/SKILL.md) |
| `backend/`（設計・層境界・FastAPI・DDD） | [Backend 設計ルール](../../rules/backend-architecture.md) | [ddd-onion-bestpractices](../ddd-onion-bestpractices/SKILL.md) |
| `frontend/`（基本ルール・依存方向・App Router） | [Frontend 作業ルール](../../../frontend/AGENTS.md), [Frontend 共有 UI ルール](../../rules/frontend-shared-ui.md), [Frontend App Router ルール](../../rules/frontend-app-router.md) | — |
| `frontend/`（表示とロジックの分離・Hook・Effect） | 上記 `frontend/` 規約 | [react-presentational-container](../react-presentational-container/SKILL.md), [react-hooks-pattern](../react-hooks-pattern/SKILL.md), [react-you-might-not-need-an-effect](../react-you-might-not-need-an-effect/SKILL.md) |
| `frontend/`（スタイル・M3・UI 部品・Web 標準・A11y） | [Frontend 共有 UI ルール](../../rules/frontend-shared-ui.md) | [stylex](../stylex/SKILL.md), [material-design-3](../material-design-3/SKILL.md), [modern-web-guidance](../modern-web-guidance/SKILL.md), [ui-sdk](../ui-sdk/SKILL.md), [web-design-guidelines](../web-design-guidelines/SKILL.md) |
| `frontend/`（性能・構成・View Transition・Vercel・文書） | — | 依頼内容に応じて [vercel-react-best-practices](../vercel-react-best-practices/SKILL.md), [vercel-composition-patterns](../vercel-composition-patterns/SKILL.md), [vercel-react-view-transitions](../vercel-react-view-transitions/SKILL.md), [vercel-optimize](../vercel-optimize/SKILL.md), [deploy-to-vercel](../deploy-to-vercel/SKILL.md), [vercel-cli-with-tokens](../vercel-cli-with-tokens/SKILL.md), [writing-guidelines](../writing-guidelines/SKILL.md) |

## 合意済みの要求が変わるとき

作業中に、合意済みの期待動作・対象範囲・受入条件の変更が必要と分かったら、影響する作業を進める前に [requirements-management の変更影響分析](../requirements-management/SKILL.md) を使う。影響を受ける要求・Issue・テストを特定し、変更の理由と判断を記録する。変更の合意後に正本を更新し、関連する Issue の作業範囲・受入条件、該当するテスト、作成済みの PR の説明と検証結果に反映する。合意済みの期待動作を実装が満たしていない場合は、現行の受入条件で不具合を追う。

## 作業に合わせた検証

依頼と制約から、合否を判定できる条件を決める。主目的に合う手順を選び、対象の入口から関係する処理とテストをたどる。

| 目的 | 手順 |
| --- | --- |
| 調査 | 値の生成・保持・参照をたどり、失敗がどこに波及するかを調べる。確認できた事実と仮説を報告する。 |
| バグ修正 | 可能なら現行コードで再現し、観測結果で原因を絞る。原因箇所を修正し、同じ入口と条件で再実行する。環境エラーは再現の証拠に含めない。 |
| 機能追加・変更 | 影響する利用者経路と合格条件を決め、実装後にその経路を通す。障害時の挙動が契約に含まれるなら、そこも確かめる。 |
| リファクタリング | 維持すべき公開契約を特定し、変更前後で同じ検証を通す。 |

既存の規約と依頼されたレビュー手順に従う。モジュール間の契約を変える場合は、受け渡すデータの型と各モジュールの責務を先に決める。関連箇所から確認範囲を広げ、テスト出力は失敗箇所と結果の要約を読む。既存の検証を優先し、再現や回帰検出に不足があれば補う。UI・API・スクリプトの実行経路に合う検証を選ぶときは [検証手順](references/verification.md) を読む。

結果は受入条件ごとに、実行した操作またはコマンド、観測結果、未確認の範囲とその理由を必要な分だけ示す。作業を引き継ぐ場合は、依頼と制約、確認済みの証拠、次の一手を残す。提出結果には対象 Issue と対応する PR の URL をペアで示す。分割した場合は、親 Issue の URL も添える。
