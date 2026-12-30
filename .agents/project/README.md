# プロジェクト固有物（固有設定の置き場所）

汎用の束（`.agents/skills/*/SKILL.md` と同梱 Script）は、プロジェクト固有の値を
直接持たない。固有の値はここに集め、束は設定経由でのみ読む。

## 設定値（形は汎用、値は固有）

| ファイル | 使う束・検査 |
| --- | --- |
| [config/okf.config.json](config/okf.config.json) | spec-glossary-domain-sync（OKF 検査・索引・カタログ生成） |
| [config/okf-migration-targets.json](config/okf-migration-targets.json) | spec-glossary-domain-sync（移行進捗） |
| [config/boundaries.config.json](config/boundaries.config.json) | フロント境界（`check:frontend-boundaries`） |
| [config/assertions.config.json](config/assertions.config.json) | テスト保証（弱いアサーション検査） |
| [config/dependencies.config.json](config/dependencies.config.json) | harness（依存検査） |
| [config/dead-code.config.json](config/dead-code.config.json) | harness（未使用コード検査） |

## 規約と結線（固有のまま残す）

- `.agents/project-context.md`（法人＝テナント、患者情報の扱い、コメント日本語規約）
- `.agents/skills/issue-router/routing.json`（モデル選定と難易度対応）
- INV 一覧の中身（`.github/ISSUE_TEMPLATE/` のテンプレートに埋まる固有値）
- `dev-workflow` の工程構成、`issue-router` の T3 前提と worktree 命名
- `.agents/verification.md` のコマンド一覧と `pnpm check` への結線

## 中身そのものが固有のもの

- `docs/pharmacy/` 一式と `docs/reference/manifest.yaml` の登録内容
- 用語の分類結果（どの薬局用語が Entity／VO／Primitive／Identifier か）
- ドメインモデルのコード自体
