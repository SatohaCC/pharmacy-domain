# Pharmacy Domain

薬局の法人・店舗・認証を管理する Next.js + FastAPI アプリケーションです。

## 必要な環境

- Node.js 26.x
- pnpm 12.18.0（ルートの `package.json` の `packageManager` / `engines` に指定）
- Docker Compose（ローカルの PostgreSQL を起動する場合）
- Python 3.14（`backend/.python-version` に指定。pnpm の Python ワークスペース機能で環境を管理）

Corepack を利用する場合は、初回に次を実行します。Node.js 25 以降では Corepack が標準同梱されないため、未導入の場合は `npm install -g corepack` で先に導入するか、pnpm 12.18.0 本体を直接インストールしてください。

```powershell
corepack enable
corepack prepare pnpm@12.18.0 --activate
pnpm --version
```

## セットアップと起動

```powershell
pnpm install --frozen-lockfile
pnpm db:up
pnpm db:migrate
pnpm db:bootstrap-admin --email admin@example.com --name "管理者"
pnpm dev
```

開発用 DB は PostgreSQL を使用します。`pnpm db:up` は Docker Compose で開発用 DB を起動します。別の PostgreSQL を使う場合は `DATABASE_URL` を設定してください。DB のリビジョンが古いと開発サーバーは起動を中断します。`pnpm db:migrate` で更新してください。初期ベンダー管理者の発行は初回のみ必要です。メールアドレスと表示名は管理者の値に置き換え、案内に従ってパスワードを入力してください。

- Frontend ログイン: http://localhost:3000/login
- Backend ヘルスチェック: http://127.0.0.1:8000/api/health
- FastAPI API ドキュメント: http://127.0.0.1:8000/docs

開発時は Next.js が `/api/*` を Backend に転送します。転送先を変更する場合は `frontend/.env.local` に `BACKEND_URL` を設定して Frontend を再起動してください。Backend の環境変数は [設定例](.env.example) を参照してください。

DB を使う通常のテストと E2E は、開発用 PostgreSQL から独立した SQLite を使用します。

Windows の既存 checkout で `pnpm lint:scripts` が CRLF の差で失敗する場合は、`scripts` の作業中変更を先にコミットするか `git stash push -- scripts` で退避してから、クリーンな状態で次を実行してください。追跡対象の `scripts` ファイルを削除して復元することで LF で再展開されます（未追跡ファイルには触れません）。退避した変更は作業後に戻し、必要に応じて `pnpm format:scripts` で整形してください。新規 checkout では `.gitattributes` により `scripts` が LF で展開されるため、追加作業は不要です。

```powershell
git status --short scripts
git ls-files -- scripts | ForEach-Object { Remove-Item -LiteralPath $_ }
git restore --worktree -- scripts
pnpm lint:scripts
```

## 構成

- `frontend/src/app/`: App Router、レイアウト、ページ
- `frontend/src/features/`: データ取得と表示の接続（Container / custom Hook）
- `frontend/src/shared/ui/`: ヘッドレスUIを包む、Props ベースの最小部品
- `frontend/src/shared/components/`: UI部品を組み合わせる Presentational コンポーネント
- `frontend/src/shared/lib/`: OpenAPI 型付き API クライアント（Client 用 `apiRequest` / RSC 用 `serverApiRequest`）、レスポンス検証、React Query ラッパー等の外部ライブラリアダプタ
- `frontend/config/stylexVitePlugin.mts`: Storybook / Vitest 共通の StyleX 変換
- `backend/app/`: FastAPI の `presentation` / `application` / `domain` / `infrastructure`
- `.agents/`: このリポジトリの規約（`project-context.md` / `verification.md` / `rules/` / `references/`）、検査設定（`config/*.json`）、Skill 本体（`skills/`）
- `.github/workflows/ci.yml`: 静的検証、単体テスト、E2E、Storybook描画、本番ビルド
- `vercel.json`: Frontend / Backend の Services と公開ルーティング
- `scripts/`: Node.js 26 で直接実行する TypeScript（`.mts`）の開発用スクリプトとテスト。型チェック・lint は `pnpm typecheck:scripts` / `pnpm lint:scripts`

### 文書・コード間の根拠の流れ（上流 → 下流）

文書・コード・テストは、根拠となる上流文書から下流の仕様・実装・検証へ流れる構造を持ち、`pnpm check` で各境界を機械検証します。図の単矢印は生成・根拠の流れ（上流 → 下流）を示し、依存（import・`sources`・`reference:`）の向きは逆（下流 → 上流）です。双方向矢印は同期を示します。

