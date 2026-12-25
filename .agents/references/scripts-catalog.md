# scripts カタログ

ルートの `scripts/` および `scripts/docs-okf/` にあるファイルを記載する。検査器や補助ファイルを追加・移動・削除するときは対応する行も更新する。コマンドはリポジトリルートから実行する。OKF 文書生成・検査設定は `.agents/config/okf.config.json` / `.agents/config/okf-migration-targets.json`、手順は [docs-maintenance](../skills/docs-maintenance/SKILL.md) にある。

## 開発・検査・フック スクリプト（`scripts/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [check-backend-dead-code.py](../../scripts/check-backend-dead-code.py) | `pnpm lint:backend` | CI、手動（設定: `.agents/config/dead-code.config.json`） | [参照](../verification.md) |
| [check-dependencies.mts](../../scripts/check-dependencies.mts) | `pnpm check:deps` | CI、手動（設定: `.agents/config/dependencies.config.json`） | [参照](../verification.md) |
| [check-dependencies.test.mts](../../scripts/check-dependencies.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-edited-file.mts](../../scripts/check-edited-file.mts) | `node scripts/check-edited-file.mts` | エージェントフック（[.agents/hooks.json](../hooks.json)） | [参照](../verification.md) |
| [check-edited-file.test.mts](../../scripts/check-edited-file.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-glossary-sync.py](../../scripts/check-glossary-sync.py) | `pnpm check:docs-glossary` | CI、手動、バックエンドテスト | [参照](../../docs/INDEX.md) |
| [check-layers.mts](../../scripts/check-layers.mts) | `pnpm check:changed` | 手動、Git フック | [参照](../verification.md) |
| [check-layers.test.mts](../../scripts/check-layers.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-local-paths.mts](../../scripts/check-local-paths.mts) | `pnpm check:paths` | CI、手動、Git フック | [参照](../verification.md) |
| [check-local-paths.test.mts](../../scripts/check-local-paths.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-source-boundaries.mts](../../scripts/check-source-boundaries.mts) | `pnpm check:frontend-boundaries` | CI、手動（設定: `.agents/config/boundaries.config.json`） | [参照](../verification.md) |
| [check-source-boundaries.test.mts](../../scripts/check-source-boundaries.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-store-domain-layout.mts](../../scripts/check-store-domain-layout.mts) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [check-test-assertions.py](../../scripts/check-test-assertions.py) | `pnpm lint:backend / pnpm check:test-assertions` | CI、手動、Git フック（設定: `.agents/config/assertions.config.json`） | [参照](../verification.md) |
| [e2e-db.mts](../../scripts/e2e-db.mts) | `pnpm test:e2e` | Playwright のバックエンド起動 | [参照](../verification.md) |
| [e2e-db.test.mts](../../scripts/e2e-db.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [format-backend.mts](../../scripts/format-backend.mts) | `pnpm format:backend` | 手動 | [参照](../verification.md) |
| [format-commands.test.mts](../../scripts/format-commands.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [format-file.mts](../../scripts/format-file.mts) | `pnpm format:file:frontend / pnpm format:file:backend` | 手動 | [参照](../verification.md) |
| [generate-api-types.mts](../../scripts/generate-api-types.mts) | `pnpm gen:api-types / pnpm check:api-types` | CI、手動 | [参照](../verification.md) |
| [generate-api-types.test.mts](../../scripts/generate-api-types.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [git-hooks.test.mts](../../scripts/git-hooks.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [install-git-hooks.mts](../../scripts/install-git-hooks.mts) | `pnpm prepare / pnpm hooks:install` | 依存関係のセットアップ、手動 | [参照](../verification.md) |
| [mask-code.mts](../../scripts/mask-code.mts) | `pnpm check:docs` | `docs-okf/check-usecase-e2e-coverage.mts` から import | [参照](../verification.md) |
| [run-backend-mutation.py](../../scripts/run-backend-mutation.py) | `pnpm test:mutation` | 手動 | [参照](../verification.md) |
| [run-dev-backend.mts](../../scripts/run-dev-backend.mts) | `pnpm dev:backend / pnpm db:migrate / pnpm db:bootstrap-admin` | 手動 | [参照](../verification.md) |
| [run-dev-backend.test.mts](../../scripts/run-dev-backend.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [run-git-hook.mts](../../scripts/run-git-hook.mts) | Git フック（`pnpm hooks:install` で設置） | `pre-commit`、`commit-msg`、`pre-push` | [参照](../project-context.md) |
| [start-e2e-backend.mts](../../scripts/start-e2e-backend.mts) | `pnpm test:e2e` | Playwright の webServer | [参照](../verification.md) |
| [tenant-access-pilot-fixtures.json](../../scripts/tenant-access-pilot-fixtures.json) | `pnpm trial:tenant-access-pilot` | 手動の試行コマンドが読む入力 | [参照](../verification.md) |
| [tenant-access-pilot-trial.mts](../../scripts/tenant-access-pilot-trial.mts) | `pnpm trial:tenant-access-pilot` | 手動 | [参照](../verification.md) |
| [tenant-access-pilot-trial.test.mts](../../scripts/tenant-access-pilot-trial.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [tool-runner.mts](../../scripts/tool-runner.mts) | —（内部共通ヘルパー） | `check-layers.mts` / `format-backend.mts` / `format-file.mts` / `run-dev-backend.mts` / `start-e2e-backend.mts` | [参照](../verification.md) |
| [tsconfig.json](../../scripts/tsconfig.json) | `pnpm typecheck:scripts` | CI、手動 | [参照](../verification.md) |

## OKF 文書保守スクリプト（`scripts/docs-okf/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [check-docs-okf.mts](../../scripts/docs-okf/check-docs-okf.mts) | `pnpm check:docs-okf` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [check-docs-okf.test.mts](../../scripts/docs-okf/check-docs-okf.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-reference-manifest.mts](../../scripts/docs-okf/check-reference-manifest.mts) | `pnpm check:reference-manifest` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [check-reference-manifest.test.mts](../../scripts/docs-okf/check-reference-manifest.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [check-usecase-e2e-coverage.mts](../../scripts/docs-okf/check-usecase-e2e-coverage.mts) | `pnpm check:usecase-e2e` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [check-usecase-e2e-coverage.test.mts](../../scripts/docs-okf/check-usecase-e2e-coverage.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [docs-okf.mts](../../scripts/docs-okf/docs-okf.mts) | `pnpm check:docs` | `docs-okf/` 各スクリプトから import | [参照](../../docs/INDEX.md) |
| [generate-docs-index.mts](../../scripts/docs-okf/generate-docs-index.mts) | `pnpm gen:docs-index / pnpm check:docs-index` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [generate-docs-index.test.mts](../../scripts/docs-okf/generate-docs-index.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [generate-okf-migration-progress.mts](../../scripts/docs-okf/generate-okf-migration-progress.mts) | `pnpm gen:okf-migration-progress / pnpm check:okf-migration-progress` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [generate-okf-migration-progress.test.mts](../../scripts/docs-okf/generate-okf-migration-progress.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [generate-usecase-catalog.mts](../../scripts/docs-okf/generate-usecase-catalog.mts) | `pnpm gen:usecase-catalog / pnpm check:usecase-catalog` | CI、手動、`check:docs` | [参照](../../docs/INDEX.md) |
| [generate-usecase-catalog.test.mts](../../scripts/docs-okf/generate-usecase-catalog.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
| [okf-config.test.mts](../../scripts/docs-okf/okf-config.test.mts) | `pnpm test:scripts` | CI、手動 | [参照](../verification.md) |
