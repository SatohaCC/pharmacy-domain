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
   - `ready` ラベルと、`complexity:high` は `split:checked` ラベルがあること。ない場合は起動保留で終了せず、親スレッドが [dev-workflow](../dev-workflow/SKILL.md#着手前チェック事前調査分割工程-24-のゲート) の着手前チェックを実施する。未決は人に選択肢を表示して解消し、`complexity:high` で `split:checked` がない場合は事前調査を実施して調査パックを親が Issue コメントへ記録し、分割チェックの条件を満たせば `ready` 遷移と同時に `split:checked` を付与する。この経路で自動で `ready` 化した場合は、既に `ready` だった Issue とは扱わず、工程開始前に `ready` 判定結果（未決ゼロ・AC・範囲外・INV 発動判定）を提示して着手承認を得る。回答や承認が得られない場合や分割が完了しない場合のみ起動を保留する
   - `split:checked` がある場合は調査パックのコメントを確認し、記録時の base SHA と現 base、Issue 本文更新時刻とパック記録時刻を照合する。不一致があれば `prePlan` 工程で再調査する
3. `t3_project_list` で対象プロジェクトを確認し、可能なら `link_issue` で対象 Issue をスレッドにリンクする。
4. 対象リポジトリの隣の `<リポジトリ名>-issue-<番号>` worktree と `t3/issue-<番号>` ブランチを確認する。既存作業がある場合は残差分と公開状況を報告し、ユーザー承認なしに削除・上書きしない。

## ルーティング設定（`routing.json`）

- `models`: 利用するモデル ID・`provider`・`label`・`family`・`effortOption`・`allowedEfforts` の対応表。
- `routes["complexity:*"]`: 難易度ごとの `prePlan`（`false` または `[モデル, 推論レベル]` の事前調査指定）・`design`・`red`・`review`（優先順の候補配列）。
- `implementation` / `escalation` / `finalize`: 実装・引き継ぎ・PR 提出のモデルと推論レベル。
- `reviewMaxRounds`: 通常修正と再レビューの最大回数。
- `checkCommand`: 検証コマンド（既定 `pnpm check`）。

`delegate_task` 起動前に `orchestrator_capabilities` を 1 回確認し、照合済みの `targets` から担当工程の値を `target` に使う。`review` は候補順、`prePlan: false` は調査委譲なし。`design` と `red` が同値でも mid / high は別委譲とし、同一担当を許す条件は実行手順に従う。`checkCommand` と `reviewMaxRounds` も同じ結果を使う。

## 実行手順（親スレッドが順次制御）

1. **worktree 準備**: 1 Issue＝1 worktree。リポジトリ外に `<リポジトリ名>-issue-<番号>` を照合済みの `sha` から `t3/issue-<番号>` ブランチで作成する。以降の全工程は同一 worktree 内で順次進め、書き込み工程を重ねない。成果物 worktree 上での実験的な Git 書き込み（試し commit・branch 作成・worktree 切替・probe ファイルの作成/削除、テストハーネス相当の再現操作を含む）は禁止し、フック失敗等の切り分けは temp の clone/worktree で行う。
2. **事前調査の鮮度検証・再調査（`prePlan`）**: `targets.prePlan` が `false` 以外の場合（現行は `complexity:high` のみ）に限り、起動前チェックで照合した調査パックの鮮度を確定する。起動前チェックで作成・記録した直後のパックは鮮度 OK として再調査しない。鮮度 OK なら再利用して設計へ進む。陳腐化・不足があれば `targets.prePlan` のモデル・推論レベルで独立した `delegate_task`（読み取り専用・新規コンテキスト）を起動し、[pre-impl-research](../pre-impl-research/SKILL.md) に沿って不足分の調査パックを作成させる。調査担当は Issue への投稿を行わずパックを返し、親スレッドが内容・対象 Issue を確認してコメントへ記録する。判断（分割要否の最終決定・設計方針の確定）は行わず、後続の設計工程に委ねる。`targets.prePlan` のモデルが実行不可の場合は `targets.design` のモデルで再試行し、それも不可なら理由を記録して調査なしで設計へ進む。
3. **設計（`design`）**: 1 つの独立した `delegate_task`（新規コンテキスト）で最小設計だけを行い、**対象 Issue のコメントへ最小設計メモを直接記録**する。コードとテストは書かない。引き継ぎ文脈は調査パックのコメント URL と未決一覧に絞り、設計メモはパックとの差分（未決の確定、パックから変える点と理由、分割判定を覆す場合の理由、AC とテスト対応の差分、`complexity:high` のみ分担の有用性）だけを記録する。パックで確定済みの切り分け・型一覧・ギャップは再掲しない。**既存データ・設定との互換** と **可視性** は、保存形式・認可・一覧/検索/キャッシュに触れる変更でのみ 1 行ずつ記録し、対象外と判定済みなら再掲しない。新たに分割が必要と判断した場合は親スレッドへ返し、親は着手前チェックへ戻して分割と再チェックを行ってから再開する（設計記録以外の Issue 編集・コメント投稿は禁止）。
4. **Red テスト（`red`）**: 設計とは別の独立した `delegate_task`（新規コンテキスト）で、設計メモと調査パックの URL だけを引き継ぎ、契約骨格と Red テストの作成・失敗確認・ローカルコミットまで行う。ただし `complexity:trivial` / `complexity:low` の軽量レーン対象では、委譲を分ける固定費が削減分を上回るため、設計担当が設計メモの記録後に同一委譲で続けて Red まで実施してよい（その場合も Red の手戻りで設計判断を書き換えない）。境界テストは既存の契約検査（import-linter・既存チェッカー・既存の境界テスト）を優先して不足分だけを足し、新規ヘルパーは複数ケースで再利用する場合に限る。Red の手戻りで設計判断を変える必要が出たら、テストを書き換えず設計工程へ差し戻す。挙動変更のない文書・配線のみの変更で Red 適用外の場合は、その理由と代替検証を引き継ぐ（Red 変更記録以外の Issue 編集・コメント投稿は禁止）。
5. **Green 実装（`implementation`）**: 独立した `delegate_task` で Issue コメントの設計メモと Red テストを確認・再現してから実装し、既存テスト・Red を改変せずに `checkCommand`（既定 `pnpm check`）と関連テストを通させる（反復中のみ対象テスト・`pnpm check:changed` 可）。完了時に implementation 担当が Conventional Commits 1.0.0（日本語）でコミットし、成功した `checkCommand` の対象ツリー ID（コミットで内容が変わっていないことを確認のうえ `git rev-parse "HEAD^{tree}"`）・実行条件（依存・設定・環境）を記録したうえで `origin t3/issue-<番号>` へ push して draft PR を作成し、CI を先行開始する（独立レビューと並列化。`ready` 化は工程 7 で行う）。push 前全量検査の代替禁止・再利用条件は [push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) に従う。レビュー依頼前に [独立レビュー前の振り返りチェック](../code-review/SKILL.md#独立レビュー前の振り返りチェック) で自己照合し、結果を検証記録に添える（差し戻し周回の削減）。
   - Red の仕様不備・fixture 不備で停止した場合は、上位担当へ返して対応 Issue に **Red 変更記録** を残してから修正する。
   - 同一エラーが 2 回続いた場合や詰まった場合は `escalation` 担当へ 1 回引き継ぐ。
6. **独立レビュー（`review`）**: 開始前に、対象差分全体に対する独立レビューの要否を [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で判定し、判定と根拠を記録する。自己レビュー可または目視確認可と判定した場合は独立した `delegate_task` を起動せず、該当する確認記録（自己レビューでは差分・反証・検証）を残して工程7へ進む（難易度ラベルだけでは許可しない。事前調査の省略可否や設計・Red の同一担当可否とは別の判定とする）。独立レビュー必須の場合は、独立した `delegate_task`（読み取り専用・新規コンテキスト）で、累計差分（ベースブランチとの分岐点からステージ済み状態まで）と AC・検証証跡を渡す。第一候補は `design` / `implementation` と別系列のモデル（GPT 系列）を使う。
   - **フォールバック**: 第一候補モデル（例: `gpt-6.2-sol`）が使用量上限・エラー等で実行できない場合は、`review` 配列の次の候補（例: `["muse-wonder-1.0", "high"]`、別モデル・独立コンテキスト）へ切り替える。
   - **回数の判定（委譲前・再開時）**: 親は同一 Issue・作業ブランチの委譲記録から、委譲ID・工程・開始／完了・判定・残る Blocking を時系列の履歴として復元し、各委譲の前に照合済みの `reviewMaxRounds` と履歴を [回数判定スクリプト](scripts/review-rounds.mjs) へ渡す（履歴の JSON を標準入力、`node .agents/skills/issue-router/scripts/review-rounds.mjs <reviewMaxRounds>`）。初回レビューは組数に数えず、通常修正を開始した時点で1組を消費し、対応する再確認までは同じ組とする。同じ委譲IDの重複通知は1回だけ反映し、担当交代・新規指摘・再開で初期化しない。
   - 履歴の各項目は `{id, kind, status, result?, blocking?}` とし、`kind` は `initial-review`／`fix`／`re-review`／`escalation`／`escalation-review`、`status` は `started`／`completed`、完了したレビューの `result` は `passed`／`blocking`、`blocking` は残件の文字列配列とする。`blocking` のときは残件を必須とし、`passed` のときは空とする。
   - 判定の `action` に従う。`start-initial-review` では初回レビュー、`start-re-review` では同じ組の再確認を行う。`start-fix` のときだけ `implementation` が修正・再検証し、同じレビュワーで再確認する。`wait` では新しい委譲を始めない。`escalate` のときだけ原因・試した修正・反例を添えて `escalation` へ1回だけ渡し、その後は `start-escalation-review` で独立再確認する。`stop` では残件を示して停止し、上限到達や上位対応後の未解消を合格とみなしたり PR を `ready` 化したりしない。`proceed` は提出判定へ進める合図にすぎず、最終差分の承認は扱わない。履歴不明・欠落・矛盾・起動済みか不明な場合も `stop` として扱う。
   - **最終差分の独立確認（工程6の完了時・工程7の提出直前・工程8の追加修正後）**: 親は分岐点SHAと対象のツリーIDを組で記録する。ステージ済みは `git write-tree`、提出対象は `git rev-parse "<head>^{tree}"` で取得する。設計・実装・上位を含む修正者の履歴と、読み取り専用・独立コンテキストの確認記録（対象・担当・判定・残件・記録先）を [最終差分判定スクリプト](scripts/review-evidence.mjs) へ標準入力で渡し（`node .agents/skills/issue-router/scripts/review-evidence.mjs`）、`action` が `allow` のときだけ次へ進む。照合情報は `{reviewRequired, exemptionReason, current:{baseSha, treeId}, contributors:[{actorId, role}], reviews:[{reviewerId, recordRef, readOnly, independentContext, baseSha, treeId, scope, includesRed?, linkedPreviousTreeId?, coversImpact?, result, blocking}]}` とし、`recordRef` は子スレッドやコメント等で確認記録へ辿れる参照を必須とする。`contributors` の `role` は `design`／`implementation`／`fix`／`escalation-fix` とし、最終修正者を含む全員を漏れなく挙げる。`scope` は `full`／`incremental`、初回は Red・契約骨格を含む `full` とする。増分再確認は前回確認したツリー（合格・Blocking・旧分岐点の対象を含む）へ連結する。モデル名では独立性を判定せず、別モデルでも修正者本人は不可とし、同一モデルでも別担当・独立コンテキストなら可とする。同じツリーならコミット前後の確認を再利用し、追加変更・分岐点変更時は前回合格を流用せず、修正部分と影響範囲の再確認（前回対象と連結した `incremental`）を追加する。対象・担当・判定の欠落、自己承認、未解消 Blocking、要否不明では通常提出・draft 解除を止める。根拠のある適用外（code-review の判定で自己レビュー可・目視確認可とされた場合を含む。その判定結果を `exemptionReason` とする）は独立確認だけを省略し、最終 head の必須 CI 確認は維持する。先行 draft と CI 開始は許容する。
7. **コミット・PR 提出（`finalize`）**: `finalize` 担当の `delegate_task` で未 push の差分があれば Conventional Commits 1.0.0（日本語）でコミットし、[push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) に従って最終 push 対象と成功済みの `checkCommand`（既定 `pnpm check`）記録を照合する。**最終 push 内容（ツリー ID）と実行条件が成功済み記録と一致すると確認できる場合だけ**二重実行を避けて push し、一致を確認できない場合・レビュー修正・競合解消・依存/設定変更・証跡不足・失敗時は `checkCommand` を再実行し、成功するまで push しない（CI の `Check` は文書のみ等で `pnpm check:light` を選ぶため、CI で push 前全量検査を代替しない）。提出直前に上記の最終差分判定で `allow` を確認し、CI の `full` / `light` の実行種別と区別して最終 head に対する必須チェック `Check` の成功を確認してから draft PR を `ready` 化する（draft PR がなければ作成して同様に確認する）。pre-push フックで停止した場合はバイパスせず、差分起因か環境起因かを temp の clone で切り分け、成果物 worktree の branch・commit・worktree 構成は変えない。親スレッドは PR リンク（`link_pull_request`）や CI・レビュー状況の確認報告など機械的な最終操作のみを担う。
8. **PR 提出後のレビュー対応（小修正）**: 初回 PR 提出後のレビュー指摘などの小修正は、`finalize` を別途起動せず `implementation` 担当の 1 回の `delegate_task` で「修正〜`checkCommand`（既定 `pnpm check`）と関連テストの再検証〜コミット・push」を完結させ、複数指摘がある場合は **1 回にまとめて push** する（成功するまで push せず、[push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) の同一基準を適用する）。大きな修正や設計変更を伴う場合は通常の工程 6〜7 に戻る。追加修正のレビュー要否は、その差分に対して [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で再判定する（局所的な指摘対応だからといって元の累計差分全体を免除しない。元の累計差分が未承認なら `reviewRequired: true` を維持する）。追加修正後は工程6の最終差分判定を再実行し、`allow` でなければ通常提出・draft 解除へ進まない。

## チャットでの可視化・引き継ぎ

- **子スレッドリンクの常時表示**: 各工程で `delegate_task` を起動した直後に、返却された `link`（例: `[Independent review #939 (Muse Wonder 1.0)](t3-thread://...)`）をそのままチャットに出す。
- **完了待ち**: `delegate_task` は完了時に親を自動 wakeup する。`task_status` やスリープによるポーリングはしない。
- **成果物の引き継ぎ**: `delegate_task` は親の会話履歴を引き継がないため、必要な文脈はすべて **Issue コメント（調査パック・設計メモ・Red 変更記録。調査パックはコメント URL で設計へ渡す）** と **Git（ブランチ／コミット／差分）** の参照先で渡す。
- **エラー・停止時**: 失敗した工程・モデル・エラー理由をそのまま報告し、フォールバック候補への切り替えまたは手動対応の選択肢を提示する。

## 旧 `t3 workflow` 定義の扱い

旧バージョンの `t3 workflow` 用実行器・導入スクリプトは廃止済み。ローカルの `~/.t3/userdata/workflows/`（または `T3CODE_WORKFLOWS`）に導入済みの旧ファイルが残っている場合は、実行中・待機中・一時停止中の run がないことを確認したうえで手動で削除する（スキルから自動削除はしない）。
