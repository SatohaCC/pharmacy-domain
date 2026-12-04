# Frontend `shared/ui` & `shared/components` 設計・移植ルール

`frontend/src/shared/` 配下の UI 部品は、他のプロジェクトへディレクトリごとそのまま移植できる状態を維持する。

## 1. レイヤーと依存方向

- `shared/ui`: アトミックな最小部品。`@ui-sdk/react` などのヘッドレス UI ライブラリの import はここに閉じ込める。
- `shared/components`: `shared/ui` を組み合わせた複合 Presentational 部品。`shared/ui` と `shared/styles` のみに依存する。
- `shared/lib`: 非 UI 系の外部ライブラリ（`@tanstack/react-query` など）のアダプタ・ラッパーを閉じ込める層。`features/*` や `app/*` から外部ライブラリを直接 import しない（スキーマ定義に使う `zod` は例外として直接 import を許可する）。
- `features/*` / `app/*`: データ取得・状態管理・ルーティングを担う。基本部品は `shared/ui`、複合部品は `shared/components`、非 UI 系ライブラリは `shared/lib` のアダプタを使う（`zod` のみ直接 import 可。API 応答の共通エラー変換には `shared/lib/api/zodResponse` を利用する）。`@ui-sdk/*` は直接 import しない。

## 2. 移植性（禁止事項）

`shared/ui` および `shared/components` 内では以下を禁止する。

- 画面から渡すデータ、表示を制御する値、アプリ側の操作ハンドラは **Props** で受け取る（`fetch`、API クライアント、グローバルストアの参照禁止）。
- アプリ固有のドメイン型・ドメイン文言のハードコード禁止（文言やラベルも Props で受け取る）。
- Next.js 固有 API（`next/navigation` 等）への直接依存禁止（遷移等が必要な場合はコールバックや `render` Prop で外から注入する）。

## 3. React の責務とコンポーネント合成

- データ取得、権限に応じた表示の判断、画面全体の状態は `app/` や該当の `features/` に置く。共有部品には表示に必要な値と操作を Props で渡す。開閉やフォーカスなど、その部品の操作で完結する状態は部品内で扱える。
- 呼び出し元が内容や構造を選ぶ場合は `children` や Props で部品を組み合わせる。複数の真偽値で構造や責務を切り替える設計になったら、実際の利用箇所ごとに必要な部品と境界を見直す。
- 表示用の導出値は Props・state から描画時に計算する。保存など特定の操作で起こす処理はイベントから呼び出す。購読など外部システムとの同期に Effect を使うときは、必要な解除や後始末を揃える。
- 状態や外部同期に名前を付けて独立した責務として扱えるときに Custom Hook を抽出する。画面の状態を複数の部品で共有する場合は、共通の呼び出し元で状態を持つ。ルーティング、URL 状態、Server／Client の境界は [App Router の規約](frontend-app-router.md) も確認する。

## 4. ファイル構成と StyleX 分離

1 部品につき 1 ディレクトリを作成し、以下を揃える。

```text
<component-name>/
├── <ComponentName>.tsx          # 描画と Props 受け渡しのみ
├── <ComponentName>.styles.ts    # stylex.create の定義専用
├── <ComponentName>.stories.tsx  # Storybook（主要バリアント・状態）
└── <ComponentName>.test.tsx     # Vitest + Testing Library
```

- `stylex.create(...)` は必ず `*.styles.ts` に分離し、コンポーネントファイル内に直書きしない。
- 色・角丸などのデザイン値は `shared/styles/tokens.stylex.ts` のセマンティックトークンを参照し、生のカラーコードを直書きしない。
- `*.stylex.ts` の import は StyleX コンパイラ（Babel）で確実に解決できるよう **相対パス**（例: `../../styles/tokens.stylex`）を使う。

## 5. 検証

部品の追加・変更後は以下を実行して通過を確認する。

- `pnpm check`（Biome + TypeScript + Ruff）
- `pnpm test`（Vitest + pytest）
- `pnpm build`（Next.js ビルド）

UI SDK の部品選定・キーボード操作や StyleX のビルド診断が必要なときは、[フロントエンド作業の資料](frontend.md) の該当項目を参照する。

外部 UI ライブラリのサンプルを使う場合も、この規約に沿って部品の置き場所と import 元を決める。画面では既存の `@/shared/ui` の部品を優先し、新しい基本部品が必要なら `src/shared/ui/` で追加・拡張する。

## 入力欄のサイズ

- 入力欄の幅は、入力される値の形式と通常の文字数に合わせて決める。時刻・日付・電話番号・コードのように長さを見積もれる値はコンパクトにし、名称・住所・メールアドレスなどは想定する値を読みやすい幅にする。複数行の文章入力には、想定する文章量に合った高さも確保する。
- 入力欄の幅は呼び出し側の項目やレイアウトで決める。文字数の上限や現在の入力値に応じて欄の幅を変える必要はない。区切り記号や日付ピッカーなどの操作部を含めて、入力と確認に必要な余白を取る。
- 狭い画面では入力欄の幅を親要素の内側に収め、横並びの項目は必要に応じて折り返す。ラベルや入力例、検証メッセージも読めることを確認する。
