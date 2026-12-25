# このリポジトリ固有の Frontend 規約・参照先

汎用ベストプラクティスは `.agent-kit/skills/frontend-development/` を参照し、本リポジトリ固有の制約・パス・契約は本ファイルを適用する。

## 1. ディレクトリと依存方向

- `frontend/src/shared/` 配下の UI 部品は、他のプロジェクトへディレクトリごとそのまま移植できる状態を維持する。
- 層間の依存方向および外部ライブラリ import 制限（`@ui-sdk/*`・`@tanstack/react-query`・`next/*`・`fetch`）は [Biome 設定](../../frontend/biome.json) と [ソース境界検査](../../.agent-kit/scripts/check-source-boundaries.mts)（設定: `.agents/config/boundaries.config.json`、`pnpm check`）で強制する。
- `features/*` / `app/*` では UI 基本部品を `@/shared/ui`、複合部品を `@/shared/components`、非 UI アダプタを `@/shared/lib`（`zod` のみ直接 import 可。API 応答の共通エラー変換には `shared/lib/api/zodResponse` を利用する）から参照する。
- `shared/styles/tokens.stylex.ts` のセマンティックトークンを使い、生カラーコード直書きを避ける。

## 2. フォーム・入力枠・UI SDK・StyleX 設定

- フォームの入力枠（`TextField` / `Select` 等）はコンテナ幅いっぱいに広げず、`@/shared/styles/formFieldWidths.styles` の `formFieldWidths`（`oneDigit` / `twoDigits` / `twoDigitsNumber` / `date` / `compactSelect` / `referenceCode` / `name` / `email` / `longText` 等）を `style` prop に指定して統一する。特に `type="number"` の入力欄にはスピンボタン分の余白を確保した `twoDigitsNumber` 等を使用する。
- 既存の共有部品は [frontend/src/shared/ui/](../../frontend/src/shared/ui/) を確認する。追加・拡張が必要なら、インストール済みの `frontend/node_modules/@ui-sdk/react/docs/llms.txt`（および不足時 `frontend/node_modules/@ui-sdk/core/docs/core.md`）を読む。
- Next.js / StyleX ビルド診断では [Babel 設定](../../frontend/babel.config.js)・[PostCSS 設定](../../frontend/postcss.config.mjs)・Storybook の [Vite 変換設定](../../frontend/config/stylexVitePlugin.mts) を確認する。
- `next/navigation`、`window.history`、`searchParams`、`Suspense`、キャッシュ設定を扱う変更前は、`frontend/node_modules/next/dist/docs/` の該当ガイドを確認する。

## 3. API スキーマ・入力変換・権限画面の固有契約

- 既存レコードの訂正（`PUT` / `PATCH`）フォームでは、画面上に編集欄を持たない項目（例: 勤務実績の `breaks`、管理薬剤師の `tenure_to`）を空配列・`null` で上書きせず元の値を保持して送信する。また、前提条件の変更時やダイアログ再オープン時には、前回の mutation エラーや派生評価結果（`assessment` 等）を必ずリセットする。
- `schema.d.ts` に合わせて Zod スキーマの nullable / optional を厳密に一致させる（必須 nullable `string | null` は `.nullable()`、任意 nullable `string | null | undefined` は `.nullable().optional()` / `.nullish()`）。列挙型（例: `StoreAccessModeLiteral`）は実装前に `schema.d.ts` の定義を確認する。
- Backend の `normalize_evidence` は `None`（省略・`null`）を許容する一方、空文字や空白のみの文字列（`""` / `"  "`）を 422 エラーとする。任意の `evidence`（根拠メモ）入力が空欄の場合は、キーを省略（`...(ev ? { evidence: ev } : {})`）するか `null` / `undefined` を送信する。
- `datetime-local` 入力を Backend の `AwareDatetime` へ変換する際は、分まで（`YYYY-MM-DDTHH:mm`、16 文字）だけでなく秒付き（`YYYY-MM-DDTHH:mm:ss`、19 文字）でも動作するよう、末尾にタイムゾーン（`/(?:Z|[+-]\d{2}:\d{2})$/i`）がない場合に `+09:00` を補う。逆に API の ISO 日時を `datetime-local` 初期値へ変換する際は `Asia/Tokyo` 基準へ変換する。
- 閲覧専用ロール（`corporation_viewer` 等）は画面全体を案内文で塞がず、API で許可された閲覧対象を表示したうえで変更・作成・削除操作だけを非表示／無効化する。
- ルート変更・保護画面ログアウト競合防止の契約は [frontend-app-router.md](../../.agent-kit/skills/frontend-development/references/frontend-app-router.md) を併せて確認する。
