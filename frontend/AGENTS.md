# Frontend の作業ルール

画面や共有部品を変更するときは、[Frontend の依存方向と共有 UI の規約](../.agents/rules/frontend-shared-ui.md) を確認する。`src/app/`・`src/features/` でレイアウト・ルーティング・URL 状態同期を扱うときは、[Frontend App Router・URL 状態同期ルール](../.agents/rules/frontend-app-router.md) も確認する。

外部 UI ライブラリのサンプルを使う場合も、この規約に沿って部品の置き場所と import 元を決める。画面では既存の `@/shared/ui` の部品を優先し、新しい基本部品が必要なら `src/shared/ui/` で追加・拡張する。

## 入力欄のサイズ

- 入力欄の幅は、入力される値の形式と通常の文字数に合わせて決める。時刻・日付・電話番号・コードのように長さを見積もれる値はコンパクトにし、名称・住所・メールアドレスなどは想定する値を読みやすい幅にする。複数行の文章入力には、想定する文章量に合った高さも確保する。
- 入力欄の幅は呼び出し側の項目やレイアウトで決める。文字数の上限や現在の入力値に応じて欄の幅を変える必要はない。区切り記号や日付ピッカーなどの操作部を含めて、入力と確認に必要な余白を取る。
- 狭い画面では入力欄の幅を親要素の内側に収め、横並びの項目は必要に応じて折り返す。ラベルや入力例、検証メッセージも読めることを確認する。

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
