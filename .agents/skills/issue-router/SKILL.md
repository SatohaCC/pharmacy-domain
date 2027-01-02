---
name: issue-router
description: T3 Code で対象プロジェクトの GitHub Issue をサブエージェント（delegate_task）で段階実行し、進捗を子スレッドリンク付きでチャットに報告するときに使う。dev-workflow の工程を自動委譲で進行し、手動での単発作業や Issue 精査のみには使わない。
---

# issue-router（サブエージェント / `delegate_task` 版）

対象リポジトリは Issue URL または現在の checkout の GitHub リモートから `<OWNER>/<REPO>` として特定する。Issue のタイトル・クローズは変更せず、本文・コメント・ラベル変更は着手前チェックの未決解消・調査パック・設計記録・Red 変更記録・`split:checked`・`ready` 遷移に限る。

親スレッドがオーケストレーターとなり、[routing.json](routing.json) のモデル分担に従って各工程を **`delegate_task`** で順次実行する。`t3 workflow` は使わない。

## 委譲前の基準固定（初回・再開）

1. 対象リポジトリで base ブランチ（通常 `main`、依存 PR なら先行ブランチ）を特定し、`git fetch origin +refs/heads/<base>:refs/remotes/origin/<base>` を実行する。初回は `git --no-replace-objects rev-parse --verify "refs/remotes/origin/<base>^{commit}"` の完全な SHA を記録し、**再開時は前回記録した SHA を使う**。
2. 信頼できる対象コミットの [照合スクリプト](scripts/resolve-routing.mts) を `git --no-replace-objects cat-file blob "${sha}:.agents/skills/issue-router/scripts/resolve-routing.mts"` で取得し、`node --input-type=module-typescript - $ref complexity:<level> $sha` で `baseRef`・`sha`・`complexity`・`sources`・`targets` を確定する。各 Git コマンドの失敗・照合エラーでは停止する。
3. `sources` の各参照を同じ SHA の `cat-file blob` で読み、各委譲前に再照合して子にも渡す。base が変わったら基準を明示して起動前チェックと経路選択をやり直す。

## 起動前チェック

