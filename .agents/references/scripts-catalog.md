# scripts カタログ

`scripts/` 配下にある非テストファイルを記載する。テストファイル（`*.test.mts`）は `pnpm test:scripts` で自動実行されるため、本表では省略する。検査器や補助ファイルを追加・移動・削除するときは対応する行も更新する（`scripts/shared/scripts-catalog.test.mts` で 1 対 1 一致を検証する）。コマンドはリポジトリルートから実行する。OKF 文書生成・検査設定は `.agents/project/config/okf.config.json` / `.agents/project/config/okf-migration-targets.json`、手順は [docs-maintenance](../skills/docs-maintenance/SKILL.md) にある。

`scripts/backend/` には Python・バックエンドの検査、開発、E2E 起動用のスクリプトを置く。`scripts/frontend/` にはフロントエンドの境界検査と、フロントエンドで使う API 型の生成を置く。`scripts/shared/` にはレーン横断の検査、ファイル整形、Git フック、共通ヘルパーを置く。`scripts/config/` にはスクリプト用の共有設定 JSON を置く。

## 開発・検査・フック スクリプト

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [biome.json](../../scripts/biome.json) | `pnpm lint:scripts / pnpm format:scripts` | CI、手動、Git フック | [参照](../verification.md) |
| [check_backend_dead_code.py](../../scripts/backend/check_backend_dead_code.py) | `pnpm lint:backend` | CI、手動（設定: `scripts/config/dead-code.config.json`） | [参照](../verification.md) |
| [check-source-boundaries.mts](../../scripts/frontend/check-source-boundaries.mts) | `pnpm check:frontend-boundaries` | CI、手動（設定: `scripts/config/boundaries.config.json`） | [参照](../verification.md) |
| [check-dependencies.mts](../../scripts/shared/check-dependencies.mts) | `pnpm check:deps` | CI、手動（設定: `scripts/config/dependencies.config.json`） | [参照](../verification.md) |
| [check-layers.mts](../../scripts/shared/check-layers.mts) | `pnpm check:changed` | 手動、Git フック | [参照](../verification.md) |
| [check-local-paths.mts](../../scripts/shared/check-local-paths.mts) | `pnpm check:paths` | CI、手動、Git フック | [参照](../verification.md) |
| [check-skills.mts](../../scripts/shared/check-skills.mts) | `pnpm check:skills` | CI（`pnpm check` 経由）、手動 | [参照](../verification.md) |
| [check-store-domain-layout.mts](../../scripts/backend/check-store-domain-layout.mts) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [check_application_import_contracts.py](../../scripts/backend/check_application_import_contracts.py) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [check_glossary_sync.py](../../scripts/backend/check_glossary_sync.py) | `pnpm check:docs-glossary` | CI、手動、バックエンドテスト | [参照](../../docs/INDEX.md) |
| [check_test_assertions.py](../../scripts/backend/check_test_assertions.py) | `pnpm lint:backend / pnpm check:test-assertions` | CI、手動、Git フック | [参照](../verification.md) |
| [e2e-db.mts](../../scripts/backend/e2e-db.mts) | `pnpm test:e2e` | Playwright のバックエンド起動 | [参照](../verification.md) |
| [format-backend.mts](../../scripts/backend/format-backend.mts) | `pnpm format:backend` | 手動 | [参照](../verification.md) |
| [format-file.mts](../../scripts/shared/format-file.mts) | `pnpm format:file:frontend / pnpm format:file:backend` | 手動 | [参照](../verification.md) |
| [generate-api-types.mts](../../scripts/frontend/generate-api-types.mts) | `pnpm gen:api-types / pnpm check:api-types` | CI、手動 | [参照](../verification.md) |
| [install-git-hooks.mts](../../scripts/shared/install-git-hooks.mts) | `pnpm prepare / pnpm hooks:install / pnpm check:hooks / pnpm hooks:coexist / pnpm hooks:restore` | 依存関係のセットアップ、手動 | [参照](../verification.md) |
| [lint-backend.mts](../../scripts/backend/lint-backend.mts) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [mask-code.mts](../../scripts/shared/mask-code.mts) | `pnpm check:docs` | `scripts/docs/check-usecase-e2e-coverage.mts` から import | [参照](../verification.md) |
| [run_backend_mutation.py](../../scripts/backend/run_backend_mutation.py) | `pnpm test:mutation` | 手動 | [参照](../verification.md) |
| [run-dev-backend.mts](../../scripts/backend/run-dev-backend.mts) | `pnpm dev:backend / pnpm db:migrate / pnpm db:bootstrap-admin` | 手動 | [参照](../verification.md) |
| [run-git-hook.mts](../../scripts/shared/run-git-hook.mts) | Git フック（自動設定または `pnpm hooks:coexist`） | `pre-commit`、`commit-msg`、`pre-push` | [参照](../project-context.md) |
| [select-ci-jobs.mts](../../scripts/shared/select-ci-jobs.mts) | —（CI の `changes` ジョブから実行） | `.github/workflows/ci.yml`（`changes` ジョブ） | [参照](../verification.md) |
| [sync-skill-references.mts](../../scripts/shared/sync-skill-references.mts) | `pnpm sync:skills` | 手動・Skill 更新時 | 共通規則正本を各 Skill `references/` へ冪等同期 |
| [start-e2e-backend.mts](../../scripts/backend/start-e2e-backend.mts) | `pnpm test:e2e` | Playwright の webServer | [参照](../verification.md) |
| [tool-runner.mts](../../scripts/shared/tool-runner.mts) | —（内部共通ヘルパー） | `check-layers.mts` / `format-backend.mts` / `format-file.mts` / `generate-api-types.mts` / `lint-backend.mts` / `run-dev-backend.mts` / `start-e2e-backend.mts` / `scripts/docs/check-docs.mts` | [参照](../verification.md) |
| [tsconfig.json](../../scripts/tsconfig.json) | `pnpm typecheck:scripts` | CI、手動 | [参照](../verification.md) |

