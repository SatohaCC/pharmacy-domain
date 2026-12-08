---
trigger: always_on
description: "git・gh コマンド実行時に rtk で出力トークンを圧縮するルール（biome・pytest・ls・grep 等への誤用を防止）。"
---

# RTK（Rust Token Killer）利用ルール

シェルコマンドの出力トークンを削減するため、**対応済みの安全なコマンドに限定して** `rtk` プレフィックスを使用する。

## `rtk` を使うコマンド（推奨）

- **`git`**: `rtk git status`, `rtk git log`, `rtk git add`, `rtk git commit`, `rtk git push`, `rtk git diff --stat`
- **`gh`**: `rtk gh pr list`, `rtk gh issue list`, `rtk gh pr view`, `rtk gh pr checks <番号>`

※ コードレビューで差分の全文を省略なく読む場合、`gh pr checks <番号> --watch` のような継続監視、または JSON/生出力を厳密にパースする場合は、素の `git` / `gh`（または `rtk proxy <cmd>`）を実行してよい。

## `rtk` を使わないコマンド（禁止）

以下のコマンドに `rtk` を付けると Windows PowerShell や本モノレポ構成で誤動作・環境不一致を起こすため、**素のプロジェクト標準コマンドまたは専用ツールを使うこと**。

- **`biome` / `rtk lint`**: `rtk` は Biome 非対応（`rtk lint` は ESLint 前提かつ第 1 引数をバイナリ名として解釈するため破綻する）。必ず `pnpm check` または `pnpm --filter frontend lint` / `pnpm --filter frontend exec biome ...` をそのまま実行する。
- **`pytest` / `mypy` / `vitest`**: ルートから `rtk pytest` や `rtk vitest` を直接呼ぶと `backend/.venv`（Python 3.14）や `frontend/` の依存解決を通らず失敗する。必ず `pnpm test:backend` / `pnpm -C backend exec ...` / `pnpm test:frontend` を実行する。
- **`ls` / `grep` / `find` / `read`**: Windows PATH に UNIX バイナリが存在せず起動失敗するため、`rtk ls` / `rtk grep` / `rtk find` は使わず、エージェントのファイル読取・検索ツールまたは `git grep` を使う。
