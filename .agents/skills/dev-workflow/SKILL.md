---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill とプロジェクト固有手順を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

この Skill は、このリポジトリにおける開発・レビュー・Issue/PR 運用のオーケストレーター兼プロジェクトアダプタである。複数工程や変更を伴う開発ではこの Skill を入口として該当する汎用 Skill とプロジェクト固有手順（`references/`）を呼び分ける。

- **並列読込と単発依頼のショートカット**: 依頼内容から対象 Skill が明らかな場合は、このファイルと対象 Skill を同一ターンで並列読込する。プロジェクト固有手順が不要な読み取り・案作成のみの単発依頼は対象 Skill のみ直接読んでよく、固有手順が必要な単発依頼は対象 Skill と該当 `references/*.md` を同一ターンで並列読込してよい。
- 依頼着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。

## 入口ゲート（モード判定と停止条件）

開発や変更を伴う依頼を受けたら、下の「依頼タイプ別の入口（変更を伴う行を含む）」および「標準開発フロー」へ進む前にまず以下の入口判定を行う。

1. **例外（Issue 不要）の確認**: 読み取り専用の調査・質問への回答・差分レビューのみは Issue 不要。また、ユーザーが「Issue 不要で直接やって」と明示した場合はその指示に従う（この明示指示は着手承認を兼ね、ゲート 4 も免除される）。
2. **要望・気づきの入力（実装の明示依頼がない場合）**: Issue 起票と [issue-refinement](../issue-refinement/SKILL.md) による精査（`refining` → `ready`）までで**停止**し、ファイル編集・実装へ進まない。
3. **実装依頼の場合**: 対応する Issue が存在しない場合は先に起票・精査する。既存の Issue（番号・URL 指定）がある場合はそれを使う。
4. **実装着手前の承認ゲート**: 作業単位が 1 つか複数かにかかわらず、実装着手前に `ready` 判定結果（未決ゼロ・AC・範囲外・INV 発動判定）を提示し、ユーザーの着手承認を得る。
   - 承認は着手する Issue 単位とし、別 Issue へ広げる場合は改めて承認を求める。
   - 複数に分割した場合は、親子 Issue の URL・対象範囲・受入条件・ケース案の提示と着手するサブ Issue の承認を本ゲートに統合し、重複して承認を求めない。
   - 既存の Issue / サブ Issue を指定した着手依頼を「着手承認済み」とみなせるのは、**既に `ready` 状態の Issue、または `ready` 判定結果を提示済みの Issue** に限る。未精査（`refining` 等）の Issue を指定された場合は、精査後に `ready` 判定結果を提示してから着手承認を得る。

## ラベル運用と `ready` 化の対話手順

