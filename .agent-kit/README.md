# Agent Kit

汎用スキルと検査スクリプトを Git リポジトリ間で共有するためのキットです。導入先で Git、型除去に対応する Node.js 26 以降、および共有リポジトリの URL を用意します。

## 初期導入

作業ツリーを整理し、共有リポジトリの URL とブランチ名に置き換えて実行します。

```sh
git subtree add --prefix=.agent-kit <共有リポジトリURL> main --squash
```

`.agent-kit/templates/` 以下の隠しファイルも含め、同じ相対パスでリポジトリルートへコピーします。既存ファイルがあれば内容を統合します。`AGENTS.snippet.md` の内容をルートの `AGENTS.md` に取り込み、`.agents/project-context.md` と `.agents/verification.md` に固有手順を追記します。

`.agents/config/agent-kit.json` の `skills` と `targets` を調整し、リポジトリルートで実行します。

```sh
node .agent-kit/scripts/sync-skill-wrappers.mts
node .agent-kit/scripts/sync-skill-wrappers.mts --check
```

設定と生成されたラッパーをバージョン管理に含めます。

## 編集ガード

既存の pre-commit フックにリポジトリルートで実行する以下のコマンドを追加し、失敗ステータスを伝播させます。フックがなければ同じコマンドを実行するフックを用意します。

```sh
node .agent-kit/scripts/check-agent-kit-readonly.mts --staged
```

PR CI では履歴とベースブランチの追跡 ref を取得し、以下を実行します。`origin/main` は実際の PR ベースに置き換えます。ドキュメントのみの PR でも実行します。

```sh
node .agent-kit/scripts/check-agent-kit-readonly.mts --base origin/main
```

ローカルでは subtree 同期中のメッセージ、または `ALLOW_AGENT_KIT_EDIT=1` が許可条件です。CI は差分に含まれる Agent Kit 変更の非マージコミットを調べます。既定では subtree 同期コミットを許可します。`guard.allowCommitTrailer` を明示的に許可する運用では、コミット末尾の `Allow-Agent-Kit-Edit: <理由>` も有効です。

## 更新

```sh
git subtree pull --prefix=.agent-kit <共有リポジトリURL> main --squash
node .agent-kit/scripts/sync-skill-wrappers.mts
node .agent-kit/scripts/sync-skill-wrappers.mts --check
```
