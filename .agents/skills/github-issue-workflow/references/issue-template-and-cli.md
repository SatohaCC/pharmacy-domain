# Issue テンプレート・サブ Issue 登録・PR レビュー返信コマンド

## サブ Issue 分割の例

タスク画面のレビューで「検索条件の URL 復元」「連続入力時のリクエスト抑制」「一覧より先に画面の枠を表示」「未保存の編集を閉じる前に確認」が挙がった場合、それぞれ完了を判定できるため分ける。URL の変換ヘルパーとそのテストは、URL 復元の作業に含める。

## Issue 種別ごとの必須要素

対象リポジトリに Issue テンプレート（`.github/ISSUE_TEMPLATE/` 等）がある場合は必須項目を満たす。テンプレートがない場合も以下を記録する。

- **バグ報告**: 再現手順、期待する動作、実際の動作。
- **機能追加・改善要望**: 依頼全体の課題、実現したいこと、対象範囲、受入条件、根拠、未決事項。
- **保全タスク**: 振る舞い不変の保全・整理作業は `maintenance.yml` を使い、変えるもの／変えないもの・受入条件・INV-T1 免除理由と保全条件。
- **作業タスク**: 個別にレビューする範囲、成果物、完了条件・検証方法、依存関係（起票時は目的のみでもよい）。
  精査完了（`ready`）時は機械検査に従い、`invalid`・`unknown`・実行エラーなら `ready` にせず、旧書式は人が照合する。`pass` だけで妥当性や着手を承認しない。
  基本例の成果・例外・禁止を対応 AC または範囲外（理由・境界・後続参照先付き）に、発動 INV を AC に結び、相互矛盾がないことを確認する。複数件は ID 参照（各 1 件以下なら省略可）。合意済み要件・確認事実・実現案・仮数値を区別し、共通検査コマンドを業務 AC に含めない。AC ID と変更履歴を保つ。

## Issue 起票・Sub-issues 登録 CLI

CLI では本文を引数に埋め込まず、UTF-8（BOM なし）の一時ファイルを作業ツリー外に置き `--body-file` で渡す（PowerShell 7 は `Set-Content -LiteralPath <file> -Encoding utf8NoBOM`）。本文更新は `gh issue edit` を使う。

作成・更新後に本文を読み返し、日本語・必須項目・ラベル（親 Issue は難易度ラベル 0 件、実装 Issue は 1 件）と Issue URL を確認する。

Sub-issues 登録（子の REST API 数値 `id` を取得し、親の番号へ登録）:

```text
gh api repos/<owner>/<repo>/issues/<child-number> --jq .id
gh api --method POST repos/<owner>/<repo>/issues/<parent-number>/sub_issues -F sub_issue_id=<child-id>
gh api --paginate repos/<owner>/<repo>/issues/<parent-number>/sub_issues --jq '.[].html_url'
```

分割後は親の Sub-issues 一覧で各子の URL を確認する。途中失敗時は作成済み Issue と紐付け状態を確認してから未完了分だけ再試行する。

[GitHub の Sub-issues REST API](https://docs.github.com/en/rest/issues/sub-issues)

## PR レビュー返信 CLI

取得コマンドはページをまたぐ場合も最後まで読む。インライン返信の POST には、返信先スレッドの起点コメントの数値 ID を使う（既存返信には `in_reply_to_id` がある）。返信本文は UTF-8 ファイルで渡す。

```text
gh api --paginate repos/<owner>/<repo>/pulls/<number>/comments
gh api --paginate repos/<owner>/<repo>/pulls/<number>/reviews
gh api --paginate repos/<owner>/<repo>/issues/<number>/comments
gh api --method POST repos/<owner>/<repo>/pulls/<number>/comments/<comment-id>/replies -F "body=@<file>" --jq .html_url
gh pr comment <number> --repo <owner>/<repo> --body-file <file>
```

[GitHub REST API のインライン返信](https://docs.github.com/en/rest/pulls/comments#create-a-reply-for-a-review-comment) · [`gh pr comment` のリファレンス](https://cli.github.com/manual/gh_pr_comment)