```mermaid
flowchart TB
    REF["公的根拠資料 (docs/reference/manifest.yaml)"]

    subgraph DOCS["OKF 文書階層（矢印は上流 → 下流。sources 参照は下流 → 上流）"]
        GL0["共通用語集 (Glossary: docs/pharmacy/glossary.md)"]
        GL1["領域用語集 (Glossary: docs/pharmacy/01〜08/glossary.md)"]
        DC["領域契約 (DomainContract)"]
        DM["ドメイン仕様 (DomainModel)"]
        UC["ユースケース (UseCase: use-cases/**/*.md)"]

        GL0 --> GL1
        GL1 --> DC
        GL1 --> DM
        DC --> DM
        DM --> UC
        DC --> UC
    end

    CODE["Backend ドメイン実装 (backend/app/domain/)"]
    API["Frontend API 型 (frontend/src/shared/lib/api/schema.d.ts)"]
    E2E["業務 E2E テスト (frontend/e2e/*.spec.ts)"]

    REF -. "根拠引用 (reference:登録名 / 外部URL)" .-> GL1
    REF -. "根拠引用" .-> DC
    REF -. "根拠引用" .-> DM

    GL0 <-->|"型・分類・Concept・Enum 双方向同期"| CODE
    GL1 <-->|"型・分類・Concept・Enum 双方向同期"| CODE
    UC <-->|"安定版 UseCase ↔ E2E 網羅検証"| E2E
    CODE -->|"FastAPI OpenAPI → TS 型"| API
```

| コマンド | 対象境界 | 検査内容 |
|---|---|---|
| `pnpm check:reference-manifest` | `docs/reference/manifest.yaml` ⇄ `docs/**/*.md` | `reference:<登録名>` の引用整合、必須項目・ハッシュ一致（ローカル PDF 存在時）、Git 管理下 PDF 非混入 |
| `pnpm check:docs-okf` | OKF 文書階層 | `共通用語集 → 領域用語集 → DomainContract → DomainModel → UseCase` の上流 → 下流方向（`sources` 参照は下流 → 上流）、循環・自己参照禁止、リンク実在 |
| `pnpm check:docs-glossary` | 用語集 ⇄ `backend/app/domain/` | 公開クラス・分類・`Concept` 参照先・`Planned` 昇格・共有 Enum の双方向同期 |
| `pnpm check:usecase-e2e` / `pnpm check:usecase-catalog` | 安定版 `UseCase` ⇄ `frontend/e2e/*.spec.ts` | 実行対象 E2E テストの網羅対応と [ユースケース一覧](docs/usecase-catalog.md) の鮮度 |
| `pnpm check:api-types` | Backend OpenAPI → Frontend 型 | `frontend/src/shared/lib/api/schema.d.ts` のドリフト検出 |
| `pnpm lint:backend`（`import-linter`） | Backend 層依存 | `presentation → application（公開契約のみ）→ domain`、`infrastructure → application/domain` の依存方向（`presentation` は `domain`・`infrastructure` を直接参照しない） |
| `pnpm check:frontend-boundaries` | Frontend 層依存 | `app → features → shared/components → shared/ui`、`app/features → shared/lib` の依存方向と StyleX 配置。検査は `shared/components`・`shared/ui` からの逆向き参照禁止（`shared/components` は `shared/lib` を参照しない） |

`pnpm check:docs-okf` の方向検査は現在、共通用語集・`01-organization` 配下、および `02〜08` の各領域用語集を対象としており、02〜08 の仕様文書間の許可方向（`01 > 02 > 03 > 04 > 05 > 06 > 07 > 08`）は [領域間の依存方向設計](docs/okf-context-dependencies.md) に基づき順次編入予定です。運用ルール（仕様先行更新・用語集同期など）と詳細正本は [docs/INDEX.md](docs/INDEX.md) を参照してください。

### API 応答の実行時検証

FastAPI の Pydantic モデルを更新したら `pnpm gen:api-types` で TypeScript 型を生成します。新しい API では `@/shared/lib/api/zodResponse` の `defineOpenApiSchema` / `defineApiSchema` を使って `schema.d.ts`（または `ApiJsonResponse`）と双方向一致する Zod スキーマを定義し、パーサを `apiRequest` または `serverApiRequest` の `parse` に渡します。`parseZodResponse` が検証失敗を `ApiError` の `INVALID_RESPONSE` に変換します。実装例は [店舗 API クライアント](frontend/src/features/stores/api.ts) を参照してください。

## T3 Code から issue-router を起動する場合

親の作業場所が旧版や bare リポジトリの場合、手元の Skill だけでは新版の起動手順を発見できません。初回は次のように依頼します。依存 PR があるときは `main` を先行ブランチに置き換えます。

