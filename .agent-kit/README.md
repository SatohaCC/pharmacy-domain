# agent-kit

複数プロジェクトで使い回す汎用スキル・スクリプト層。`git subtree` で各プロジェクトへ配布し、各プロジェクト固有の規約・設定は `.agents/` に置く。

## 構成

- `skills/` — プロジェクト非依存の汎用スキル本体
- `scripts/` — Node 標準ライブラリのみで動作する汎用スクリプト
- `templates/` — 導入雛形（コピー先の相対階層そのまま）

## 導入手順

1. 共有リポジトリから取り込む。

   ```sh
   git subtree add --prefix .agent-kit <共有リポジトリURL> main --squash
   ```

2. 導入雛形を複製する。

   ```sh
   cp -r .agent-kit/templates/.agents ./
   cp -r .agent-kit/templates/.github ./
   cp .agent-kit/templates/AGENTS.snippet.md ./AGENTS.md
   cp .agent-kit/templates/CLAUDE.md ./
   ```

   `.agents/config/agent-kit.json` の `skills` は利用するスキルだけに絞る。

3. スキルラッパーを生成する（外部 npm 依存なし）。

   ```sh
   node .agent-kit/scripts/sync-skill-wrappers.mts --config .agents/config/agent-kit.json
   ```

   鮮度検査は `--check` を付けて実行する。

4. 編集禁止ガードを pre-commit と CI に組み込む。
   - pre-commit: `.agent-kit/` のステージがある場合に `node .agent-kit/scripts/check-agent-kit-readonly.mts --staged --config .agents/config/agent-kit.json` を実行する。
   - CI: PR 差分に対して `node .agent-kit/scripts/check-agent-kit-readonly.mts --base "origin/<ベース>" --config .agents/config/agent-kit.json` を実行する（ベース参照のため `fetch-depth: 0` で取得する）。

## 更新手順

```sh
git subtree pull --prefix .agent-kit <共有リポジトリURL> main --squash
```

## 編集禁止ルール

- `.agent-kit/` 配下は通常作業では直接編集しない。プロジェクト固有の規約・設定は `.agents/` に記載する。
- 整備のために直接変更する場合は `ALLOW_AGENT_KIT_EDIT=1` を設定するか、理由付きの `Allow-Agent-Kit-Edit: <理由>` トレーラーをコミットに付ける（後者は設定 `guard.allowCommitTrailer` が `true` のリポジトリでのみ有効。理由は同一行に書く）。
- 設定ファイルが壊れている場合は安全側に倒して失敗する（`.agent-kit/` 無関係の変更も通らない）ため、先に設定を修復すること。
