# RTK 共通ルール

- 出力は対象を絞り、対応コマンドは `rtk` で圧縮する。生出力が必要なら `rtk proxy` を使う。検証はワークスペースの `pnpm` コマンドを使う。

## 例外・調査時

- JSON の解析、レビュー用の差分全文、圧縮で省かれたエラーには `rtk proxy` を使う。対象パスや取得項目を絞り、テストの終了コードを保持する。
- Biome は `pnpm check` や `pnpm --filter frontend lint` で実行する。pytest・mypy・Vitest は `pnpm test:backend`、`pnpm -C backend exec ...`、`pnpm test:frontend` を使う。
- Windows での検索は `rg` や `git grep` を使う。PR・CI は利用可能な専用ツールで、必要な結果だけを取得する。

## 効果の計測時

`rtk gain --project` で出力削減量、`rtk gain --history` で実行履歴を確認する。利用率は同じ期間のシェル実行を「圧縮」「proxy」「RTK 経由なし」に分けて数える。専用ツールの呼び出しは集計から外す。
