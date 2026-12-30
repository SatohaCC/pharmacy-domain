# 共有 UI と入力欄の設計・移植ルール

共有 UI ディレクトリ（`frontend/src/shared/ui`・`frontend/src/shared/components`）配下の部品は、他のプロジェクトへディレクトリごとそのまま移植できる状態を維持する。

## 1. レイヤーと依存方向

層間の依存方向および外部ライブラリ import 制限（`@ui-sdk/*`・`@tanstack/react-query`・`next/*`・`fetch`）は `frontend/biome.json` と `.agents/skills/frontend-development/scripts/check-source-boundaries.mts`（設定: `.agents/project/config/boundaries.config.json`、`pnpm check`）で強制する。`features/*` / `app/*` では UI 基本部品を `@/shared/ui`、複合部品を `@/shared/components`、非 UI アダプタを `@/shared/lib`（`zod` のみ直接 import 可。API 応答の共通エラー変換には `shared/lib/api/zodResponse` を利用する）から参照する。`shared/styles/tokens.stylex.ts` のセマンティックトークンを使い、生カラーコード直書きを避ける。

## 2. 移植性（禁止事項）

`shared/ui`・`shared/components` では、データ・操作ハンドラ・遷移コールバック・アプリ固有のドメイン型や文言をハードコードせずすべて Props で受け取る。

## 3. React の責務とコンポーネント合成

- データ取得、権限に応じた表示の判断、画面全体の状態は `app/` や該当の `features/` に置く。共有部品には表示に必要な値と操作を Props で渡す。開閉やフォーカスなど、その部品の操作で完結する状態は部品内で扱える。
- 呼び出し元が内容や構造を選ぶ場合は `children` や Props で部品を組み合わせる。複数の真偽値で構造や責務を切り替える設計になったら、実際の利用箇所ごとに必要な部品と境界を見直す。
- 表示用の導出値は Props・state から描画時に計算する。保存など特定の操作で起こす処理はイベントから呼び出す。購読など外部システムとの同期に Effect を使うときは、必要な解除や後始末を揃える。
- 状態や外部同期に名前を付けて独立した責務として扱えるときに Custom Hook を抽出する。画面の状態を複数の部品で共有する場合は、共通の呼び出し元で状態を持つ。ルーティング、URL 状態、Server／Client の境界は [App Router の規約](frontend-app-router.md) も確認する。

## 4. ファイル構成と StyleX 分離

- 共有部品の 1 部品 1 ディレクトリ構成（`.tsx` / `.styles.ts` / `.stories.tsx` / `.test.tsx`）、`stylex.create` の分離、トークンファイルの相対パス、生カラーコード直書き禁止は `.agents/skills/frontend-development/scripts/check-source-boundaries.mts`（`pnpm check`）で機械強制する。
- 設計・実装時はセマンティックトークン（`shared/styles/tokens.stylex.ts`）選定、既存共有部品の再利用可否、UI SDK 選定と StyleX 診断（[フロントエンド作業の資料](frontend.md)）の判断に集中する。

## 5. データ取得・更新時の同期契約

- 権限や条件で `enabled: false` にしている `useAppQuery` に対して更新後に手動 `refetch()` を呼ぶ場合は、必ず同一の権限・条件ガードの内側で実行する（TanStack Query の手動 `refetch()` は `enabled: false` を無視して通信するため）。
- 隣接コンポーネントや `keepMounted: true` タブ内で登録・更新操作を行う場合、関連する一覧クエリの再取得（`refetch` / 通知コールバック）を必ず接続し、操作直後に最新状態が反映されるようにする。
- 編集フォームやローカル展開キャッシュ（訂正履歴の展開状態等）を持つコンポーネントでは、対象切替だけでなく同一 ID の訂正・更新後にも状態が最新化・リセットされるよう複合リビジョンキー（例: `` `${item.id}-${item.recorded_at}` ``）を付与する。兄弟要素に同じ ID をキー指定すると衝突するため、役割ごとの接頭辞（例: `assign-${id}` / `managing-${id}`）を付ける。
- 既存レコードの訂正（`PUT` / `PATCH`）フォームでは、画面上に編集欄を持たない項目（例: 勤務実績の `breaks`、管理薬剤師の `tenure_to`）を空配列・`null` で上書きせず元の値を保持して送信する。また、前提条件の変更時やダイアログ再オープン時には、前回の mutation エラーや派生評価結果（例: `assessment`）を必ずリセットする。
- 閲覧専用ロール（`corporation_viewer` 等）は画面全体を案内文で塞がず、API で許可された閲覧対象を表示したうえで変更・作成・削除操作だけを非表示／無効化する。
- 楽観的排他（`version`）や保存・確定の 2 段階操作を持つ画面では、(1) 編集開始時に `version`（および非編集項目）を固定して送信し、成功時のみフォームを閉じ失敗時（409/422 等）は入力とエラーを保持する、(2) 保存リクエスト中は対象入力欄を無効化する（または送信後差分を調停する）ことで再取得による追加入力の消失を防ぐ、(3) 確認プレビューと確定リクエストは同一の保存済み版を参照し、未保存変更がある場合は確定を実行させない。
- 共有の `queryKey` には共有 API 関数と共有スキーマを通した応答のみを保存する。テスト用モックの不整合を回避する目的で局所縮小スキーマや二重キャスト（`as unknown as ...`）を挟んでキャッシュ形状を欠落させない。

## 6. API スキーマ・入力変換の契約

- 生成された `schema.d.ts` に合わせて Zod スキーマの nullable / optional および列挙値（例: `StoreAccessModeLiteral`）を厳密に一致させる。必須 nullable `string | null` は `.nullable()`、任意 nullable `string | null | undefined` は `.nullable().optional()` / `.nullish()` とする。
- Backend の `normalize_evidence` は `None`（省略・`null`）を許容する一方、`""` / `"  "` を 422 エラーとするため、任意の `evidence` 入力が空欄の場合はキーを省略（`...(ev ? { evidence: ev } : {})`）するか `null` / `undefined` を送信する。
- `datetime-local` 入力を Backend の `AwareDatetime`（タイムゾーン付き ISO 日時）へ変換する際は、分まで（16 文字）だけでなく秒付き（19 文字）にも対応し、末尾にタイムゾーン（`/(?:Z|[+-]\d{2}:\d{2})$/i`）がない場合に `Asia/Tokyo` の `+09:00` を補う。逆変換も `Asia/Tokyo` 基準で行う。

## 入力欄のサイズ

- 入力欄の幅は、入力される値の形式と通常の文字数に合わせて決める。時刻・日付・電話番号・コードのように長さを見積もれる値はコンパクトにし、名称・住所・メールアドレスなどは想定する値を読みやすい幅にする。複数行の文章入力には、想定する文章量に合った高さも確保する。
- 入力欄の幅は呼び出し側の項目やレイアウトで決める。文字数の上限や現在の入力値に応じて欄の幅を変える必要はない。区切り記号や日付ピッカーなどの操作部を含めて、入力と確認に必要な余白を取る。
- 狭い画面では入力欄の幅を親要素の内側に収め、横並びの項目は必要に応じて折り返す。ラベルや入力例、検証メッセージも読めることを確認する。
