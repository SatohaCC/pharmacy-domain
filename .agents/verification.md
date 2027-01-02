# このリポジトリの検証手順

変更の影響を観測できる最小の検証から始める。回帰テストを追加する場合は、可能なら修正前に元の症状に対応するアサーションが失敗することを確かめる。検証の入口はルートの `package.json` と [README](../README.md) を参照する。

通常の実行時は [RTK 共通ルール](rules/rtk-rules.md) に従い、静的検査・型・Lint は `rtk err <コマンド>`、テストは `rtk test <コマンド>` で出力を圧縮する（失敗詳細が必要な場合のみ対象を絞って `rtk proxy <コマンド>` を使う）。

| 確認する契約 | 既存の入口 |
| --- | --- |
| 静的検査一式（依存・パス・lint・型・境界・OpenAPI 型） | `pnpm check` |
| FastAPI の HTTP 応答 | `pnpm test:backend`。絞る場合は `pnpm -C backend exec python -B -m pytest` に対象テストを渡す。 |
| 重要不変条件の形式検証（Z3） | `pnpm -C backend exec python -B -m pytest tests/domain/test_formal_invariants_z3.py`。基準は [形式検証運用方針](references/formal-verification.md)。 |
| React コンポーネントの操作と表示 | `pnpm test:frontend`。ブラウザ固有の動作や StyleX の実描画が対象なら `pnpm test:storybook` を使う。 |
| ブラウザから API までの接続（E2E） | `pnpm test:e2e`。サンプル画面を確認する場合は `pnpm test:e2e health.spec.ts`、対象 spec を絞って反復する場合は `pnpm test:e2e health.spec.ts --workers=1 --repeat-each=3`。 |
| 重要ドメインのミューテーション検証 | `pnpm test:mutation -- --target <backend相対パス> --tests <テストパス>`。 |
| 開発スクリプトの動作 | `pnpm test:scripts`。 |

検査・フック・開発・文書保守スクリプトと対応するテストは用途に応じて `scripts/backend/`、`scripts/frontend/`、`scripts/shared/`、`scripts/docs/` に置く。配置一覧は [scripts カタログ](references/scripts-catalog.md) を参照する。

## CI の変更パス別テスト選択

