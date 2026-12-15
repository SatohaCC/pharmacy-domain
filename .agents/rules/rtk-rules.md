# RTK 共通ルール

- 出力は対象を絞り、対応コマンドは `rtk` で圧縮する。生出力が必要なら `rtk proxy` を使う。検証はワークスペースの `pnpm` コマンドを使う。

## ワークスペース検証コマンドの圧縮（`rtk err` / `rtk test`）

`rtk pnpm check` や `rtk pnpm test:*` のように `rtk pnpm` 経由でカスタムスクリプトを実行すると素通し（0% 削減）になるため、ワークスペース検証コマンドは以下のように `rtk err` / `rtk test` で包んで実行する（終了コードは保持される）。

- **静的検査・型チェック・Lint**（`pnpm check`, `pnpm lint:*`, `pnpm typecheck`, `pnpm -C backend exec ruff/mypy ...`）:
  - `rtk err pnpm check`、`rtk err pnpm --filter frontend lint` 等を使う。
- **テスト実行**（`pnpm test:backend`, `pnpm test:frontend`, `pnpm test:scripts`, `pnpm test:e2e`, `pnpm -C backend exec python -B -m pytest <対象>`）:
  - `rtk test pnpm test:backend`、`rtk test pnpm test:frontend`、`rtk test pnpm test:scripts` 等を使う。
- **注意**: Windows で空白を含む引用符付きインラインコマンド（`node -e "..."` 等）は `rtk err` / `rtk test` で引数分割が崩れる場合があるため対象外とする。

## 例外・調査時

- JSON の解析、レビュー用の差分全文、圧縮で省かれた失敗詳細の確認には対象パス・対象テストを絞って `rtk proxy` を使う（テストの終了コードを保持する）。
- Windows での検索は `rg` や `git grep` を使う。PR・CI は利用可能な専用ツールで、必要な結果だけを取得する。

## 効果の計測時

`rtk gain --project` で出力削減量、`rtk gain --history` で実行履歴を確認する。利用率は同じ期間のシェル実行を「圧縮」「proxy」「RTK 経由なし」に分けて数える。専用ツールの呼び出しは集計から外す。
