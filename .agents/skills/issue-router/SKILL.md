---
name: issue-router
description: T3 Code の Workflow 利用を明示された場合に、対象プロジェクトの GitHub Issue を T3 Code の issue-router で起動・再実行し、進捗をチャットに報告する。「#123 を回して」「#123 を issue-router で起動して」「#123 を再実行して」「#123 の進捗は？」などで使う。
---

# issue-router

対象リポジトリは、Issue URL の所有者とリポジトリ名、または番号指定時は現在の checkout の GitHub リモートから `<OWNER>/<REPO>` として特定する。T3 のプロジェクト設定および issue-router が受け付ける Issue URL と照合する。候補が曖昧な場合は対象を確認する。起動・再実行の依頼でワークフローを操作し、進捗確認だけなら読み取りで完結する。Issue の本文・タイトル・ラベルの変更、設計記録以外のコメント投稿、クローズは行わない。ユーザーの明示的な許可なくロックを削除しない。

## 既存実行の確認

- `t3 workflow list --json --limit 100` で一覧を取得する。必要なら `--before <RUN_ID>` で続きを確認する。workflow が `issue-router` で、`subject.url` または `subject.address` が対象 Issue と一致する実行を探す。subject 設定前の実行は直近の起動結果と起動キーも照合する。
- `t3 workflow show <RUN_ID> --json` で `run.status`、`run.detail`、`steps` を確認する。実行中や待機中の実行があれば、同じ Issue の新規実行を作らずその実行を追う。
- `paused` は失敗工程と原因を確認し、解消済みで再実行依頼があれば `t3 workflow resume <RUN_ID> --json` で再試行する。旧バージョンが未登録の場合はエラーを報告し、残作業を確認する前に新規起動や旧実行の取消をしない。
- 停止・終了済み（`stopped` など）は `resume` できない。停止原因の解消と、既に提出された PR の状態を確認する。既存作業（worktree・ブランチ・残差分）がなければ起動前チェックへ進む。
- 停止・終了済みまたは再開不能な `paused`（旧版未登録など）の run に加えて既存作業が残っている場合は、起動前チェックへ進む前にチャット内で単一モデルによる手動引き継ぎを既定にせず、次の選択肢を提示してユーザーと続行方法を決める。
  1. **新規実行でやり直す（推奨・残差分は継承しない）**: 実行器（[workflow.mjs](scripts/workflow.mjs) の `prepare`）はローカル・リモートの既存ブランチや同名 worktree があると停止し、`origin/<base>` から新規作成する。そのため残差分は引き継がず再設計・再実装する。旧 worktree・旧ブランチに提出済み PR がある場合は、先にその PR の継続・クローズ方針を決める。未コミット差分や独自コミットは、作業ツリー外の patch（`git diff` / `git format-patch`）または別名ブランチへ退避して `git status` と退避先の内容を確認してから、ユーザーの許可を得て旧 worktree・旧ブランチを片付けて起動前チェックへ進む。
  2. **チャットで手動引き継ぐ（例外・残差分を活用）**: Workflow 外では [routing.json](routing.json) のモデル分担が自動で効かないことを明示する。続行時は各工程を [routing.json](routing.json) の指定モデルへ別スレッドで委譲して再現する（単一モデルで進める場合はユーザーの明示承認を得て、レビューは [agent-delegation.md](../../references/agent-delegation.md) に従い別主体へ依頼する）。旧 run は `stopped` のまま残り、旧 worktree・ロックはユーザーの明示的な許可なく削除しない。

## 起動前チェック

1. リポジトリの `.agents/skills/dev-workflow/SKILL.md` の着手承認と `.agents/project-context.md` の運用を確認する。
2. `gh issue view <NUM> --repo <OWNER>/<REPO> --json url,number,title,body,labels,state` で取得。OPEN、`ready`、難易度ラベルがちょうど1件（`complexity:trivial`、`complexity:low`、`complexity:mid`、`complexity:high`）であることを確認する。本文と GitHub の親子・依存関係を照合し、分割済みの親や着手条件が未達の Issue の起動は保留する。
3. 導入済みの設定（project、repository、root、base）と対象を照合する。ベースは通常 main、依存 PR があれば先行ブランチを指定して導入する。対象リポジトリの隣の「リポジトリ名-issue-番号」ディレクトリと t3/issue-番号ブランチを確認する。既存の作業があれば新規起動を保留し、残差分と公開状況を報告する。旧版のロックがあれば所有者も確認する。