> #123 を issue-router で開始。委譲前に対象リポジトリで `git fetch origin +refs/heads/main:refs/remotes/origin/main` の成功を確認し、`git --no-replace-objects rev-parse --verify "refs/remotes/origin/main^{commit}"` の SHA を記録してください。`git --no-replace-objects cat-file blob <SHA>:<path>` で `.agents/skills/dev-workflow/SKILL.md`、`.agents/skills/issue-router/SKILL.md`、`.agents/project-context.md` をその SHA から読み、「委譲前の基準固定」に従ってください。取得や照合に失敗したらローカル版に戻らず停止してください。

再開時は前回の完全な SHA と base を渡し、前回の手順で現 base との照合を依頼します。版が変わっていたら、差分と完了工程への影響を確認するまで新しい委譲を保留します。

## コマンド

バージョン管理には Git を使用します。コミット手順は [dev-workflow Skill](.agents/skills/dev-workflow/SKILL.md) を参照してください。コミット前は Git フック（`pre-commit`）や `pnpm check`・必要なテストで検証します。

| コマンド | 内容 |
|---|---|
| `pnpm dev` | Frontend と Backend を同時起動 |
| `pnpm dev:frontend` / `pnpm dev:backend` | 各サーバーを単独起動 |
| `pnpm lint` | Biome、Ruff、Backend の依存方向チェック |
| `pnpm format` | Biome / Ruff による整形・修正 |
| `pnpm check` | 依存のインストール状況、ローカルパス、Biome、フロントエンドの依存方向・StyleX の配置、TypeScript、mypy、Ruff、Backend の依存方向・整形、OpenAPI 生成型を検査 |
| `pnpm check:deps` | ルートと `frontend` の JavaScript 直接依存に未インストールのものがないか検査 |
| `pnpm check:frontend-boundaries` | 相対パスとエイリアスの依存先、StyleX 定義のファイル配置と参照パスを検査 |
| `pnpm check:paths` | Git対象のファイルとリンクにローカルの絶対パスがないか検査 |
| `pnpm test` | 検査スクリプトのテスト、Frontend の Vitest、Backend の pytest |
| `pnpm test:frontend` / `pnpm test:backend` | 各単体テストを個別実行 |
| `pnpm test:e2e` | 開発サーバーを起動し、Chromium から FastAPI まで検証 |
| `pnpm build` | Next.js の本番ビルド |
| `pnpm storybook` | Storybook を http://localhost:6006 で起動 |
| `pnpm build-storybook` | Storybook の静的ビルド |
| `pnpm test:storybook` | 静的ビルド後、全ストーリーの描画と StyleX の適用を Chromium で検証 |
| `pnpm gen:api-types` | FastAPI の OpenAPI スキーマから Frontend 用 TypeScript 型を生成 |
| `pnpm check:api-types` | OpenAPI 生成型に差分（ドリフト）がないか検査 |
| `pnpm otel:up` / `pnpm otel:down` | OpenTelemetry Collector と Jaeger UI（http://127.0.0.1:16686）を起動・停止 |

E2E / Storybook のブラウザ検証前に、初回のみ Chromium をインストールします。

```powershell
pnpm --filter frontend exec playwright install chromium
```

Linux でシステム依存も導入する場合は `playwright install chromium --with-deps` を使います。E2E は専用サーバーをポート 13000 / 18000 で起動します。Storybook 検証は 6007 を使用します。Storybook 検証は常に専用サーバーを起動するため、6007 を空けてください。開発用Storybookの6006とは別ポートです。

## Vercel