- **ラベルの種類と意味**: `refining` は対話精査中（振る舞いに影響する未決事項がある状態）、`ready` は着手可能（未決ゼロ・AC・範囲外・INV 発動判定が揃った状態）を示す。`complexity:*`（`trivial` / `low` / `mid` / `high`）は実装単位の Issue に 1 件だけ付け、全体の目的を管理する親 Issue には付けない。判定基準の正本は [github-issue-workflow](../github-issue-workflow/SKILL.md#難易度ラベルの判定と付与) とする。主たる種別ラベルは 1 つ付け、テンプレート既定ラベルと必要な補助ラベルを組み合わせる（詳細は [プロジェクト固有手順](references/project-context.md#ラベル運用)）。
- **`refining` → `ready` へ移す条件**: 振る舞いに影響する未決事項がゼロ（未決事項欄が「なし」）になり、AC・範囲外・INV 発動判定・難易度根拠（`changed_files_estimate` / `complexity_rationale`）が揃うこと。型ごとの終了条件の正本は [issue-refinement](../issue-refinement/SKILL.md#ラベル遷移と差し戻しルール) とする。入口は緩く（起票時は目的のみで可）、出口は厳しく運用する。
- **`ready` 化前の対話手順**: 未決事項は推奨案付きでまとめてユーザーへ確認し、決定内容はコメントに散らさず Issue 本文へ記録する。AC・INV・範囲外が Issue 本文だけで判定できる状態にしてから `refining` を外して `ready` を付与する。
- **`refining` への差し戻し**: 実装中に新たな未決事項・設計判断・仕様上の反例が見つかったら、テストを書き換えず停止して精査担当へ返し、`ready` を外して `refining` へ戻す。精査して Issue 本文を更新（変更履歴はコメントへ記録）したうえで再び `ready` にする。

## 共通定義（正本）

定義の食い違いを防ぐため、以下の語はこの節を正本とし、他の Skill・テンプレートはここを参照する。

- **独立**: 独立＝実装者とも Red 作成者とも異なる主体・文脈であること。自己承認は禁止する。Red の承認者、最終レビュワーは、対象の作成者・実装者と主体も文脈も分ける。「上位／下位」という主体区分は廃止し、担当は工程名（精査・Red・レビュー担当／Green 担当）で呼ぶ。
- **免除**: 免除はゲートごとに別物で、流用できない。あるゲートで免除されても、他のゲートは免除されない。

  | ゲート | 免除の形 | 対象範囲 |
  | --- | --- | --- |
  | INV-T1（反証テスト） | PR 本文に免除理由を1行明記 | 型・配線・ドキュメントのみ。認可・evidence・状態遷移は免除不可 |
  | AC 対応 | 文書のみ差分の自動免除、または `- AC対応の免除理由: <具体的理由>` | 自動免除は README・`docs/` の Markdown・Skill 手順（`SKILL.md`）・Issue フォーム案内文のみ |
  | Red 凍結 | `Red-freeze-exempt: docs` / `Red-freeze-exempt: dependencies` を独立した行に記載 | docs は `README.md` と `docs/**/*.md` のみ（`AGENTS.md`・`.agents/` は対象外）。dependencies は lockfile 単独変更の dependabot PR のみ |
  | 実装者の振り返り | `- 免除理由: 文書のみ／コメントのみ／整形のみ — <具体的理由>` の1行 | 文書のみは全変更ファイルが `.md` の場合のみ |
  | レビュー軽量化 | 独立レビュー用サブエージェントを起動せず目視確認 | ドキュメント・コメント・フォーマット・ロックファイルのみ |

- **PR と Issue の対応**: 1 PR は1 Issue に対応させ、PR 本文の `Closes #番号` は1件だけ書く。親 Issue や関連 Issue は `Refs #番号` と書き、クローズキーワードを付けない（Red 凍結検査が単一の `Closes` を要求するため）。
- **AC 番号**: AC 番号は親 Issue から引き継ぎ、サブ Issue への割当による欠番を許す。担当 AC だけをサブ Issue に書き、番号を振り直さない。
- **要望段階**: `feature_request.yml` は要望段階で、`refining` / `ready` / `complexity:*` を付けない。実装へ進む場合は作業タスク（`work_item.yml`）へ変換・起票し、元 Issue へリンクしてから精査する。ラベル検査（`scripts/check-issue-labels.mts`、issues イベント）が変換漏れを検出する。
- **親 Issue**: 本文に `種別: 親Issue` と書き、`complexity:*` は0件、`ready` は付けない。着手対象はサブ Issue とする。

## 依頼タイプ別の入口（単発・部分依頼のルーティング）

フルフローではなく特定の作業だけを依頼された場合は、以下の表から必要な Skill とプロジェクト固有リファレンスだけを選んで実行する。

| 依頼内容 | 呼び出す Skill | 併せて参照するプロジェクト固有情報 |
| --- | --- | --- |
| Issue の参照・要約・進捗確認 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | — |
| Issue の下書き・起票・分割 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | [プロジェクト固有手順](references/project-context.md)（テンプレート・ラベル基準） |
| Issue の対話精査（`refining` → `ready`） | [issue-refinement](../issue-refinement/SKILL.md) | `.github/ISSUE_TEMPLATE/work_item.yml`（INV 正本） |
| 要求分析・仕様化・受入条件の精査・変更影響分析 | [requirements-management](../requirements-management/SKILL.md) | 既存の正本・仕様・関連 Issue |
| 受入条件からのケース設計、単体・統合・ブラウザテストの追加・修正・レビュー | [test-design](../test-design/SKILL.md) | 担当の受入条件・リスク・未決事項、[検証手順](references/verification.md) |
| E2E テスト設計・Playwright 実装・自然言語ブラウザ検証 | [e2e-testing](../e2e-testing/SKILL.md) | [検証手順](references/verification.md) |
| 実装前の事前調査パック作成（読み取り専用） | [pre-impl-research](../pre-impl-research/SKILL.md) | 対象 Issue・[変更領域別の Skill 選択表](#変更領域別の-skill-選択表オンデマンド読込) |
| TDD の Red（実装前に書く失敗テスト）作成 | [test-design](../test-design/SKILL.md) | 対象 Issue・事前調査パック（ある場合）・[検証手順](references/verification.md) |
| TDD の Green 実装・検証・確認証跡作成（テスト改変禁止） | [tdd-green-impl](../tdd-green-impl/SKILL.md) | 対象 Issue（AC）・事前調査パック（ある場合）・設計メモ・Red テストと実行結果・該当領域 Skill・[検証手順](references/verification.md) |
| 差分の独立コードレビューのみ | [code-review](../code-review/SKILL.md) | [プロジェクト固有手順](references/project-context.md)（規約・静的検査前提） |
| コミットメッセージ案の作成・修正のみ | [git-commit](../git-commit/SKILL.md)（Conventional Commits 節のみ） | ステージ済み差分・変更内容 |
| Git コミットの実行 | [code-review](../code-review/SKILL.md) → [git-commit](../git-commit/SKILL.md) | [リンター化判断ゲート](references/lint-review-gate.md) |
| PR レビュー指摘の確認・対応・返信 | [github-pr-review-response](../github-pr-review-response/SKILL.md) | 対象 PR 番号・リポジトリ |

## 着手から PR 提出まで（標準開発フロー）

1. **機能追加・変更の要求を分析する。**
   - [requirements-management](../requirements-management/SKILL.md) を使い、既存仕様や依頼をもとに、目的、対象の利用者と範囲、制約、品質リスク、観測可能な受入条件（既存 ID または `AC-01` 形式）、未決事項を整理する。
   - 認可・テナント境界・機密データ・ドメイン不変条件に関わる変更では、下の選択表に従い、要求分析と設計の段階から許可・拒否時の結果を受入条件にする。
   - 既存の合意を使い、実装範囲や受入条件を左右する未決事項は、影響する作業の着手前に確認する。
2. **Issue を用意し、作業単位を決める。**
   - [github-issue-workflow](../github-issue-workflow/SKILL.md) に [プロジェクト固有手順](references/project-context.md) のテンプレート・ラベル基準を組み合わせて適用する。
   - 既存 Issue を含め、各作業単位を個別に検証・レビューできるか確認する。作業が一単位なら Issue 一件を再利用または起票する。複数なら親 Issue に全体の目的と受入条件を記し、各サブ Issue を再利用または起票して親に紐付ける。正本となる仕様があれば参照先を付ける。
   - 担当する受入条件 ID を各作業単位に割り当てる。親 Issue を作った場合は、GitHub 上で親子関係と参照先を確認する。
3. **着手前に受入条件とテストケース案を確認する。**
   - [test-design](../test-design/SKILL.md) を使い、担当する受入条件からケース案または確認操作を選ぶ。各ケースを受入条件 ID に対応付け、前提、操作、期待結果、検証レベルを Issue またはリンク先に残す。セキュリティに関わる変更では、該当する許可・拒否、不変条件、拒否時の非開示や保存状態も確認対象にする。
   - 未決事項と影響する条件を記録し、確定済み条件のケース設計を進める。小規模な変更は対象 Issue に受入条件と短い確認手順を記載すればよい。
   - 実装着手前は「入口ゲート」に従い、`ready` 判定結果（分割時は親子 Issue の URL・対象範囲・受入条件・ケース案を含む）を提示してユーザーの着手承認を得る。既存の `ready` 状態の Issue / サブ Issue を指定した着手依頼は当該 Issue の着手承認とし、未精査（`refining` 等）の場合は精査後に `ready` 判定結果を提示して承認を得る。
4. **作業単位ごとに調査・設計・実装する。**
   - 作業ブランチ一つに、対象の Issue またはサブ Issue 一件を対応させる。
   - 実装着手前に [issue-refinement](../issue-refinement/SKILL.md) で精査し、振る舞いに影響する未決がゼロになった `ready` 状態の Issue を実装対象とする（INV は `.github/ISSUE_TEMPLATE/work_item.yml` を正本として番号参照する）。`feature_request.yml`（要望段階）から実装へ進む場合は、実装単位の `work_item.yml` へ変換・起票して `refining` ラベルを付与し、精査して `ready` にしてから着手する。
   - 実装前に [AGENTS.md](../../../AGENTS.md) および下の「変更領域別の Skill 選択表」から該当する Skill だけを読み、担当の完了条件に沿って進める。
   - **工程分担（フェーズ分離運用）**: 「上位／下位」という主体区分は使わない。担当は工程名で呼ぶ。
     - **精査・Red・レビュー担当**: 事前調査（[pre-impl-research](../pre-impl-research/SKILL.md)）、Issue 精査（[issue-refinement](../issue-refinement/SKILL.md)）、テスト設計・TDD の Red（[test-design](../test-design/SKILL.md)）、最終レビュー（[code-review](../code-review/SKILL.md)）を担当する。
     - **Green 担当**: TDD の Green 実装のみ（[tdd-green-impl](../tdd-green-impl/SKILL.md)）を担当する。既存テスト・Red テストの変更は禁止とし、仕様不備や反例・未決が見つかった場合は自分で書き換えずに精査担当へ返し、Issue を `refining` へ差し戻す。
  - **Red の公開と凍結**: Red 作成者が実装前の失敗（pytest の場合は意図したアサーション失敗）を確認し、対象テストを件名 `test(red): ...` とトレーラー `Red-Issue: <番号>` でコミットする。承認は Red 作成者とも Green 担当とも異なる独立したエージェント（下の「共通定義」参照）が、専用 GitHub App から Issue に次の10項目の記録を投稿して行う。自己承認は禁止する。承認後に、対象ブランチ一つに push し Green に引き渡す。
    ```text
    Red承認記録
    Issue: #<番号>
    対象リポジトリ: <owner/repo>
    対象ブランチ: <head ブランチ>
    ベースブランチ: <base ブランチ>
    ベース SHA: <base と head の共通祖先 SHA>
    Red SHA: <コミットSHA>
    承認者: <独立承認 App の bot ログイン>
    実行コマンド: pnpm -C backend exec python -B -m pytest tests/unit/test_example.py::test_example -n 0
    テスト名: tests/unit/test_example.py::test_example
    想定した失敗結果: AssertionError: <失敗メッセージの8文字以上の固有部分>
    ```
    公開前に origin のベースを取得し、Red をチェックアウトして作業ツリーをクリーンにする。`RED_FREEZE_APPROVER_APP_ID` を独立承認 App の数値 ID に設定する。依存 PR では `RED_FREEZE_BASE_BRANCH` に対象ベースを設定する。pre-push は、型検査と push 対象 SHA の backend テストで、記録したケースの想定したアサーション失敗が一件だけであることを確認する。
    pytest 以外ではランナーの実行コマンド、テスト名、失敗結果と `失敗テストファイル: <リポジトリ相対パス>` を11項目目として記録する。承認記録の代表テストは1件で、複数 AC を担う場合はテスト名または AC 対応注釈に担当 AC をすべて書く。残りの AC の反証テストは新規テストファイルとして追加してよく、AC 対応検査が全 AC の対応を要求する。契約骨格（型・Port 等）は Red コミットではテストファイル内か凍結対象内に置き、プロダクション側の骨格は Green で追加する（初回 Red の差分は凍結対象に限るため）。Red コミットを Green と共有し、通常の検証を通過する最終 head にその Red を含めて公開する。
    凍結対象を修正する場合は、修正者とも Green 担当とも異なる独立したエージェントが差分と実装前の失敗証跡を再確認し、修正理由と新しい Red SHA を同じ Issue の新規コメントに記録して承認する（自己承認は禁止）。再記録は同じテストを使い、Red の履歴と実装前の状態を保持する。最終 head に承認済み Red を含め、通常のテストを成功させる。凍結対象は `scripts/check-red-freeze.mts` の `FROZEN_PATHS` を参照する。検査対象の指定・免除・ベース変更・再検証は [Red 凍結の運用](references/project-context.md#red-凍結の運用) を参照する。
    - Issue の「未決事項」に残した外部基盤や重要論点（可観測性・認証方式等）を今回の PR から見送る場合は、黙って先送りせず「今回の PR に含めるか／別 Issue として追補するか」をユーザーへ確認・相談する。
   - 作業中に独立して検証・レビューできる別の成果が見つかった場合は、追加の変更を取り込む前に作業単位を見直す。
5. **担当の条件に沿って検証する。**
   - 着手前に選んだケースと確認操作を「作業に合わせた検証」および [検証手順](references/verification.md) に沿って実行する。検証経路やケースを変更したときは、受入条件への対応と理由を記録する。
   - ブラウザから API や保存先までなど、利用者経路がまたぐ境界を実際に通す必要がある場合は [e2e-testing](../e2e-testing/SKILL.md) と [検証手順](references/verification.md) を使う。
6. **コミット前レビュー・リンター化判断・コミットを行う。**
   - `git status` と `git diff --cached` を確認し、`pnpm check`（少なくとも `pnpm check:paths` と関連する lint / 型チェック / テスト）が通過していることを確認する。
   - 実装したエージェントが[独立レビュー前の振り返りチェック](../code-review/SKILL.md#独立レビュー前の振り返りチェック)を行い、見つけた問題の修正と関連する検証の再実行を済ませる。
   - PR テンプレートの振り返り欄を埋めてから、`node scripts/implementation-review.mts record <PR本文ファイル>` を実行する。フックがステージ済み差分との一致を確認し、最新コミットのトレーラーと PR 本文を CI が照合する。複数コミットの PR では最終コミット前に第2引数で PR ベース参照を渡し、PR 全体の振り返りを記録する。公開後に本文だけを改める場合も、ベース参照を指定して再記録したうえで、空コミットに新しいトレーラーを付けて提出する。
   - コメントのみ・整形のみの免除は、レビュワーが差分と理由を照合する。フック自動設定が既存フックを検知して停止した場合は、既存フックを維持するよう連携してからコミットする。
   - Blocking 指摘の修正後は再ステージし、振り返り記録と関連検証を更新して同じレビュワーに再確認を依頼する。
   - 振り返り後のステージ済み差分（`git diff --cached`）を [code-review](../code-review/SKILL.md) に渡す。対象 Issue・担当受入条件・振り返りと検証の結果・未確認の範囲・[プロジェクト固有手順](references/project-context.md) の規約と静的検査前提を添える。
   - 認可・テナント境界・機密データ・ドメイン不変条件に影響する差分では、下の選択表のレビュー Skill をコードレビューの入力に追加する。
   - [リンター化判断ゲート](references/lint-review-gate.md) に従い、`.cache/lint-review/failure-summary.md` を確認してリンター化可否を判断し、`mark-reviewed` を実行する。
   - [git-commit](../git-commit/SKILL.md) に従い、ステージ済み差分と一致する Conventional Commits 1.0.0（日本語）メッセージでコミットする。
7. **作業単位ごとに PR を提出し、CI とレビューを確認する。**
   - 分割した場合はサブ Issue 一件につき PR を一件ずつ提出する。作業が一単位なら Issue 一件と PR 一件で完結させる。同じ作業単位のオープンな PR があれば更新する。
   - 未マージの先行 PR に依存する場合は、各層の起票・ready・着手承認を確認してから [依存 PR の手順](references/project-context.md#依存-pr-の提出とマージ) に進む。独立した変更は単独 PR にする。
   - 具体的な PR 提出・ベースブランチ・Stacked PR 同期・`gh pr edit` フォールバック・CI 確認の手順は [プロジェクト固有手順](references/project-context.md) に従う。
   - 提出後や追加 push 後にレビュー指摘が見つかった場合や、既存 PR のレビュー対応を依頼された場合は、[github-pr-review-response](../github-pr-review-response/SKILL.md) を使い、各指摘の返信確認まで進める。

## 規約追加時の 7 層優先判定（機械強制ファースト）

新しい規約や再発防止策を Skill に文章追記する前に、必ず **7 層検証フレームワークの層 1〜6** で機械強制できないか先に判定する。

1. **層 1（コードベースの形）**: 型システム・不変条件型・モジュール境界・AST コードモッド（[AST コードモッド運用方針](references/codemods.md)）で不正な状態を表現できなくできないか。
2. **層 2（静的解析）**: Biome / GritQL / Ruff `TID251` / mypy / `import-linter` / 未使用コード検出（`knip` / `vulture`）・`pnpm check` で実行前に検出できないか。
3. **層 3（テスト）**: 統合・E2E・性質ベース・ミューテーションテストで振る舞いを検証できないか。
4. **層 4（形式手法）**: 不変条件を Z3 等の SMT ソルバーで網羅検証できないか。
5. **層 5（ランタイム）**: ランタイムガード・構造化ログ・OpenTelemetry トレース等で実行時に防御・観測できないか。
6. **層 6（フィードバックループ）**: CI ゲートや失敗ログ集計（`pnpm eval:agent`）で自動検知できないか。
7. **層 7（エージェントの判断）**: 上記 1〜6 で判定できない業務仕様・設計判断・エッジケースだけを Skill・ルール・コードレビューに残す。

## 変更領域別の Skill 選択表（オンデマンド読込）

変更対象に関係する行だけを読む。関係ない領域の Skill は読み込まない。

コードやテストの変更・レビューでは、コード内のコメントおよび docstring は **すべて日本語** で記述する（リンター抑制コメントの理由説明も含む）。

| 対象領域・論点 | Skill または参照先 |
| --- | --- |
| Backend の変更・レビュー | [ddd-onion-bestpractices](../ddd-onion-bestpractices/SKILL.md) |
| 認可・テナント境界・機密データ・ドメイン不変条件 | [secure-by-design-ddd-review](../secure-by-design-ddd-review/SKILL.md) |
| Frontend の変更・レビュー | [frontend-development](../frontend-development/SKILL.md) |
| Material Design 3 の設計・実装・レビュー | [material-design-3](../material-design-3/SKILL.md) |
| Vercel へのデプロイ（対話認証・トークン認証） | [deploy-to-vercel](../deploy-to-vercel/SKILL.md) |
| リポジトリ横断の AST コードモッド | [AST コードモッド運用方針](references/codemods.md) |
| 軽量形式検証（Z3 SMT ソルバー） | [形式検証運用方針](references/formal-verification.md) |
| 文体レビュー | [文体レビューの参照先](../frontend-development/references/frontend.md#文体レビュー) |

## 合意済みの要求が変わるとき

作業中に、合意済みの期待動作・対象範囲・受入条件の変更が必要と分かったら、影響する作業を進める前に [requirements-management の変更影響分析](../requirements-management/SKILL.md) を使う。影響を受ける要求・Issue・テストを特定し、変更の理由と判断を記録する。変更の合意後に正本を更新し、関連する Issue の作業範囲・受入条件、該当するテスト、作成済みの PR の説明と検証結果に反映する。合意済みの期待動作を実装が満たしていない場合は、現行の受入条件で不具合を追う。

## 検証と結果報告

検証コマンド・実行経路・既知の注意点は [検証手順](references/verification.md) に従う。

結果は受入条件 ID ごとに、対応するケース、実行した操作またはコマンド、観測結果、未確認の範囲とその理由を必要な分だけ示す。作業を引き継ぐ場合は、依頼と制約、確認済みの証拠、次の一手を残す。提出結果には対象 Issue と対応する PR の URL をペアで示す。分割した場合は、親 Issue の URL も添える。
