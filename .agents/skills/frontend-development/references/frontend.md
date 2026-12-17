# フロントエンド作業の資料

対象の作業に必要な箇所を参照する。

## UI SDK の部品選定と操作確認

- `TextField` / `Select` / `Button` / `Dialog` / `Tabs` / `DataTable` などの共通 UI は `@/shared/ui` を優先して使う。
- フォームの入力枠（`TextField` / `Select` 等）はコンテナ幅いっぱいに広げず、登録内容と同じくらいの幅にする。`@/shared/styles/formFieldWidths.styles` の `formFieldWidths`（`oneDigit` / `twoDigits` / `twoDigitsNumber` / `date` / `compactSelect` / `referenceCode` / `name` / `email` / `longText` 等）を `style` prop に指定して統一する。特に `type="number"` の入力欄にはスピンボタン分の余白を確保した `twoDigitsNumber` 等を使用する。

1. [既存の共有部品](../../../../frontend/src/shared/ui/) を確認する。追加・拡張が必要なら、インストール済みの `frontend/node_modules/@ui-sdk/react/docs/llms.txt` から対象部品の構成・API を読む。公開された部品ごとのエントリを使う。必要な振る舞いを既存部品で組めない場合は、インストール済みの `frontend/node_modules/@ui-sdk/core/docs/core.md` から該当する振る舞いを探す。[UI SDK 公式ドキュメント](https://ui-sdk.dev/docs)
2. 役割とアクセシブルな名前、開閉・選択、キーボード操作、フォーカスの移動・復帰から、その部品の契約に関わる項目を確認する。例えばダイアログでは、開いたときのフォーカス、Escape で閉じた場合のフォーカス復帰を確認する。画面上でしか観測できないフォーカス表示やコントラストはブラウザで確認する。[WAI-ARIA Authoring Practices の部品別パターン](https://www.w3.org/WAI/ARIA/apg/patterns/)
   - 条件付きレンダリングで DOM から消える要素（折りたたみサイドバー等）を指す `aria-controls` は、対象要素が存在しない間は付与しない。可視テキストを持つ操作ボタンに `aria-label` を併記する場合は可視テキストをそのまま含む文言にして Label in Name（WCAG 2.5.3）を満たし、既存 UI を流用して新設する場合も既存の ARIA 欠陥を複製しない。

## StyleX の実装とビルド診断

- 周辺の `*.styles.ts` とセマンティックトークンから始める。状態別のスタイルを合成する場合は、`stylex.props()` の順序と、呼び出し元に公開するスタイル Props の型を確認する。[StyleX のスタイルと変数のガイド](https://stylexjs.com/docs/learn/)
- スタイルが出力・適用されない場合は、対象ファイルが変換対象か、アプリのスタイル入口から生成 CSS が読み込まれるかを確認する。Next.js の [Babel 設定](../../../../frontend/babel.config.js)・[PostCSS 設定](../../../../frontend/postcss.config.mjs) と Storybook の [Vite 変換設定](../../../../frontend/config/stylexVitePlugin.mts) を、影響する実行経路に合わせて読む。

## Web 標準・React・性能

- HTML・CSS・ブラウザー API を調べるときは [MDN Web Docs](https://developer.mozilla.org/en-US/docs/Web) の関連 API と対応ブラウザーを確認する。アクセシビリティの実装・評価では [WAI の WCAG リファレンス](https://www.w3.org/WAI/WCAG22/quickref/) も参照する。
- 描画時の導出値、操作、外部同期の判断は [React の Effect ガイド](https://react.dev/learn/you-might-not-need-an-effect) を参照する。App Router はインストール版の Next.js 同梱ドキュメントを優先する。画面遷移のアニメーションを扱う場合はインストール版の対応を確認する。[Server／Client Components](https://nextjs.org/docs/app/getting-started/server-and-client-components) · [React の ViewTransition](https://react.dev/reference/react/ViewTransition)
- 性能・コストを調べる場合は、対象ルートと計測結果を特定してから該当箇所を調べる。[Next.js の本番チェックリスト](https://nextjs.org/docs/app/guides/production-checklist) · [Vercel Observability](https://vercel.com/docs/observability)

## 文体レビュー

依頼で指定されたスタイルガイドを優先する。Vercel のガイドに沿ったレビューを依頼された場合は最新版を参照する。[Vercel の文体ガイド](https://raw.githubusercontent.com/vercel-labs/writing-guidelines/main/command.md)
