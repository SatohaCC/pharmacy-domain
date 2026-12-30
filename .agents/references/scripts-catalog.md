# scripts カタログ

`scripts/` 配下にある非テストファイルを記載する。テストファイル（`*.test.mts`）は `pnpm test:scripts` で自動実行されるため、本表では省略する。検査器や補助ファイルを追加・移動・削除するときは対応する行も更新する（`scripts/shared/scripts-catalog.test.mts` で 1 対 1 一致を検証する）。コマンドはリポジトリルートから実行する。OKF 文書生成・検査設定は `.agents/config/okf.config.json` / `.agents/config/okf-migration-targets.json`、手順は [docs-maintenance](../skills/docs-maintenance/SKILL.md) にある。

`scripts/backend/` には Python・バックエンドの検査、開発、E2E 起動用のスクリプトを置く。`scripts/frontend/` にはフロントエンドの境界検査と、フロントエンドで使う API 型の生成を置く。`scripts/shared/` にはレーン横断の検査、ファイル整形、Git フック、共通ヘルパーを置く。

## 開発・検査・フック スクリプト

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [biome.json](../../scripts/biome.json) | `pnpm lint:scripts / pnpm format:scripts` | CI、手動、Git フック | [参照](../verification.md) |
| [check-application-import-contracts.py](../../scripts/backend/check-application-import-contracts.py) | `pnpm lint:backend` | CI、手動（`scripts/backend/lint-backend.mts` 経由） | [参照](../verification.md) |
| [check-backend-dead-code.py](../../scripts/backend/check-backend-dead-code.py) | `pnpm lint:backend` | CI、手動（設定: `.agents/config/dead-code.config.json`） | [参照](../verification.md) |
| [check-dependencies.mts](../../scripts/shared/check-dependencies.mts) | `pnpm check:deps` | CI、手動（設定: `.agents/config/dependencies.config.json`） | [参照](../verification.md) |
| [check-glossary-sync.py](../../scripts/backend/check-glossary-sync.py) | `pnpm check:docs-glossary` | CI、手動、バックエンドテスト | [参照](../../docs/INDEX.md) |
| [check-layers.mts](../../scripts/shared/check-layers.mts) | `pnpm check:changed` | 手動、Git フック | [参照](../verification.md) |
| [check-local-paths.mts](../../scripts/shared/check-local-paths.mts) | `pnpm check:paths` | CI、手動、Git フック | [参照](../verification.md) |
| [check-skills.mts](../../scripts/shared/check-skills.mts) | `pnpm check:skills` | CI（`pnpm check` 経由）、手動 | [参照](../verification.md) |
| [check-source-boundaries.mts](../../scripts/frontend/check-source-boundaries.mts) | `pnpm check:frontend-boundaries` | CI、手動（設定: `.agents/config/boundaries.config.json`） | [参照](../verification.md) |
| [check-store-domain-layout.mts](../../scripts/backend/check-store-domain-layout.mts) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [check-test-assertions.py](../../scripts/backend/check-test-assertions.py) | `pnpm lint:backend / pnpm check:test-assertions` | CI、手動、Git フック（設定: `.agents/config/assertions.config.json`） | [参照](../verification.md) |
| [e2e-db.mts](../../scripts/backend/e2e-db.mts) | `pnpm test:e2e` | Playwright のバックエンド起動 | [参照](../verification.md) |
| [format-backend.mts](../../scripts/backend/format-backend.mts) | `pnpm format:backend` | 手動 | [参照](../verification.md) |
| [format-file.mts](../../scripts/shared/format-file.mts) | `pnpm format:file:frontend / pnpm format:file:backend` | 手動 | [参照](../verification.md) |
| [generate-api-types.mts](../../scripts/frontend/generate-api-types.mts) | `pnpm gen:api-types / pnpm check:api-types` | CI、手動 | [参照](../verification.md) |
| [install-git-hooks.mts](../../scripts/shared/install-git-hooks.mts) | `pnpm prepare / pnpm hooks:install / pnpm check:hooks / pnpm hooks:coexist / pnpm hooks:restore` | 依存関係のセットアップ、手動 | [参照](../verification.md) |
| [lint-backend.mts](../../scripts/backend/lint-backend.mts) | `pnpm lint:backend` | CI、手動 | [参照](../verification.md) |
| [mask-code.mts](../../scripts/shared/mask-code.mts) | `pnpm check:docs` | `docs-okf/check-usecase-e2e-coverage.mts` から import | [参照](../verification.md) |
| [run-backend-mutation.py](../../scripts/backend/run-backend-mutation.py) | `pnpm test:mutation` | 手動 | [参照](../verification.md) |
| [run-dev-backend.mts](../../scripts/backend/run-dev-backend.mts) | `pnpm dev:backend / pnpm db:migrate / pnpm db:bootstrap-admin` | 手動 | [参照](../verification.md) |
| [run-git-hook.mts](../../scripts/shared/run-git-hook.mts) | Git フック（自動設定または `pnpm hooks:coexist`） | `pre-commit`、`commit-msg`、`pre-push` | [参照](../project-context.md) |
| [select-ci-jobs.mts](../../scripts/shared/select-ci-jobs.mts) | —（CI の `changes` ジョブから実行） | `.github/workflows/ci.yml`（`changes` ジョブ） | [参照](../verification.md) |
| [start-e2e-backend.mts](../../scripts/backend/start-e2e-backend.mts) | `pnpm test:e2e` | Playwright の webServer | [参照](../verification.md) |
| [tool-runner.mts](../../scripts/shared/tool-runner.mts) | —（内部共通ヘルパー） | `check-layers.mts` / `format-backend.mts` / `format-file.mts` / `generate-api-types.mts` / `lint-backend.mts` / `run-dev-backend.mts` / `start-e2e-backend.mts` / `docs-okf/check-docs.mts` | [参照](../verification.md) |
| [tsconfig.json](../../scripts/tsconfig.json) | `pnpm typecheck:scripts` | CI、手動 | [参照](../verification.md) |

