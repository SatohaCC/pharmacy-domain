---
name: issue-router
description: 対象プロジェクトの GitHub Issue を T3 Code の issue-router で起動・再実行し、進捗をチャットに報告する。「#123 を回して」「#123 を issue-router で起動して」「#123 を再実行して」「#123 の進捗は？」などで使う。
---

# issue-router

対象リポジトリは、Issue URL の所有者とリポジトリ名、または番号指定時は現在の checkout の GitHub リモートから `<OWNER>/<REPO>` として特定する。T3 のプロジェクト設定および issue-router が受け付ける Issue URL と照合する。候補が曖昧な場合は対象を確認する。起動・再実行の依頼でワークフローを操作し、進捗確認だけなら読み取りで完結する。Issue の本文・タイトル・ラベルの変更、コメント投稿、クローズは行わない。ユーザーの明示的な許可なくロックを削除しない。

## 既存実行の確認

- `t3 workflow list --json --limit 100` で一覧を取得する。必要なら `--before <RUN_ID>` で続きを確認する。workflow が `issue-router` で、`subject.url` または `subject.address` が対象 Issue と一致する実行を探す。subject 設定前の実行は直近の起動結果と起動キーも照合する。
- `t3 workflow show <RUN_ID> --json` で `run.status`、`run.detail`、`steps` を確認する。実行中や待機中の実行があれば、同じ Issue の新規実行を作らずその実行を追う。
- `paused` は失敗工程と原因を確認し、解消済みで再実行依頼があれば `t3 workflow resume <RUN_ID> --json` で再試行する。旧バージョンが未登録の場合はエラーを報告し、残作業を確認する前に新規起動や旧実行の取消をしない。
- 停止・終了済みから新規実行する場合は停止原因の解消を確認してから起動前チェックへ進む。既に提出された PR があれば、その状態も確認する。

## 起動前チェック

1. リポジトリの `.agents/skills/dev-workflow/SKILL.md` の着手承認と `.agents/project-context.md` の運用を確認する。
2. `gh issue view <NUM> --repo <OWNER>/<REPO> --json url,number,title,body,labels,state` で取得。OPEN、`ready`、難易度ラベルがちょうど1件（`complexity:trivial`、`complexity:low`、`complexity:mid`、`complexity:high`）であることを確認する。本文と GitHub の親子・依存関係を照合し、分割済みの親や着手条件が未達の Issue の起動は保留する。
3. 現在の T3 データディレクトリにある `workflows/issue-router.ts` を読み、`worktreePath` と `lockPath` から対象 Issue のパスを確認する。ロックがあれば所有する実行を確認する。既存 worktree があれば `git -C <WORKTREE> status --short` とブランチの未公開コミットを確認する。router の準備・終了処理は worktree を強制削除できるため、所有者不明、未保存の作業あり、または先行実行との競合があれば保留し、理由を報告する。

## 新規起動

- GitHub REST の `gh api repos/<OWNER>/<REPO>/issues/<NUM>` などから完全な T3 Issue ペイロードを作る。本文やラベルを省略したダミー入力で起動を試さない。
- 確認済みの形式は `tracker: "github"`、`host: "github.com"`、`scope: "<OWNER>/<REPO>"`、`key` は番号の文字列、`displayKey` は `#<NUM>`、`url` は GitHub の `html_url`。さらに `title`、`body`、`state: { name: "open", category: "open" }`、`labels: [{ name, color }]`、`author: { login, name, avatarUrl }`、`assignees`、`createdAt`、`updatedAt`、`closedAt`（OPEN は null）、`commentCount`、`projectId` と `projectTitle`（`t3_project_list` または T3 Code のプロジェクト一覧で取得し、ワークフローの設定と照合）。日時は GitHub の ISO 文字列を保持し、担当者がいれば実データを使う。ランタイムがスキーマエラーを返したら該当フィールドを確認して修正する。
- `t3 workflow start issue-router --key <KEY> --input <JSON> --json` を実行する。キーは論理的な起動要求ごとに一意にし、応答不明時は同じキーを再利用する。JSON は PowerShell で `ConvertTo-Json -Compress -Depth 10` して引数に渡す。ランチャーが引用符を壊す場合は、その環境の T3 CLI のネイティブ入口から JSON を単一引数で渡す。
- 返った run ID で `show` を実行し、対象と工程を確認してチャットに報告する。利用可能なら対象 Issue を T3 にリンクする。

## チャットでの進捗

- 起動・再実行後は、起動元のチャットで最初の状態を報告し、そのターンで監視を続ける。`t3 workflow show <RUN_ID> --json` を間隔を空けて確認する。
- タイトルに出る工程・モデルが変わったら、新しい工程と担当モデルをチャットに短く投稿する。タイトルが更新される前は steps で確認し、実行結果を推測しない。待機中はエージェント実行中か承認・入力待ちかを detail と steps で判定する。
- 完了・停止・一時停止・ユーザー入力が必要になった時点で、状態、理由、PR URL が確認できた場合はその URL を報告する。状態が変わらない間は同じ内容を繰り返さない。チャットのターン終了後はこの監視による報告も終了する。
