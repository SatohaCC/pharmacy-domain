# このリポジトリ固有の Frontend 規約・参照先

汎用ベストプラクティスは `.agent-kit/skills/frontend-development/` を参照し、本リポジトリ固有の制約・パス・契約は本ファイルを適用する。

## 1. ディレクトリと依存方向

- `frontend/src/shared/` 配下の UI 部品は、他のプロジェクトへディレクトリごとそのまま移植できる状態を維持する。
- 層間の依存方向および外部ライブラリ import 制限（`@ui-sdk/*`・`@tanstack/react-query`・`next/*`・`fetch`）は `frontend/biome.json` と `.agent-kit/scripts/check-source-boundaries.mts`（設定: `.agents/config/boundaries.config.json`、`pnpm check`）で強制する。
- `features/*` / `app/*` では UI 基本部品を `@/shared/ui`、複合部品を `@/shared/components`、非 UI アダプタを `@/shared/lib`（`zod` のみ直接 import 可。API 応答の共通エラー変換には `shared/lib/api/zodResponse` を利用する）から参照する。
- `shared/styles/tokens.stylex.ts` のセマンティックトークンを使い、生カラーコード直書きを避ける。

## 2. フォーム・入力枠・UI SDK・StyleX 設定

- フォームの入力枠（`TextField` / `Select` 等）はコンテナ幅いっぱいに広げず、`@/shared/styles/formFieldWidths.styles` の `formFieldWidths`（`oneDigit` / `twoDigits` / `twoDigitsNumber` / `date` / `compactSelect` / `referenceCode` / `name` / `email` / `longText` 等）を `style` prop に指定して統一する。特に `type="number"` の入力欄にはスピンボタン分の余白を確保した `twoDigitsNumber` 等を使用する。
- 既存の共有部品は [frontend/src/shared/ui/](../../frontend/src/shared/ui/) を確認する。追加・拡張が必要なら、インストール済みの `frontend/node_modules/@ui-sdk/react/docs/llms.txt`（および不足時 `frontend/node_modules/@ui-sdk/core/docs/core.md`）を読む。
- Next.js / StyleX ビルド診断では [Babel 設定](../../frontend/babel.config.js)・[PostCSS 設定](../../frontend/postcss.config.mjs)・Storybook の [Vite 変換設定](../../frontend/config/stylexVitePlugin.mts) を確認する。
- `next/navigation`、`window.history`、`searchParams`、`Suspense`、キャッシュ設定を扱う変更前は、`frontend/node_modules/next/dist/docs/` の該当ガイドを確認する。

## 3. API スキーマ・入力変換・権限画面の固有契約

汎用契約（未編集項目の保持、mutation エラー・派生結果のリセット、nullable/optional 一致、任意空文字の扱い、`datetime-local` 変換手順）は [frontend-shared-ui.md](../../.agent-kit/skills/frontend-development/references/frontend-shared-ui.md) に従い、本リポジトリでは以下の具体値・対象に適用する。

- 訂正フォームで保持する未編集項目の例: 勤務実績の `breaks`、管理薬剤師の `tenure_to`。再オープン時にリセットする派生評価の例: `assessment`。
- スキーマ照合元は `schema.d.ts`（例: 列挙型 `StoreAccessModeLiteral`）。必須 nullable `string | null` は `.nullable()`、任意 nullable `string | null | undefined` は `.nullable().optional()` / `.nullish()` とする。
- Backend の `normalize_evidence` は `None`（省略・`null`）を許容する一方、`""` / `"  "` を 422 エラーとするため、任意の `evidence` 入力が空欄のときはキー省略（`...(ev ? { evidence: ev } : {})`）または `null` / `undefined` を送信する。
- `datetime-local` と Backend の `AwareDatetime` の相互変換は `Asia/Tokyo`（`+09:00`）基準とし、タイムゾーン判定正規表現は `/(?:Z|[+-]\d{2}:\d{2})$/i` を使う。
- 閲覧専用ロール（`corporation_viewer` 等）は画面全体を案内文で塞がず、API で許可された閲覧対象を表示したうえで変更・作成・削除操作だけを非表示／無効化する。
- ルート変更・保護画面ログアウト競合防止の契約は [frontend-app-router.md](../../.agent-kit/skills/frontend-development/references/frontend-app-router.md) を併せて確認する。
