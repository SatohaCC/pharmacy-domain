---
name: issue-router
description: T3 Code で対象プロジェクトの GitHub Issue をサブエージェント（delegate_task）で段階実行し、進捗を子スレッドリンク付きでチャットに報告する。「#123 を回して」「#123 を issue-router で起動して」「/issue-router #123」などで使う。
---

# issue-router（サブエージェント / `delegate_task` 版）

対象リポジトリは、Issue URL の所有者とリポジトリ名、または番号指定時は現在の checkout の GitHub リモートから `<OWNER>/<REPO>` として特定する。候補が曖昧な場合は対象を確認する。Issue のタイトル・クローズの変更は行わない。本文の変更は、着手前チェックの未決解消で人の選択結果を AC へ反映する場合に限る。コメント投稿は調査パック・設計記録・Red 変更記録と未決解消の選択記録に限り、ラベル変更は親スレッドによる `split:checked` の付与と、未決解消後の `refining` から `ready` への遷移に限る。それ以外の本文変更・コメント投稿・ラベル変更は行わない。

親スレッドがオーケストレーターとなり、[routing.json](routing.json) のモデル分担に従って各工程を **`delegate_task`（別プロバイダ・指定モデル・独立コンテキスト）** で順次実行する。`t3 workflow` は使わない。

## 委譲前の基準固定（初回・再開）

1. 対象リポジトリのルート（bare も可）で base ブランチ（通常 `main`、依存 PR なら先行ブランチ）を特定する。初回・再開時は `git fetch origin +refs/heads/<base>:refs/remotes/origin/<base>` が成功したことを確認する。`+` で履歴変更後も対象のリモート追跡参照を更新する。作業ブランチは動かさず、再開時の SHA 照合は省略しない。初回は `git --no-replace-objects rev-parse --verify "refs/remotes/origin/<base>^{commit}"` の完全な SHA を記録する。**再開時は前回記録した SHA を使う**。取得失敗・前回記録不明なら委譲せず確認する。
2. Issue の難易度を取得し、親の checkout にある同名ファイルを使わず、信頼できる対象コミットの [照合スクリプト](scripts/resolve-routing.mjs) を実行する。例は PowerShell 7 の main・mid。依存先、難易度、SHA は実際の値に置き換える。各 Git コマンドの失敗、空の出力、照合エラーでは停止し、ローカル設定へ切り替えない。

```powershell
$ref = 'refs/remotes/origin/main'
$sha = '<初回に固定した完全なSHA>'
$script = git --no-replace-objects cat-file blob "${sha}:.agents/skills/issue-router/scripts/resolve-routing.mjs"
if ($LASTEXITCODE -ne 0 -or !$script) { throw '基準版の照合スクリプトを取得できません' }
$plan = $script | node --input-type=module - $ref complexity:mid $sha
if ($LASTEXITCODE -ne 0 -or !$plan) { throw '経路を確定できません' }
$plan
```

3. `sources` の各参照を `git --no-replace-objects cat-file blob <SHA>:<path>` で読み、先に開いた手順と混在させない。`devWorkflow` と `issueRouter` が手順、`projectContext` が運用規約、`routing` が設定に対応する。親は `baseRef`・`sha`・`complexity`・`sources`・工程別 `targets` を記録する。各委譲前に同じ SHA で再照合し、子にもこの基準、手順の参照先、担当工程と選択した target を渡す。版が一致しなければ実行しない。
4. base が変わったら両 SHA と関連差分を示し、手順・設定の変更、既存作業、完了工程への影響を確認する。新しい基準を明示してから起動前チェックと経路選択をやり直す。作業中のファイルや履歴を自動で上書きしない。

## 起動前チェック