PR では `scripts/shared/select-ci-jobs.mts` が変更パスから実行するテストを選びます（対応表 `SCRIPT_CI_IMPACT_TABLE`）。影響を限定できる Script のみの変更では `pnpm test:scripts` のみを実行し、文書のみの変更では重いジョブを省略して `Check` ジョブは `pnpm check:light` を実行します（`run_heavy=false`。`.agents/skills/*/SKILL.md` や `docs/*.md` の単独変更も `light` になります）。分類できないパス・差分取得失敗・空差分・非 PR では全体を実行します。判定は `node --test scripts/shared/select-ci-jobs.test.mts` で確認できます。新しい非テストスクリプトを追加したときは対応表への登録が必要です（未登録の `scripts/` 配下ファイルと束の未知 Script は全体実行にフォールバックします）。PR の E2E は `pnpm test:e2e:smoke`（`health.spec.ts` の実疎通）を代表とし、全量の `pnpm test:e2e` は `main` push・手動実行で確認します。局所修正の**反復中**は対象テスト・`pnpm check:changed` を利用できますが、**文書のみを含むすべての push 前**は `pnpm check` の成功確認が必須です（`pnpm check:changed`・`pnpm check:light`・CI は代替にしません。同一内容の再利用条件と CI の `full` / `light` の区別は [project-context.md](project-context.md#push-前の全量検査と-ci-の区別) を正本とします）。短縮の計測は文書のみ・フロントのみ・バックエンドのみの代表 PR で CI 経過時間と `check` 対 `check:changed` を比べ、条件（ブランチ・キャッシュ状態・回数）を記録します。

> [!NOTE]
> バックエンドの単発コマンド実行（`pytest` / `ruff` / `mypy` 等）では `uv run` を使わず、`pnpm -C backend exec ...` を使うこと（`uv run` は `backend/uv.lock` を意図せず書き換える場合がある）。

## Skill の判断を比較する

Skill の選択、停止や委譲の判断を確認するときは、[固定8題の評価手順](references/skill-evaluation/README.md) に従い手動で実行する。評価対象には入力だけを渡し、回答を得てから採点する。

## ブラウザから API までの確認（Playwright / Storybook）

1. 設定、ポート、レポートの場所は [README](../README.md) と [Playwright 設定](../frontend/playwright.config.ts) を確認する。
2. E2E は Playwright が必要なサーバー（Next.js と FastAPI）を起動する。ローカルの 13000 / 18000 番ポートに起動済みのサーバーがある場合は、対象リポジトリのものか確認する。別のインスタンスなら再利用を避ける。
3. [サンプル画面の E2E](../frontend/e2e/health.spec.ts) には、`/` を開き「状態を更新」を押したときに `/api/health` の成功応答と `ok (template-backend)` を確認する実バックエンド疎通と、`page.route` で失敗・不正応答を作るブラウザ統合テストがある。障害と復帰を模擬するケースは、実 API の結合確認と区別して報告し、新しいケースの位置や命名を決める際も実際に通した境界で説明する。
4. 別の画面を手動で確認する場合は `pnpm dev` で立ち上げ、変更した実際の利用者経路を操作する。ブラウザで発生する症状は画面で再現し、通信の結果と画面の表示を確かめる。保存を伴う変更では保存結果も確認する。手動で立ち上げたサーバーは、自分のセッションで起動したものを終了する。

## 検証時の既知の注意点

- **認証付き API の 401 ユニットテスト**: `authApiRequest` は 401 応答時に `POST /api/auth/refresh` を 1 回試行する。ログアウト後や認証失効（`isAuthError`）の経路を `fetch` モックで検証する場合は、`/api/auth/refresh` にも 401 応答をモックし、フォールバック応答による `INVALID_RESPONSE` 化を防ぐ。
- **E2E での事前セットアップ後の UI ログイン**: `page.request.post("/api/auth/login", ...)` でシード用セッションを作った後にブラウザ UI の `/login`（または `/vendor/login`）から別ユーザーでログインする場合は、事前に `page.request.post("/api/auth/logout", ...)` でブラウザコンテキストの Cookie をクリアする。
- **ブランチ切替後の `next typegen` エラー**: 存在しないルートを `frontend/.next/dev/types/validator.ts` が参照して `tsc --noEmit` が失敗する場合は、`frontend/.next` を削除してから `pnpm check` を再実行する。
- **バックエンド並列テスト（`pytest-xdist`）の隔離**: 各テストは共有 DB やプロセス外状態を持たず `tmp_path` 配下の独立 SQLite DB（`prepare_head_sqlite_db`）を使う。ハッシュ計算の本番強度自体を検証するテストに限り `@pytest.mark.real_scrypt` を付与する。
- **PostgreSQL 統合テストの直列実行と実行先**: `tests/integration/test_postgres_integration.py` は `DROP SCHEMA public CASCADE` を伴うためローカル開発用 Postgres コンテナへは向けず、CI サービスコンテナや使い捨て DB 上で `-n 0`（`pytest -n 0`）を指定して直列実行する。
- **既存画面変更時の E2E ロケータ影響確認**: 既存画面の見出し・`<form>` のアクセシブル名・テキスト要素の分割/統合・日付入力欄の有無などを変更した場合は、push 前に `git grep` で `frontend/e2e/` 全体の該当箇所を網羅確認し、同一 spec 内の複数フロー（登録・更新・再読込等）を含めて漏れなく追従させる。
- **フロントエンド単体テストでの `TextField` / `Dialog` 操作**: `@ui-sdk/react/input` ベースの制御入力（日付入力等）は `fireEvent.change` では値が反映されない場合があるため、`user.clear()` + `user.type()` を用いる。`Dialog` 内のフォームやエラー表示を検証する際は、`screen.getByRole("dialog", { name: ... })` を取得して `within(dialog)` 内で検索する。

## Git フックの接続確認

`pnpm check:hooks` で各イベントの起動経路を確認する。既存設定との共存と復旧は [Git フックの手順](../README.md#git-フックの診断共存復旧) を参照する。拒否動作・標準入力の中継・別 worktree での実行は `pnpm test:scripts` が一時リポジトリで検証する。

## 検査器の失敗時に確認する箇所

[scripts カタログ](references/scripts-catalog.md)に各ファイルの入口と呼び出し元を記載している。

| 検査器 | コマンド | 対象と失敗時の確認箇所 |
| --- | --- | --- |
| check-layers（変更一式） | `pnpm check:changed` | 変更ファイルに対する読み取り専用の検査（型検査・変更領域に応じたテスト・docs整合・変更ファイルへの整形/lint検査）。自動修正はせず、ソース内容とGit indexを変更しない。整形違反があれば対象ファイルと原因を示して非ゼロで失敗するので、直すときは `pnpm format` を明示的に実行する。`typecheck`・`test:scripts`・`test:frontend`・`test:backend` が成功したときは worktree の Git 管理ディレクトリ（`pharmacy-check-cache.json`、秘密値や生出力は非保存）に内容・依存・設定・実行環境の SHA-256 のみを記録し、同一内容・同一条件の `pre-push` で再利用する（不一致・部分ステージ・未追跡・別 worktree・別 push 対象・差分不明・破損・前回失敗では必ず再実行する）。 |
| check-dependencies | `pnpm check:deps` | 依存関係の検査。出力されたパッケージやモジュールを依存宣言・import と照合する。 |
| check-local-paths | `pnpm check:paths` | 環境固有のパス。出力されたファイルと行を開き、リポジトリを基準とした参照に直せるか確認する。 |
| check-skills（CI 対象外・エージェント実行） | `node .agents/scripts/check-skills.mts && node .agents/scripts/sync-skill-references.mts --check` | **`.agents/skills/` または `.agents/scripts/` を変更する PR では提出前にエージェントが必ず実行し、結果を PR 本文の検証証拠に記録する。** Skill の frontmatter（欠落・不正・`name` とディレクトリの不一致・重複・空の `description`）、相対リンクと見出しアンカーの切れ、`scripts/` 参照の欠落、未定義の `pnpm` スクリプト参照、共有リファレンス一致、Skill 間クロスリンク・逆依存禁止を検査する。入口（`AGENTS.md`）から辿れない Skill は警告のみ。 |
| check-store-domain-layout | `pnpm lint:backend` | 薬局の店舗ドメインの配置。出力されたパスを対象レイヤーの構成と照合する。 |
| check_backend_dead_code | `pnpm lint:backend` | バックエンドの未使用コード。出力された定義と参照元を確認する。 |
| check-test-assertions | `pnpm check:test-assertions` | バックエンドテストのアサーション。出力されたテストを開き、期待する動作を検証している箇所を確認する。 |
| check-source-boundaries | `pnpm check:frontend-boundaries` | フロントエンドのソース境界。出力された import 元と参照先を確認する。 |

依存方向の検査は `pnpm check:changed` ではなく `pnpm check` が入口である。Backend は `pnpm lint:backend`（import-linterを含む）、Frontend は `pnpm check:frontend-boundaries` で検査する。

API 契約を変更したら `pnpm gen:api-types` で型を再生成する。生成済みの型の鮮度だけを確認するときは `pnpm check:api-types` を実行する。差分が報告されたら生成コマンドを実行し、変更した API と型の差分を照合する。