[Vercel Services](https://vercel.com/docs/services)（Beta）で Next.js と FastAPI を同じプロジェクトへ配置します。

- Vercel プロジェクトの Root Directory はリポジトリのルートを指定します。
- `frontend` サービスは `frontend/` の Next.js をビルドします。
- `backend` サービスは `backend/` の `app.main:app` を FastAPI のエントリポイントとして読み込みます。
- `/api/*` は Backend、それ以外は Frontend へ転送します。Backend に渡るパスは `/api/health` のままです。
- 本番のAPI接続は同一ドメインのルーティングを使うため、開発用の `BACKEND_URL` は不要です。
- Frontend のインストールは Corepack 経由で実行し、`package.json` に指定した pnpm のバージョンを使います。

Vercel Services を介さずローカルで本番ビルドを確認する場合は、ビルド前に `BACKEND_URL` を設定します。API の転送先はビルド時に確定します。

```powershell
$env:BACKEND_URL = "http://127.0.0.1:8000"
pnpm build
pnpm --filter frontend start
```

FastAPI は別のターミナルで `pnpm dev:backend` を実行してください。

Vercel の Git 連携では、この設定を持つリポジトリのルートからデプロイします。初回プレビューでは `/` の表示、`/api/health` のJSON応答、画面の更新操作を確認してください。`pnpm build` は Next.js のビルド検証であり、Vercel 上のサービス結合まで検証するものではありません。

## 生成物とキャッシュ

- `.cache/`: Ruff / mypy / Vitest のキャッシュ、Playwright の結果、Storybook の静的ビルド
- `backend/.venv`: pnpm が管理する Python 環境へのリンク。ローカル環境に依存するため Git から除外
- `*.tsbuildinfo`: TypeScript の増分ビルド情報。Git から除外
- `frontend/.next/`: Next.js の開発・ビルド出力
- Python の起動コマンドは `-B` で bytecode 生成を抑制。pytest のキャッシュは無効化

`pnpm-lock.yaml` と `backend/pylock.toml` は依存関係を再現するためコミットします。Dependabot 等で `backend/pyproject.toml` のみ更新された場合は、`pnpm install --no-frozen-lockfile` を実行して `backend/pylock.toml` を同期してください。

`pnpm check:paths` は追跡中・未追跡の無視されていないファイルを検査します。Windows のドライブ付きパス、Unix のホーム配下、file URI、UNCパス、絶対パスのリンクを検出すると失敗します。コミット直前のステージ内容だけを検査する場合は `pnpm check:paths --staged` を使います。検出したパスの値はログに出しません。除外済みの生成物やバイナリ、外部へ貼り付ける実行ログはこの検査の対象外です。

### Git フックの診断・共存・復旧

ローカルの `pnpm install` は新規環境で Git フックを設定し、既存のフック設定がある場合は接続状況を表示します。CI と Git 管理外では自動設定をスキップします。

1. `pnpm check:hooks` は読み取り専用です。各イベントの Git の参照先、起動スクリプトの内容・実行権限と実行先の存在を確認します。3件とも「有効」なら成功し、「未接続」「判定不能」があれば非ゼロで終了します。個人のフックは実行しません。
2. 既存の設定を確認したうえで `pnpm hooks:coexist` を実行すると、このリポジトリのローカル Git 設定に以前の参照先を退避し、各 worktree の `.githooks` から既存の検査を呼び出します。設定は同じリポジトリの worktree で共有されます。補助ファイル（.py、.json など）と共存できます。対象外イベントや再帰の恐れがある場合は処理を中止します。
3. `pnpm hooks:restore` で以前のローカル設定に戻します。導入前にローカル指定がなければ上位の設定に戻ります。導入後に設定が変わった場合は退避先と現在値を確認してください。

`pre-commit` はステージ済みのローカルパス等を、`commit-msg` は Conventional Commits の件名を検査します。Git 標準のマージ・取り消し件名、形式に合う fixup・squash・amend 件名も受け付けます。`pre-push` は既存フックに引数と ref 一覧を渡し、型検査と関連テストを実行します。共存には `git hook run --to-stdin` が使える Git が必要です。いずれかの検査が失敗すると操作を中止します。

ブランチ切り替え後に `zod` などのモジュールが見つからない場合は `pnpm check:deps` で確認できます。不足があればリポジトリのルートで `pnpm install --frozen-lockfile` を実行します。

Python のロック対象は Windows x64 と Linux x64（manylinux 2.28 以降）、Python 3.14 です。別のOS・CPUを使う場合は `pnpm-workspace.yaml` の `supportedArchitectures` に追加し、`pnpm install --no-frozen-lockfile` でロックファイルを更新してください。

## テンプレートから新規プロジェクトを作成する

このテンプレートを複製して新しいアプリケーションを立ち上げる際は、以下の箇所を確認・更新してください。

- [ ] **パッケージ名・メタ情報**: ルートの `package.json`（`name`）、必要に応じて `frontend/package.json`、`backend/pyproject.toml`（`name` / `description`）を変更する
- [ ] **Backend 基本設定**: `backend/app/core/config.py` の `app_name`（OpenAPI タイトル）と `service_name`（`/api/health` の返却値）を変更する
- [ ] **メタデータ・アイコン・サンプル画面**: `frontend/src/app/layout.tsx` の `metadata`（`title` / `description`）と `frontend/src/app/icon.svg` を更新し、`frontend/src/app/page.tsx` のサンプル内容をアプリの画面へ差し替える
- [ ] **ヘルスチェックと E2E テスト**: `frontend/src/features/health/` と `frontend/e2e/health.spec.ts` を確認し、ヘルスチェックを残す場合は `service_name` の期待値（既定値 `template-backend`）や文言を新アプリに合わせて更新する
- [ ] **テーマ・配色トークン**: `frontend/src/shared/styles/tokens.stylex.ts` の `palette` / `tokens` をプロダクトの配色に合わせてカスタマイズする
- [ ] **環境変数とデプロイ設定**: `.env.example` を参照して `frontend/.env.local`（`BACKEND_URL`）や Backend のプロセス環境変数（`CORS_ORIGINS`・本番環境では必要に応じて `DOCS_ENABLED=false` や `LOG_LEVEL`）を設定し、必要に応じて `vercel.json` のルーティングやビルド設定を確認する

