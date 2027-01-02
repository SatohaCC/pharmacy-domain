# プロジェクト固有物（固有設定の置き場所）

汎用の束（`.agents/skills/*/SKILL.md` と同梱 Script）は、プロジェクト固有の値を
直接持たない。固有の値はここに集め、束は設定経由でのみ読む。
CI 実行対象の検査器は #962 で `scripts/` 配下へ移設され、SKILL 側は知識・手順のみを持つ。

## 設定値（形は汎用、値は固有）

| ファイル | 使う束・検査 |
| --- | --- |
| [scripts/config/okf.config.json](../../scripts/config/okf.config.json) | spec-glossary-domain-sync（OKF 検査・索引・カタログ生成） |
| [scripts/config/okf-migration-targets.json](../../scripts/config/okf-migration-targets.json) | spec-glossary-domain-sync（移行進捗） |
| [boundaries.config.json](../../scripts/config/boundaries.config.json) | フロント境界（`check:frontend-boundaries`） |
| [scripts/config/assertions.config.json](../../scripts/config/assertions.config.json) | テスト保証（弱いアサーション検査） |
| [scripts/config/dependencies.config.json](../../scripts/config/dependencies.config.json) | harness（依存検査） |
| [scripts/config/dead-code.config.json](../../scripts/config/dead-code.config.json) | harness（未使用コード検査） |

※ `scripts/config/` のうち 3 件は #962、OKF 設定 2 件は #1065 で移設（SKILL 独立体化）。置き場所は `scripts/` だが値は固有のまま。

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

## 切り出すときに一緒に運ぶもの（AC-05）

検査器 Script は単体で完結していない。切り出して持ち出すときは次も一緒に運ぶ。

- 共通ヘルパー: `scripts/shared/tool-runner.mts`（`check-docs.mts`・`scripts/backend/check-store-domain-layout.mts` などが import）、`scripts/shared/mask-code.mts`（`check-usecase-e2e-coverage.mts` が import）。束の `package.json` の `files` には含めていない
- 設定値: 上の「設定値」表のうち束が読むもの
- 手順本文: 対応する `SKILL.md` と `references/`
