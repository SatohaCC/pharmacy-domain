---
name: docs-maintenance
description: docs変更、OKF移行、索引・カタログ・進捗の生成、参照manifestの検査、docs整合チェック失敗対応に使う。
---

# ドキュメント保守

リポジトリルートから実行する。仕様の正本と参照順は [docs/INDEX.md](../../../docs/INDEX.md) と [docs/reference/manifest.yaml](../../../docs/reference/manifest.yaml) に従う（設定: `.agents/project/config/okf.config.json` / `.agents/project/config/okf-migration-targets.json`、スクリプト所在: `.agents/skills/docs-maintenance/scripts/`・`scripts/shared/mask-code.mts`・`.agents/skills/domain-glossary-sync/scripts/check-glossary-sync.py`）。

| 作業 | 実行コマンド |
| --- | --- |
| docs編集・OKF移行・検査失敗の確認 | `pnpm check:docs` |
| 索引が古い | `pnpm gen:docs-index` |
| E2E のユースケース注記を変更した | `pnpm gen:usecase-catalog` |
| OKF移行の進捗を更新する | `pnpm gen:okf-migration-progress` |
| 参照資料を追加・改版した | `docs/reference/manifest.yaml` を直接編集し、`pnpm check:reference-manifest` を実行する |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集とのずれ確認 | [domain-glossary-sync](../domain-glossary-sync/SKILL.md) に従い用語集を更新し、`pnpm gen:docs-index` と `pnpm check:docs-glossary` を実行する |
| 作業の仕上げ | `pnpm check` |

## 原則

- 生成物（索引・カタログ・進捗など）は手編集せず、入力を更新して対応するコマンドで再生成する。
- 参照 manifest など正本と定められたファイルのみ直接編集し、検査コマンドで検証する。
- check 系コマンドは出力ファイルを書き換えない。
- 鮮度検査は文書本文の陳腐化を検出しないため、仕様の参照先や実装との照合も必ず行う。