## T3 専用設定の管理

[ルート定義](routing.json) のモデル設定はモデル ID と推論レベルの組。各難易度の design が設計と Red、implementation が分担と統合、escalation が同一エラー2回後の引き継ぎ、review が別系列の候補、finalize が PR を担当する。通常修正は実装を完了した担当が reviewMaxRounds 回まで行い、残れば escalation に1回渡して最終確認する。

信頼できる版の [導入スクリプト](scripts/install.mjs) と [実行器](scripts/workflow.mjs) を使う。対象の主 checkout で次を実行する。既存定義は先に退避し、旧版の実行と一時停止中の再開予定を確認する。変更時は版番号を上げて再導入する。

    node .agents/skills/issue-router/scripts/install.mjs <T3プロジェクトID> <版番号> [ベースブランチ]

`T3CODE_WORKFLOWS` があればそのディレクトリ、既定では T3 データディレクトリの workflows に導入する。主 checkout でのみ実行し、既存版に実行中・待機中・一時停止中の run があれば更新を中止する。旧版は同じ場所に `issue-router.ts.v<版>.bak` として退避する。設定は導入時に固定する。通常の dev-workflow からは導入も起動もしない。

起動時にも GitHub で Issue の状態・難易度・子 Issue・依存を再確認する。競合時は停止理由を確認し、既存作業を保護する。PR 提出時には GitHub の対象ブランチ、ベースと head SHA を照合し、`verify-pr` の結果にある URL と CI 状況を報告する。未登録・実行中・失敗の場合はその旨を明記し、project-context の CI 確認手順に従う。

上位担当は最小設計と AC 別 Red ケースをまとめ、high の場合のみ分担の有用性も検討する。一括なら空配列を返す。Router が本人名義の設計コメントを確認してから Red を依頼する。記録に失敗したら原因を解消して同じ run を再開する。引き継ぎでは作業ディレクトリと差分を保持する。マージ後に未保存の変更がないことを確認して専用 worktree を片付ける。

## 新規起動

- GitHub REST の `gh api repos/<OWNER>/<REPO>/issues/<NUM>` などから完全な T3 Issue ペイロードを作る。本文やラベルを省略したダミー入力で起動を試さない。
- 確認済みの形式は `tracker: "github"`、`host: "github.com"`、`scope: "<OWNER>/<REPO>"`、`key` は番号の文字列、`displayKey` は `#<NUM>`、`url` は GitHub の `html_url`。さらに `title`、`body`、`state: { name: "open", category: "open" }`、`labels: [{ name, color }]`、`author: { login, name, avatarUrl }`、`assignees`、`createdAt`、`updatedAt`、`closedAt`（OPEN は null）、`commentCount`、`projectId` と `projectTitle`（`t3_project_list` または T3 Code のプロジェクト一覧で取得し、ワークフローの設定と照合）。日時は GitHub の ISO 文字列を保持し、担当者がいれば実データを使う。ランタイムがスキーマエラーを返したら該当フィールドを確認して修正する。
- `t3 workflow start issue-router --key <KEY> --input <JSON> --json` を実行する。キーは論理的な起動要求ごとに一意にし、応答不明時は同じキーを再利用する。JSON は PowerShell で `ConvertTo-Json -Compress -Depth 10` して引数に渡す。ランチャーが引用符を壊す場合は、その環境の T3 CLI のネイティブ入口から JSON を単一引数で渡す。
- 返った run ID で `show` を実行し、対象と工程を確認してチャットに報告する。利用可能なら対象 Issue を T3 にリンクする。

## チャットでの進捗

- 起動・再開・実行中の run への合流後は、起動元のチャットで最初の状態を報告し、そのターンで監視を続ける。`t3 workflow show <RUN_ID> --json` を30 秒ごとに確認する。タイトルが変わらなくても run.status を確認し、エージェントの実行中は waiting でも監視を続ける。起動確認だけで最終回答を返さない。
- タイトルに出る工程・モデルが変わったら、新しい工程と担当モデルをチャットに短く投稿する。タイトルが更新される前は steps で確認し、実行結果を推測しない。待機中はエージェント実行中か承認・入力待ちかを detail と steps で判定する。
- 完了・停止・一時停止・ユーザー入力が必要になった時点で、状態、理由、PR URL が確認できた場合はその URL を報告する。状態が変わらない間は同じ内容を繰り返さない。チャットのターン終了後はこの監視による報告も終了する。