1. 上記の基準版の `devWorkflow` で着手承認、`sources.projectContext` で同じ SHA の運用規約を確認する。
2. `gh issue view <NUM> --repo <OWNER>/<REPO> --json url,number,title,body,labels,state`（または `gh api repos/<OWNER>/<REPO>/issues/<NUM>`）で取得し、次を確認する。
   - `OPEN`
   - 難易度ラベルがちょうど 1 件（`complexity:trivial`、`complexity:low`、`complexity:mid`、`complexity:high`）
   - 親子・依存関係が解決済み（分割済みの親や着手条件未達の Issue は起動を保留する）
   - 依頼受領時の Issue 状態・ラベルと依頼種別（実装着手か起票・精査のみか）を記録し、後から親がラベルを付けても受領時点の状態を保持する。起票・精査のみの依頼は `ready` になっても実装しない。
   - `ready` ラベルと、`complexity:high` は `split:checked` ラベルがあること。ない場合は起動保留で終了せず、親スレッドが [dev-workflow](../dev-workflow/SKILL.md#着手前チェック事前調査分割工程-24-のゲート) の着手前チェックを実施する。未決は人に選択肢を表示して解消し、`complexity:high` で `split:checked` がない場合は事前調査を実施して調査パックを親が Issue コメントへ記録する。本文には業務上の決定・AC・未決・分割結論を残し、調査コメント URL と分割結論の参照を記す（内容の転記は不要）。分割チェックの条件を満たせば `ready` と `split:checked` を揃える。`ready` へ遷移する前（および起動前照合時）には、通常経路と同じ読み取り専用検査スクリプト（`node .agents/skills/issue-refinement/scripts/check-readiness.mts`、手順は [ready 遷移前の機械検査](../issue-refinement/SKILL.md#ready-遷移前の機械検査読み取り専用)）へ取得済みの型・区分・本文・ラベル・全コメント・分割判定を渡して診断を確認する。`invalid`・`unknown`・実行エラーのまま自動で `ready` 化・委譲へ進めない（未取得入力は補完し、解釈不能な旧書式は人が照合する。`pass` だけで要求や分割の妥当性を自動承認しない）。受領時点で着手に必要なラベル（`ready`、`complexity:high` では `split:checked` も）が不足し、親が後から一式を揃えた場合は、新たに着手可能になった Issue として扱い、`ready` が新たに付いたかにかかわらず、工程開始前に着手承認を得る。回答や承認が得られない場合や分割が完了しない場合のみ起動を保留する
   - ラベルを更新するのは親スレッドだけとする。更新後は本文・ラベル・全コメントと取得完了状態を再取得し、同じ検査と意味確認を行う。`pass` のみでは更新しない。
   - `split:checked` がある場合は既存形式の調査パックを確認する。記録時の base SHA と現 base の差分パス、Issue 本文の版識別子と現在の本文、AC / INV の対応を照合する。base SHA や更新時刻の不一致だけで再調査せず、本文・AC / INV と関連ファイル・呼び出し元・テスト・検証設定に影響がなければ再利用する。本文内容または関連パスに差分がある場合だけ影響する AC を補足し、旧形式や基準不明の必須項目は確認できた根拠を埋め、残りを未確認として扱う。
3. `t3_project_list` で対象プロジェクトを確認し、可能なら `link_issue` で対象 Issue をスレッドにリンクする。
4. 対象リポジトリの隣の `<リポジトリ名>-issue-<番号>` worktree と `t3/issue-<番号>` ブランチを確認する。既存作業がある場合は残差分と公開状況を報告し、ユーザー承認なしに削除・上書きしない。

## ルーティング設定（`routing.json`）

- `models`: 利用するモデル ID・`provider`・`label`・`family`・`effortOption`・`allowedEfforts` の対応表。
- `routes["complexity:*"]`: 難易度ごとの `prePlan`（`false` または `[モデル, 推論レベル]` の事前調査指定）・`design`・`red`・`review`（優先順の候補配列）。
- `implementation` / `escalation` / `finalize`: 実装・引き継ぎ・PR 提出のモデルと推論レベル。
- `reviewMaxRounds`: 通常修正と再レビューの最大回数。
- `checkCommand`: 検証コマンド（既定 `pnpm check`）。

`delegate_task` 起動前に `orchestrator_capabilities` を 1 回確認し、照合済みの `targets` から担当工程の値を `target` に使う。`review` は候補順、`prePlan: false` は調査委譲なし。`design` と `red` が同値でも mid / high は別委譲とし、同一担当や短縮経路を許す条件は実行手順に従う（モデル名の一致から工程統合や短縮可否を推定せず、`routing.json` の既存設定を維持する）。`checkCommand` と `reviewMaxRounds` も同じ結果を使う。

## 実行手順（親スレッドが順次制御）

### 短縮経路（自己レビュー可能な局所修正・最大 2 回の委譲）

親スレッドは着手前に次の 4 条件を**個別に**確認し、すべて満たす場合に限り、手戻りがない正常系を「委譲 1（設計＋Red）」と「委譲 2（実装＋自己レビュー＋提出準備）」の**最大 2 回の委譲**で完了できる（2 回は正常系の上限であり、実時間の短縮を保証するものではない。1 つでも欠ける・判断不能・`complexity:mid` / `complexity:high` の場合は通常経路とし工程を短絡しない）。

- ① `complexity:trivial` / `complexity:low` の局所修正であること（保護領域外）。
- ② 設計と Red を同一担当にできる条件（[dev-workflow](../dev-workflow/SKILL.md#標準開発フロー着手pr) 工程 6 の軽量レーン対象）を満たすこと（`routing.json` のモデル名一致から推定しない）。
- ③ [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で「自己レビュー可」または「目視確認可」に該当すること（既存の許可範囲に限る。新規 UI 文言変更・UI スタイル修正・保護領域〈`domain/`・認証/認可・DB マイグレーション・公開 API 契約〉・重要な業務仕様〈UseCase 等〉・保護対象との混在・判断不能は対象外）。
- ④ 起動前チェックおよび着手前チェックが完了していること（`ready`・依存解決済み・未決ゼロ）。

短縮経路でも 1 Issue＝1 worktree・1 PR を維持し、親が標準工程 1（worktree 準備）を先行実施したうえで委譲 1 を開始する。各担当と終了条件は次のとおりとし、既存の工程別 `targets` をそのまま使う（子スレッドリンク・Issue コメント・Git 引き継ぎ・障害報告は通常経路と同じ基準を維持し、PR 提出後のレビュー対応は標準工程 8 に従う）。

- **委譲 1（設計＋Red：`targets.design`）**: 設計担当が対象 Issue のコメントへ実装設計メモ（旧称「最小設計メモ」）を一度だけ直接記録したうえで、同一委譲で契約骨格と Red テストの作成・期待した理由での失敗確認・ローカルコミットまで行う。Issue の業務例を調査後の技術的な検証方針へ結び、Red では既存メモを参照する（挙動変更のない設定・文書のみ等で Red 適用外の場合は、その理由と代替検証を記録して渡す）。設計の最低条件・深さ・終了判定は [dev-workflow の工程5](../dev-workflow/SKILL.md) を正本とする。引き継ぎ項目は標準工程 3〜4・[agent-delegation.md](../../references/agent-delegation.md)（実装移動・削除・呼び出し経路切替時の差し替え照合・追随を含む）に従う。設計中に範囲拡大・保護領域波及・UI スタイル変更・未決・分割必要が判明した場合は Red へ進まず停止して親へ返し、着手前チェックまたは通常経路へ切り替える。Red の手戻りで設計判断を変える必要が出た場合も自分で書き換えず設計へ差し戻す。
- **委譲 2（実装＋自己レビュー＋提出準備：`targets.implementation`）**: 実装担当が実装設計メモ（旧称「最小設計メモ」）と Red テストを確認・再現して Green 実装した後、**対象 Issue コメントの設計メモに定めた変更境界**と実差分全体を再照合する。
  - **範囲拡大・対象外判明時**: 実差分が自己レビュー許可範囲を外れた場合（保護領域・認証/認可・重要仕様・UI スタイル変更への波及、混在、判断不能等）は**自己承認せず短縮経路を即解除**し、必要な精査（想定外の保護領域変更・未決は着手前チェック）または通常経路の独立レビュー（工程 6）へ戻す。
  - **試験不備・詰まり時**: Red・既存テストの期待値不備や fixture 不備を検出した場合は既存テスト・Red を改変せず停止して上位担当へ差し戻し（対応 Issue に Red 変更記録を残してから修正）、失敗を理由に免除範囲を拡張しない。同一エラー 2 回連続等で詰まった場合は `escalation` へ 1 回引き継ぐ。
  - **範囲内かつ Green 完了時**: [独立レビュー前の振り返りチェック](../code-review/SKILL.md#独立レビュー前の振り返りチェック) と自己レビュー（差分・反証・検証の確認記録）を残し、最終 push 対象の内容に対する `checkCommand`（既定 `pnpm check`）の全量成功を確認したうえで Conventional Commits 1.0.0（日本語）でコミットする。コミットで内容が変わっていないことを確認のうえ対象ツリー ID（`git rev-parse "HEAD^{tree}"`）と実行条件（依存・設定・環境）を記録し、`origin t3/issue-<番号>` へ push して draft PR を作成する（全量検査未成功のまま push しない）。
- **親スレッドによる完了照合と draft 解除**: 親は委譲 1・2 の子リンク、Issue コメント（設計メモ・適用時の Red 変更記録）、自己レビュー・振り返り・検証記録、全量 `checkCommand` の対象ツリー ID と提出 head の一致、および PR リンク（`link_pull_request`）を照合する。あわせて親自身が最終差分全体（`base..head`）が [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) の適用外範囲に収まることを再照合し、[最終差分判定スクリプト](scripts/review-evidence.mjs)（`reviewRequired: false`、`exemptionReason` に判定結果）で `action: "allow"` および未解消 Blocking なしを確認する。追加変更・未 push 差分がなく、**最終 head に対する必須チェック `Check` の成功**と [project-context.md](../../project-context.md#3-pr-提出stacked-prci-確認の手順) に沿った自動レビュー・未解決スレッドの有無（要対応があれば標準工程 8 へ回す）を確認できた場合のみ親が draft PR を `ready` 化する。**機械的な最終確認だけで `finalize` 担当を起動しない**。旧 head 時点の成功・最終 head の CI 実行中／未登録／失敗・証跡不足・未 push 差分がある場合は draft を維持し、失敗した工程・モデル・残件を報告して必要な担当（修正は `implementation`、試験不備は上位担当、範囲拡大は工程 6 独立レビュー等）へ戻す。

### 標準工程

1. **worktree 準備**: 1 Issue＝1 worktree。リポジトリ外に `<リポジトリ名>-issue-<番号>` を照合済みの `sha` から `t3/issue-<番号>` ブランチで作成する。以降の全工程は同一 worktree 内で順次進め、書き込み工程を重ねない。成果物 worktree 上での実験的な Git 書き込み（試し commit・branch 作成・worktree 切替・probe ファイルの作成/削除、テストハーネス相当の再現操作を含む）は禁止し、フック失敗等の切り分けは temp の clone/worktree で行う。
2. **調査パックの再利用・鮮度検証・再調査（`prePlan`）**:
    - 事前調査は着手前チェックの一部である。`targets.prePlan: false` は独立調査の委譲なしを意味し、調査工程の省略ではない。
   - 通常経路と同じ [pre-impl-research](../pre-impl-research/SKILL.md) 出力形式を使い、Issue URL・base ref / 完全 SHA・本文版・AC / INV ごとの根拠と検証経路を確認する。Issue 更新時刻だけでは本文変更と判定しない。
   - パックの base SHA と現行 base が異なる場合は差分パスを調べ、記録済みの関連ファイルに加えて差分で追加・変更された呼び出し元、共有依存、テスト、検証設定への影響を確認し、その影響箇所だけを再調査する。関連影響がなければパックを再利用する。本文版が変わった場合も AC / INV の内容差を確認し、変更した AC と共有影響範囲だけを補う。コメント追加や本文の調査 URL 追記だけで要件・関連箇所が同じなら再調査しない。
   - パック再利用は `ready` / `split:checked`、依存解決、着手承認の確認を代替しない。これらは調査鮮度と分けて毎回確認する。
   - 旧形式や base SHA / 本文版が不明な場合は、確認できる編集履歴と現行根拠から不足欄を埋める。追跡できない必須範囲は未確認と理由を残し、確認済みと扱わない。局所修正で調査を省略する場合は存在しないパック URL を要求せず、設計メモに省略理由・前提・検証方法を残す。
    - `targets.prePlan: false` は独立調査委譲なしを示し、親が鮮度確認と不足補完を担う。パックがない場合も親が事前調査チェックを行い、全項目が差分から自明な局所修正だけ省略可とし、省略理由・確認済み前提・検証方法を設計メモへ残す。それ以外は親がパックを作成・記録する。`targets.prePlan` が `false` 以外（現行は `complexity:high` のみ）でパックが陳腐化・不足している場合は、そのモデル・推論レベルの独立した `delegate_task`（読み取り専用・新規コンテキスト）へ不足分だけを調べさせる。委譲担当は Issue へ投稿せず、結果を親スレッドへ返す。通常経路では依頼者・精査担当が内容と対象を確認してコメントへ記録する。調査モデルが利用不可なら `targets.design` で読み取り専用調査を再試行し、両方利用できない場合は親が不足欄を確認する。必須情報が残って取れない場合は未確認として保留し、分割・設計方針の判断は後続の正規工程へ渡す。
3. **設計（`design`）**: 1 つの独立した `delegate_task`（新規コンテキスト）で実装設計（旧称「最小設計」）を行い、**対象 Issue のコメントへ実装設計メモ（旧称「最小設計メモ」）を直接記録**する。記述の最低条件・深さ・Red/Green への終了判定は [dev-workflow の工程5](../dev-workflow/SKILL.md) を正本とする。コードとテストは書かない。入力は、調査パックがあればそのコメント URL と未決一覧、調査省略時は親が確認した省略理由・前提・検証方法と未決一覧に絞る。パックがある場合の設計メモはパックとの差分（未決の確定、パックから変える点と理由、分割判定を覆す場合の理由、AC とテスト対応の差分、`complexity:high` のみ分担の有用性）だけを記録し、パックで確定済みの切り分け・型一覧・ギャップは再掲しない。省略時は省略理由・確認済み前提・検証方法を設計メモに記録し、以後そのコメント URL を引き継ぐ。**既存データ・設定との互換** と **可視性** は、保存形式・認可・一覧/検索/キャッシュに触れる変更でのみ 1 行ずつ記録し、対象外と判定済みなら再掲しない。新たに分割が必要と判断した場合は親スレッドへ返し、親は着手前チェックへ戻して分割と再チェックを行ってから再開する（設計記録以外の Issue 編集・コメント投稿は禁止）。
4. **Red テスト（`red`）**: 設計とは別の独立した `delegate_task`（新規コンテキスト）で、Issue の業務例・AC、設計メモのコメント URL と、存在する場合だけ調査パックの URL を引き継ぎ、設計で決めた検証方針に沿って契約骨格と Red テストを作成し、失敗確認・ローカルコミットまで行う。Red 担当は設計メモを再投稿・上書きせず、AC と検証方針の対応が足りない場合は設計担当へ戻す。調査省略時は省略理由・確認済み前提・検証方法を含む設計メモだけを参照する。ただし `complexity:trivial` / `complexity:low` の軽量レーン対象では、委譲を分ける固定費が削減分を上回るため、設計担当が設計メモの記録後に同一委譲で続けて Red まで実施してよい（その場合も Red の手戻りで設計判断を書き換えず、モデル名の一致から統合可否を推定しない）。境界テストは既存の契約検査（import-linter・既存チェッカー・既存の境界テスト）を優先して不足分だけを足し、新規ヘルパーは複数ケースで再利用する場合に限る。Red の手戻りで設計判断を変える必要が出たら、テストを書き換えず設計工程へ差し戻す。挙動変更のない文書・配線のみの変更で Red 適用外の場合は、その理由と代替検証を引き継ぐ（Red 変更記録以外の Issue 編集・コメント投稿は禁止）。
5. **Green 実装（`implementation`）**: 独立した `delegate_task` で Issue コメントの設計メモと Red テストを確認・再現してから実装し、既存テスト・Red を改変せずに `checkCommand`（既定 `pnpm check`）と関連テストを通させる（反復中のみ対象テスト・`pnpm check:changed` 可）。完了時に implementation 担当が Conventional Commits 1.0.0（日本語）でコミットし、成功した `checkCommand` の対象ツリー ID（コミットで内容が変わっていないことを確認のうえ `git rev-parse "HEAD^{tree}"`）・実行条件（依存・設定・環境）を記録したうえで `origin t3/issue-<番号>` へ push して draft PR を作成し、CI を先行開始する（独立レビューと並列化。`ready` 化は通常経路の工程 7 または上記「短縮経路」の親照合で行う）。push 前全量検査の代替禁止・再利用条件は [push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) に従う。レビュー依頼前に [独立レビュー前の振り返りチェック](../code-review/SKILL.md#独立レビュー前の振り返りチェック) で自己照合し、結果を検証記録に添える（差し戻し周回の削減）。短縮経路の委譲 2 に該当する場合は、上記「短縮経路」のとおり実差分の再照合・自己レビュー記録まで実施し、範囲拡大時は自己承認せず通常経路へ戻す。
   - Red の仕様不備・fixture 不備で停止した場合は、上位担当へ返して対応 Issue に **Red 変更記録** を残してから修正する。
   - 同一エラーが 2 回続いた場合や詰まった場合は `escalation` 担当へ 1 回引き継ぐ。
6. **独立レビュー（`review`）**: 開始前に、対象差分全体に対する独立レビューの要否を [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で判定し、判定と根拠を記録する。自己レビュー可または目視確認可と判定した場合は独立した `delegate_task` を起動せず、該当する確認記録（自己レビューでは差分・反証・検証）を残して次へ進む（短縮経路で委譲 2 が全量検査・コミット・push・draft 作成まで完了し追加変更がない場合は、機械的な確認だけで `finalize` を起動せず親スレッドが上記「短縮経路」の完了照合と draft 解除を行う。難易度ラベルだけでは許可せず、事前調査の省略可否や設計・Red の同一担当可否とは別の判定とする）。独立レビュー必須の場合は、独立した `delegate_task`（読み取り専用・新規コンテキスト）で、累計差分（ベースブランチとの分岐点からステージ済み状態まで）と AC・検証証跡を渡す。第一候補は `design` / `implementation` と別系列のモデル（GPT 系列）を使う。
   - **フォールバック**: 第一候補モデル（例: `gpt-6.2-sol`）が使用量上限・エラー等で実行できない場合は、`review` 配列の次の候補（例: `["muse-wonder-1.0", "high"]`、別モデル・独立コンテキスト）へ切り替える。
   - **回数の判定（委譲前・再開時）**: 親は同一 Issue・作業ブランチの委譲記録から、委譲ID・工程・開始／完了・判定・残る Blocking を時系列の履歴として復元し、各委譲の前に照合済みの `reviewMaxRounds` と履歴を [回数判定スクリプト](scripts/review-rounds.mjs) へ渡す（履歴の JSON を標準入力、`node .agents/skills/issue-router/scripts/review-rounds.mjs <reviewMaxRounds>`）。初回レビューは組数に数えず、通常修正を開始した時点で1組を消費し、対応する再確認までは同じ組とする。同じ委譲IDの重複通知は1回だけ反映し、担当交代・新規指摘・再開で初期化しない。
   - 履歴の各項目は `{id, kind, status, result?, blocking?}` とし、`kind` は `initial-review`／`fix`／`re-review`／`escalation`／`escalation-review`、`status` は `started`／`completed`、完了したレビューの `result` は `passed`／`blocking`、`blocking` は残件の文字列配列とする。`blocking` のときは残件を必須とし、`passed` のときは空とする。
   - 判定の `action` に従う。`start-initial-review` では初回レビュー、`start-re-review` では同じ組の再確認を行う。`start-fix` のときだけ `implementation` が修正・再検証し、同じレビュワーで再確認する。`wait` では新しい委譲を始めない。`escalate` のときだけ原因・試した修正・反例を添えて `escalation` へ1回だけ渡し、その後は `start-escalation-review` で独立再確認する。`stop` では残件を示して停止し、上限到達や上位対応後の未解消を合格とみなしたり PR を `ready` 化したりしない。`proceed` は提出判定へ進める合図にすぎず、最終差分の承認は扱わない。履歴不明・欠落・矛盾・起動済みか不明な場合も `stop` として扱う。
   - **最終差分の独立確認（工程6の完了時・工程7の提出直前・工程8の追加修正後）**: 親は分岐点SHAと対象のツリーIDを組で記録する。ステージ済みは `git write-tree`、提出対象は `git rev-parse "<head>^{tree}"` で取得する。設計・実装・上位を含む修正者の履歴と、読み取り専用・独立コンテキストの確認記録（対象・担当・判定・残件・記録先）を [最終差分判定スクリプト](scripts/review-evidence.mjs) へ標準入力で渡し（`node .agents/skills/issue-router/scripts/review-evidence.mjs`）、`action` が `allow` のときだけ次へ進む。照合情報は `{reviewRequired, exemptionReason, current:{baseSha, treeId}, contributors:[{actorId, role}], reviews:[{reviewerId, recordRef, readOnly, independentContext, baseSha, treeId, scope, includesRed?, linkedPreviousTreeId?, coversImpact?, result, blocking}]}` とし、`recordRef` は子スレッドやコメント等で確認記録へ辿れる参照を必須とする。`contributors` の `role` は `design`／`implementation`／`fix`／`escalation-fix` とし、最終修正者を含む全員を漏れなく挙げる。`scope` は `full`／`incremental`、初回は Red・契約骨格を含む `full` とする。増分再確認は前回確認したツリー（合格・Blocking・旧分岐点の対象を含む）へ連結する。モデル名では独立性を判定せず、別モデルでも修正者本人は不可とし、同一モデルでも別担当・独立コンテキストなら可とする。同じツリーならコミット前後の確認を再利用し、追加変更・分岐点変更時は前回合格を流用せず、修正部分と影響範囲の再確認（前回対象と連結した `incremental`）を追加する。対象・担当・判定の欠落、自己承認、未解消 Blocking、要否不明では通常提出・draft 解除を止める。根拠のある適用外（code-review の判定で自己レビュー可・目視確認可とされた場合を含む。その判定結果を `exemptionReason` とする）は独立確認だけを省略し、最終 head の必須 CI 確認は維持する。先行 draft と CI 開始は許容する。
7. **コミット・PR 提出（`finalize`）**: 通常経路、または未 push 差分・レビュー修正・競合解消など追加のコミット／push 操作が必要な場合に `finalize` 担当の `delegate_task` を起動する。短縮経路で委譲 2 が全量検査・コミット・push・draft PR 作成まで完了し追加変更がない場合は、機械的な最終確認だけで `finalize` を起動せず、親スレッドが上記「短縮経路」の完了照合と最終 head の必須 CI 成功確認のうえで draft PR を `ready` 化する。`finalize` を起動した場合は、未 push の差分があれば Conventional Commits 1.0.0（日本語）でコミットし、[push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) に従って最終 push 対象と成功済みの `checkCommand`（既定 `pnpm check`）記録を照合する。**最終 push 内容（ツリー ID）と実行条件が成功済み記録と一致すると確認できる場合だけ**二重実行を避けて push し、一致を確認できない場合・レビュー修正・競合解消・依存/設定変更・証跡不足・失敗時は `checkCommand` を再実行し、成功するまで push しない（CI の `Check` は文書のみ等で `pnpm check:light` を選ぶため、CI で push 前全量検査を代替しない）。PR 本文は [AC 別検証・証拠管理](../../project-context.md#pr-本文の-ac-別検証証拠管理) に沿って最終 head の範囲・検証・未確認を記載する。提出直前に上記の最終差分判定で `allow` を確認し、CI の `full` / `light` の実行種別と区別して最終 head に対する必須チェック `Check` の成功を確認してから draft PR を `ready` 化する（draft PR がなければ作成して同様に確認する）。pre-push フックで停止した場合はバイパスせず、差分起因か環境起因かを temp の clone で切り分け、成果物 worktree の branch・commit・worktree 構成は変えない。親スレッドは PR リンク（`link_pull_request`）や CI・レビュー状況の確認報告、短縮経路での照合・draft 解除など機械的な最終操作のみを担う。
8. **PR 提出後のレビュー対応（小修正）**: 初回 PR 提出後のレビュー指摘などの小修正は、`finalize` を別途起動せず `implementation` 担当の 1 回の `delegate_task` で「修正〜`checkCommand`（既定 `pnpm check`）と関連テストの再検証〜コミット・push」を完結させ、複数指摘がある場合は **1 回にまとめて push** する（成功するまで push せず、[push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) の同一基準を適用する）。push 前にスタック全層のレビューを再取得し、[PR 本文基準](../../project-context.md#pr-本文の-ac-別検証証拠管理) に従って変更概要・該当 AC・未確認/残件・再検証証拠を更新して、push 後に現 head と本文を照合する。CI 待ちは pending のまま記録し、結果確定後に更新する。大きな修正や設計変更を伴う場合は通常の工程 6〜7 に戻る。追加修正のレビュー要否は、その差分に対して [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で再判定する（局所的な指摘対応だからといって元の累計差分全体を免除しない。元の累計差分が未承認なら `reviewRequired: true` を維持する）。追加修正後は工程6の最終差分判定を再実行し、`allow` でなければ通常提出・draft 解除へ進まない。

## チャットでの可視化・引き継ぎ

- **子スレッドリンクの常時表示**: 各工程で `delegate_task` を起動した直後に、返却された `link`（例: `[Independent review #939 (Muse Wonder 1.0)](t3-thread://...)`）をそのままチャットに出す。
- **完了待ち**: `delegate_task` は完了時に親を自動 wakeup する。`task_status` やスリープによるポーリングはしない。
- **成果物の引き継ぎ**: `delegate_task` は親の会話履歴を引き継がないため、必要な文脈はすべて **Issue コメント（調査パック・設計メモ・Red 変更記録。調査パックがあれば URL で設計へ渡し、局所省略時は省略理由・前提・検証方法を含む設計メモ URL を渡す）** と **Git（ブランチ／コミット／差分）** の参照先で渡す。
- **エラー・停止時**: 失敗した工程・モデル・エラー理由をそのまま報告し、フォールバック候補への切り替えまたは手動対応の選択肢を提示する。

## 旧 `t3 workflow` 定義の扱い

旧バージョンの `t3 workflow` 用実行器・導入スクリプトは廃止済み。ローカルの `~/.t3/userdata/workflows/`（または `T3CODE_WORKFLOWS`）に導入済みの旧ファイルが残っている場合は、実行中・待機中・一時停止中の run がないことを確認したうえで手動で削除する（スキルから自動削除はしない）。