1. 基準版の `devWorkflow` で着手承認、`sources.projectContext` で運用規約を確認する。
2. `gh issue view <NUM> --repo <OWNER>/<REPO> --json url,number,title,body,labels,state` で以下を確認する。
   - `OPEN` であり、難易度ラベル（`complexity:trivial` / `low` / `mid` / `high`）がちょうど 1 件、親子・依存関係が解決済みであること。
   - 依頼受領時の Issue 状態・ラベル・依頼種別を保持する。`ready`（`complexity:high` は `split:checked` も）がない場合は、親スレッドが [dev-workflow](../dev-workflow/SKILL.md#着手前チェック事前調査精査分割工程-23-のゲート) の着手前チェックを実施し、`issue-refinement` の `ready` 前機械検査で `status: "pass"` を確認したうえでラベルを更新する。受領時点で不足し親が揃えた場合は、工程開始前に着手承認を得る。
   - `split:checked` がある場合は既存調査パックの base SHA・本文版・AC/INV 対応を照合し、影響がなければ再利用する。
3. `t3_project_list` で対象プロジェクトを確認し、可能なら `link_issue` でリンクする。
4. 隣の `<リポジトリ名>-issue-<番号>` worktree と `t3/issue-<番号>` ブランチを確認する。既存作業がある場合は承認なしに上書きしない。

## ルーティング設定（`routing.json`）

`delegate_task` 起動前に `orchestrator_capabilities` を 1 回確認し、照合済みの `targets` を `target` に使う。`prePlan: false` は調査委譲なし、`review` は候補配列順に使用する。`checkCommand`（既定 `pnpm check`）と `reviewMaxRounds` も照合結果を使う。

## 実行手順（親スレッドが順次制御）

### 短縮経路（自己レビュー可能な局所修正・最大 2 回の委譲）

着手前に 4 条件（① `complexity:trivial` / `low` かつ保護領域外、②軽量レーン対象で設計と Red の同一担当可、③ `code-review` 判定で自己レビュー可または目視確認可、④起動前・着手前チェック完了）を**すべて**満たす場合のみ、親が標準工程 1（worktree 準備）を先行したうえで以下 2 回の委譲で完了できる。1 つでも欠ける場合は通常経路とする。

- **委譲 1（設計＋Red：`targets.design`）**: Issue コメントへ実装設計メモを記録したうえで、契約骨格と Red テスト作成・失敗確認・ローカルコミットまで行う。範囲拡大・未決・保護領域波及が判明した場合は停止して親へ返す。
- **委譲 2（実装＋自己レビュー＋提出準備：`targets.implementation`）**: Green 実装後、設計メモの変更境界と実差分を再照合する。範囲外判明時は自己承認せず通常経路の独立レビューへ戻す。範囲内なら振り返りチェック・自己レビュー記録・全量 `checkCommand` 成功（対象ツリー ID 記録）を確認してコミット・`origin t3/issue-<番号>` へ push・draft PR 作成を行う。
- **親スレッドによる完了照合と draft 解除**: 委譲 1・2 の成果物、全量検査ツリー ID と提出 head の一致、`link_pull_request` を照合し、[最終差分判定スクリプト](scripts/review-evidence.mts) で `action: "allow"` を確認する。最終 head の必須チェック `Check` 成功と未解決スレッドなしを確認できた場合のみ親が draft PR を `ready` 化する（`finalize` は起動しない）。

### 標準工程

1. **worktree 準備**: リポジトリ外に `<リポジトリ名>-issue-<番号>` を `sha` から `t3/issue-<番号>` ブランチで作成する。全工程を同一 worktree 内で順次進め、実験的な Git 書き込みは禁止する。
2. **調査パックの再利用・鮮度検証・再調査（`prePlan`）**: 親が鮮度確認・不足補完を担う。`targets.prePlan` が `false` 以外（`complexity:high`）で不足がある場合は独立した `delegate_task`（読み取り専用）に不足分を調べさせ、親が Issue コメントへ記録する。
3. **設計（`design`）**: 独立した `delegate_task` で実装設計を行い、対象 Issue コメントへ設計メモを直接記録する（コード・テストは書かない）。入力は調査パック URL と未決一覧（省略時は省略理由・前提・検証方法）に絞る。
4. **Red テスト（`red`）**: 設計とは別の `delegate_task`（`trivial`/`low` 軽量レーンは同一委譲可）で Red テストを作成し、失敗確認・ローカルコミットまで行う。設計判断の変更が必要なら設計へ差し戻す。
5. **Green 実装（`implementation`）**: `delegate_task` で設計メモと Red テストを確認・再現して実装し、`checkCommand` と関連テストを通す。振り返りチェックを添えてコミットし、成功した `checkCommand` の対象ツリー ID を記録して `origin t3/issue-<番号>` へ push・draft PR を作成する。Red 不備時は上位へ返し Issue に Red 変更記録を残す。同一 worktree 上の実装継続（テスト修正・検証・Draft PR 作成・レビュー指摘修正）は、新規 `delegate_task` を立てず前回の `implementation` 子スレッドへ `t3_thread_send` で継続してよい。同一エラー 2 回連続等は `escalation` へ 1 回引き継ぐ。
6. **独立レビュー（`review`）**: 自己レビュー可・目視確認可の判定以外は `delegate_task`（読み取り専用）で累計差分をレビューする。再レビュー（R2 以降）は新規スレッドを必須とせず、前回の `review` 子スレッドへ `t3_thread_send` で継続してよい。第一候補不可時は `review` 配列の次候補へ切り替える。
   - **回数判定**: 委譲前に履歴 JSON と `reviewMaxRounds` を [回数判定スクリプト](scripts/review-rounds.mts)（`node .agents/skills/issue-router/scripts/review-rounds.mts <reviewMaxRounds>`）へ渡し、`action`（`start-initial-review` / `start-re-review` / `start-fix` / `wait` / `escalate` / `start-escalation-review` / `stop` / `proceed`）に従う。
   - **最終差分の独立確認**: 完了時・提出直前・追加修正後に、修正者履歴と独立確認記録を [最終差分判定スクリプト](scripts/review-evidence.mts)（`node .agents/skills/issue-router/scripts/review-evidence.mts`）へ渡し、`action: "allow"` のときだけ次へ進む。
7. **コミット・PR 提出（`finalize`）**: 未 push 差分・レビュー修正・競合解消等がある場合に `finalize` を起動する。最終 push 対象（ツリー ID）と成功済み `checkCommand` 記録が一致する場合のみ二重実行を避け、それ以外は `checkCommand` を再実行して成功後に push する。最終差分判定 `allow` と最終 head の必須チェック `Check` 成功を確認してから draft PR を `ready` 化する。
8. **PR 提出後のレビュー対応（小修正）**: `implementation` の 1 回の `delegate_task` で修正〜`checkCommand` 再検証〜1 回にまとめて push〜PR 本文更新まで完結させる。追加修正後も `review` 要否判定と最終差分判定を再実行する。

## チャットでの可視化

各工程で `delegate_task` を起動した直後に、返却された `link` をそのままチャットに出す。
