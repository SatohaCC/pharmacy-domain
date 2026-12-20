---
name: docs-maintenance
description: docs変更、OKF移行、索引・カタログ・進捗の生成、参照manifestの検査、check:docs失敗対応に使う。
---

# ドキュメント保守

リポジトリルートから実行する。仕様の正本と参照順は [docs/INDEX.md](../../../docs/INDEX.md) に従う。

| 作業 | コマンド |
| --- | --- |
| docs編集・OKF移行・検査失敗の確認 | `pnpm check:docs` |
| 索引が古い | `pnpm gen:docs-index` |
| E2Eのユースケース注記を変更した | `pnpm gen:usecase-catalog` |
| OKF移行の進捗を更新する | `pnpm gen:okf-migration-progress` |
| 参照資料を追加・改版した | `docs/reference/manifest.yaml` を直接編集し、`pnpm check:reference-manifest` |
| 用語集とドメイン型のずれを調べる | `pnpm check:docs-glossary` |
| 作業の仕上げ | `pnpm check` |

生成物は手編集せず、入力を更新して対応するコマンドで再生成する。ただし `docs/reference/manifest.yaml` は正本であるため直接編集し、`pnpm check:reference-manifest` で検証する。check系は出力を書き換えない。鮮度検査は文書本文の陳腐化を検出しないため、仕様の参照先や実装との照合も行う。

このスキル専用の生成・検査コードとテストは [scripts/](scripts/) にある。E2E注記検査で使う [mask-code.mts](../../../scripts/mask-code.mts) はAC検査と共有する。用語集検査の [check-glossary-sync.py](../../../scripts/check-glossary-sync.py) はバックエンドのテストからも参照する。
