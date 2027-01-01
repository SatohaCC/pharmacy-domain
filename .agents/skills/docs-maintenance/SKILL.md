---
name: docs-maintenance
description: docs 変更、OKF 移行、索引・カタログ・進捗の生成、参照 manifest の検査、docs 整合チェック失敗対応に使う。コード実装や業務用語・型の同期のみが目的の作業には使わない。
---

# ドキュメント保守

リポジトリルートから実行する。仕様の正本と参照順は [docs/INDEX.md](../../../docs/INDEX.md) と [docs/reference/manifest.yaml](../../../docs/reference/manifest.yaml) に従う（設定: `.agents/project/config/okf.config.json` / `.agents/project/config/okf-migration-targets.json`、スクリプト所在: `scripts/docs/`・`scripts/shared/mask-code.mts`・`scripts/backend/check_glossary_sync.py`）。

| 作業 | 実行コマンド |
| --- | --- |
| docs編集・OKF移行・検査失敗の確認 | `pnpm check:docs` |
| 索引が古い | `pnpm gen:docs-index` |
| E2E のユースケース注記を変更した | `pnpm gen:usecase-catalog` |
| OKF移行の進捗を更新する | `pnpm gen:okf-migration-progress` |
| 参照資料を追加・改版した | `docs/reference/manifest.yaml` を直接編集し、`pnpm check:reference-manifest` を実行する |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集とのずれ確認 | domain-glossary-sync に従い用語集を更新し、`pnpm gen:docs-index` と `pnpm check:docs-glossary` を実行する |
| 作業の仕上げ | `pnpm check` |

## 原則

- 生成物（索引・カタログ・進捗など）は手編集せず、入力を更新して対応するコマンドで再生成する。
- 参照 manifest など正本と定められたファイルのみ直接編集し、検査コマンドで検証する。
- check 系コマンドは出力ファイルを書き換えない。
- 鮮度検査は文書本文の陳腐化を検出しないため、仕様の参照先や実装との照合も必ず行う。