## OKF 文書保守スクリプト（`scripts/docs-okf/`）

| ファイル | 入口コマンド | 呼び出し元 | 手順 |
| --- | --- | --- | --- |
| [check-docs.mts](../../scripts/docs-okf/check-docs.mts) | `pnpm check:docs` | CI、手動（7 検査を単一プロセスで実行） | [参照](../../docs/INDEX.md) |
| [check-docs-okf.mts](../../scripts/docs-okf/check-docs-okf.mts) | `pnpm check:docs-okf` | 手動（単独実行用） | [参照](../../docs/INDEX.md) |
| [check-reference-manifest.mts](../../scripts/docs-okf/check-reference-manifest.mts) | `pnpm check:reference-manifest` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [check-usecase-e2e-coverage.mts](../../scripts/docs-okf/check-usecase-e2e-coverage.mts) | `pnpm check:usecase-e2e` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [docs-okf.mts](../../scripts/docs-okf/docs-okf.mts) | `pnpm check:docs` | 再エクスポートバレル（`docs-okf/` 各スクリプトから import） | [参照](../../docs/INDEX.md) |
| [generate-docs-index.mts](../../scripts/docs-okf/generate-docs-index.mts) | `pnpm gen:docs-index / pnpm check:docs-index` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [generate-okf-migration-progress.mts](../../scripts/docs-okf/generate-okf-migration-progress.mts) | `pnpm gen:okf-migration-progress / pnpm check:okf-migration-progress` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [generate-usecase-catalog.mts](../../scripts/docs-okf/generate-usecase-catalog.mts) | `pnpm gen:usecase-catalog / pnpm check:usecase-catalog` | 手動（単独実行用）、`check-docs.mts` | [参照](../../docs/INDEX.md) |
| [okf-config.mts](../../scripts/docs-okf/okf-config.mts) | —（内部モジュール） | `docs-okf.mts` / `okf-frontmatter.mts` / `okf-index.mts` / `okf-validate.mts` | [参照](../../docs/INDEX.md) |
| [okf-frontmatter.mts](../../scripts/docs-okf/okf-frontmatter.mts) | —（内部モジュール） | `docs-okf.mts` / `okf-index.mts` / `okf-validate.mts` | [参照](../../docs/INDEX.md) |
| [okf-index.mts](../../scripts/docs-okf/okf-index.mts) | —（内部モジュール） | `docs-okf.mts` | [参照](../../docs/INDEX.md) |
| [okf-validate.mts](../../scripts/docs-okf/okf-validate.mts) | —（内部モジュール） | `docs-okf.mts` | [参照](../../docs/INDEX.md) |