## 共有設定（`scripts/config/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [boundaries.config.json](../../scripts/config/boundaries.config.json) | `pnpm check:frontend-boundaries` | フロント境界検査の設定 | [参照](../verification.md) |
| [assertions.config.json](../../scripts/config/assertions.config.json) | `pnpm lint:backend / pnpm check:test-assertions` | 弱いアサーション検査の設定 | [参照](../verification.md) |
| [dead-code.config.json](../../scripts/config/dead-code.config.json) | `pnpm lint:backend` | 未使用コード検査の設定 | [参照](../verification.md) |
| [dependencies.config.json](../../scripts/config/dependencies.config.json) | `pnpm check:deps` | 依存検査の設定 | [参照](../verification.md) |

## ワークフロー支援スクリプト（`scripts/workflow/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [check-readiness.mts](../../scripts/workflow/check-readiness.mts) | —（`node scripts/workflow/check-readiness.mts`） | 手動、`issue-refinement`・`github-issue-workflow`・`issue-router` の ready 前検査 | [参照](../skills/issue-refinement/SKILL.md#ready-遷移前の機械検査読み取り専用) |
| [resolve-routing.mts](../../scripts/workflow/resolve-routing.mts) | —（`node scripts/workflow/resolve-routing.mts`） | `issue-router` のルーティング照合 | [参照](../skills/issue-router/SKILL.md) |
| [review-evidence.mts](../../scripts/workflow/review-evidence.mts) | —（`node scripts/workflow/review-evidence.mts`） | `issue-router` の最終差分判定 | [参照](../skills/issue-router/SKILL.md) |
| [review-rounds.mts](../../scripts/workflow/review-rounds.mts) | —（`node scripts/workflow/review-rounds.mts`） | `issue-router` の回数判定 | [参照](../skills/issue-router/SKILL.md) |

## OKF 文書保守スクリプト（`scripts/docs/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [check-docs.mts](../../scripts/docs/check-docs.mts) | `pnpm check:docs` | CI、手動（7 検査を単一プロセスで実行） | [参照](../../docs/INDEX.md) |
| [check-docs-okf.mts](../../scripts/docs/check-docs-okf.mts) | `pnpm check:docs-okf` | 手動（単独実行用） | [参照](../../docs/INDEX.md) |
| [check-reference-manifest.mts](../../scripts/docs/check-reference-manifest.mts) | `pnpm check:reference-manifest` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [check-usecase-e2e-coverage.mts](../../scripts/docs/check-usecase-e2e-coverage.mts) | `pnpm check:usecase-e2e` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [docs-okf.mts](../../scripts/docs/docs-okf.mts) | `pnpm check:docs` | 再エクスポートバレル（`docs/` 各スクリプトから import） | [参照](../../docs/INDEX.md) |
| [generate-docs-index.mts](../../scripts/docs/generate-docs-index.mts) | `pnpm gen:docs-index / pnpm check:docs-index` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [generate-okf-migration-progress.mts](../../scripts/docs/generate-okf-migration-progress.mts) | `pnpm gen:okf-migration-progress / pnpm check:okf-migration-progress` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [generate-usecase-catalog.mts](../../scripts/docs/generate-usecase-catalog.mts) | `pnpm gen:usecase-catalog / pnpm check:usecase-catalog` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [okf-config.mts](../../scripts/docs/okf-config.mts) | —（内部モジュール） | `docs-okf.mts` / `okf-frontmatter.mts` / `okf-index.mts` / `okf-validate.mts` | [参照](../../docs/INDEX.md) |
| [okf-frontmatter.mts](../../scripts/docs/okf-frontmatter.mts) | —（内部モジュール） | `docs-okf.mts` / `okf-index.mts` / `okf-validate.mts` | [参照](../../docs/INDEX.md) |
| [okf-index.mts](../../scripts/docs/okf-index.mts) | —（内部モジュール） | `docs-okf.mts` | [参照](../../docs/INDEX.md) |
| [okf-validate.mts](../../scripts/docs/okf-validate.mts) | —（内部モジュール） | `docs-okf.mts` | [参照](../../docs/INDEX.md) |
