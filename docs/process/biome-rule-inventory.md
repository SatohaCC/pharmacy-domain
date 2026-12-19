# Biome ルール棚卸し運用

Biome 更新時に新ルールを棚卸しして積極的に適用するための手順と判断記録。Issue #583 で整備。

## 更新時の棚卸し手順

Dependabot 等で `@biomejs/biome` の更新 PR が出たら、次の順で進める。

1. changelog / release notes を確認し、新ルール・推奨入りの変更・破壊的変更を把握する。
2. 依存を更新し、`biome migrate` で移行内容をプレビューしてから `biome migrate --write` を実行する。
3. `biome check` を実行し、recommended 入りした新ルール・フォーマッタ変更の違反を更新 PR 内で修正する。
4. `biome.json` の `$schema` を更新後のバージョンに合わせる。ずれは `pnpm check:deps` の機械検査で検出する。
5. 非 recommended 候補（nursery 含む）を一覧化する。`frontend/biome.json` を複製したスクラッチ設定で `preset: all` と nursery 全ルールを有効化し、`biome lint --reporter=json --max-diagnostics=none` で発火ルールを集計する。スクラッチ設定は集計後に必ず削除する。
6. 発火した候補を 1 ルールずつ採用／不採用／対象外に判定する。採用ルールは `biome.json` に `error` で明示し、違反を修正する。違反が多い場合は下記のラチェットで `warn` から始める。
7. 判断結果を本書の判定表に追記する。更新 PR 本文には件数サマリと本書への参照を残す。

## warn→error ラチェット

- 採用ルールの違反が少なければ即 `error` で導入する。
- 違反が多ければ `warn` で導入し、違反を潰してから `error` へ上げる。
- `warn` 導入から次回 Biome 更新または 2 週間以内のいずれか早い方までに `error` へ上げる。期限切れは次回棚卸しで理由を記録する。

## 不採用理由の記録

不採用・対象外の判断は理由とともに本書の判定表に残す。更新 PR には「採用 N 件・不採用 M 件・判断記録は本書」のサマリを残し、理由の正本は本書に集約する。

## 初回棚卸し（Biome 2.6.11）

- 対象: スキーマ全 895 ルール。現行設定（recommended + Next/React recommended + 明示 8 件）で発火ゼロを確認後、スクラッチ設定（preset all + nursery 402 件）で発火した 123 ルール・26,765 件を判定した。
- 2.6.10→2.6.11 の新ルールは nursery 8 件で、発火したのは `noUnsafeMemberAccess`（採用）・`useAwaitInsteadOfThen`（不採用）・`useRegexIgnoreCase`（採用）の 3 件のみ。残り 5 件は未発火のため次回再評価とする。
- 採用 22 ルール・95 件を修正し、`biome.json` に `error` で明示した（`noConsole` は `scripts/**` を除外）。
- 未発火の候補は適用対象がないため個別判定せず、スキーマ差分で再列挙できる状態にして次回更新時に再評価する。

### 採用（22 件）

| ルール | 件数 | 対応 |
|---|---|---|
| suspicious/noPlaywrightNetworkidle | 1 | networkidle 待ちを可視性待機に置換（flaky 回避） |
| suspicious/useArraySortCompare | 1 | 文字列用の比較関数を明示（既定順序を保持） |
| suspicious/noConsole | 3 | 全体 error＋`scripts/**` 除外（CLI 出力のため） |
| suspicious/noShadow | 17 | 17 件を改名（意味同一） |
| suspicious/useStrictMode | 1 | "use strict" を追加 |
| correctness/noProcessGlobal | 21 | `node:process` の明示 import（7 ファイル） |
| complexity/noImplicitCoercions | 1 | 三項演算子に組替え（型絞り込みを保持） |
| style/noExportedImports | 7 | export-from に組替え（意味同一） |
| style/noUnusedTemplateLiteral | 1 | 通常文字列に置換 |
| style/useTestHooksInOrder | 1 | afterEach を afterAll の前に移動（実行順不変） |
| nursery/noNestedTemplateLiterals | 1 | 内側テンプレートを変数抽出 |
| nursery/noPromiseExecutorReturn | 2 | ブロック化（戻り値無視を明示） |
| nursery/noReactObjectTypeAsDefaultProp | 14 | 既定配列をモジュール定数に巻き上げ（破壊なしを確認） |
| nursery/noReturnArrayPush | 1 | ブロック化 |
| nursery/noUnsafeMemberAccess | 5 | JSON.parse 結果に型注釈 |
| nursery/noUselessNestedTernary | 1 | 単一条件に平坦化（意味同一） |
| nursery/noUselessTypeConversion | 11 | 自明な Boolean() を除去（boolean 性を個別確認） |
| nursery/useConsistentExistenceIndexCheck | 1 | `=== -1` に統一 |
| nursery/useExhaustiveSwitchCases | 1 | 到達不能な save_draft 分岐を明示（意味同一） |
| nursery/useMatchingFunctionName | 1 | SpyBadge→Badge に改名（再帰なし） |
| nursery/usePackageJsonEngines | 1 | engines.node 26.x を追加（CI と一致） |
| nursery/useRegexIgnoreCase | 2 | i フラグに書換え（意味同一） |

### 不採用（個別精査）

| ルール | 件数 | 理由 |
|---|---|---|
| style/useThrowOnlyError | 1 | 非 Error 正規化テストの目的と相反する |
| style/useErrorCause | 1 | 既存の cause 連鎖（error.cause ?? error）を劣化させる |
| suspicious/noEqualsToNull | 8 | nullish チェックの慣用 `== null` は意図的で可読性が高い |
| suspicious/noUnnecessaryConditions | 8 | 再代入される変数を「常に偽」と誤検知する → Issue #610 で `: boolean` 注釈により解消し採用（下記「types / TanStack Query ドメイン棚卸し」参照） |
| style/useAtIndex | 2 | `.at()` の `\| undefined` が非空不変条件・既存の型と衝突する |
| nursery/useCalledWith | 7 | 厳密な引数照合はテストを脆くし、期待値特定コストに見合わない |
| nursery/useAtomicUpdates | 1 | ref への代入を誤検知する |
| nursery/noMapSpread | 5 | map 内スプレッドはイミュータブル更新の慣用である |
| suspicious/noReactSpecificProps | 42 | Next.js の正当な className 等を誤検知する |
| correctness/noNodejsModules | 42 | 発火はすべて Node 実行ファイルの正当利用で、除外設定の維持コストに見合わない |
| correctness/useUniqueElementIds | 106 | スキップリンク・E2E セレクタに安定 ID が必須である |
| nursery/useTanstackQueryQueryOptions | 1 | 共有クエリラッパーの設計判断が必要なため別途検討する |
| nursery/noMisleadingReturnType | 25 | 公開型の意図的な拡張と相反する |
| nursery/useCustomErrorDefinition | 2 | 共有 ApiError の設計に介入するため見送る |
| nursery/useReactNamingConvention | 2 | 命名の好みであり強制しない |
| suspicious/useBaseline | 2 | ブラウザ対応方針の決定が必要（現状はプログレッシブエンハンスメントとして正当） |
| style/useDomQuerySelector | 2 | 置換えの実益がない（getElementById に問題なし） |
| nursery/noSyncMethods | 7 | スクリプト・設定での同期的処理は正当である |
| nursery/noDanglingUnderscore | 7 | テスト計装の意図的な名前空間（__vendor*）である |
| nursery/useValidTestTitle | 3 | 動的タイトルは Playwright で正当である |
| nursery/useAwaitInsteadOfThen | 5 | 正当な Promise チェーンの書換えは意味変更リスクがある |
| suspicious/useAwait | 101 | Next.js の非同期署名要求・テストの慣用と相反する |
| nursery/noNegatedArrayPredicate | 4 | 慣用的な記述であり書換え後の可読性が低下する |
| nursery/useCatchErrorName | 5 | 命名の好みであり強制しない |
| nursery/noDynamicDelete | 8 | コピーへの delete は正当なイミュータブル更新である |
| nursery/useLayeredStyles | 9 | CSS 設計方針の決定が必要なため別途検討する |
| performance/noBarrelFile | 1 | 意図的なアダプタの再エクスポートである |
| style/noCommonJs | 2 | ビルド設定の制約（babel.config.js）である |
| style/useThisInClassMethods | 3 | テスト内の好みであり強制しない |
| correctness/noGlobalDirnameFilename | 1 | CJS での __dirname は正当である（誤検知） |
| style/noProcessEnv | 13 | 設定・サーバコードで必須（クライアント向けは overrides で採用済み） |
| complexity/useMaxParams | 4 | 既存設計への介入が大きいため見送る |
| style/useExplicitLengthCheck | 3 | 好みであり強制しない |
| style/useConsistentCurlyBraces | 3 | 好みであり強制しない |
| style/useConsistentArrowReturn | 4 | 好みであり強制しない |
| style/useNumericSeparators | 9 | 好みであり強制しない |
| style/useConsistentArrayType | 9 | 設定コストがかかる好みであり強制しない |
| nursery/noUnreadableForOfExpression | 9 | 好みであり強制しない |
| nursery/useBetterDomTraversing | 1 | 好みであり強制しない（テスト内） |
| nursery/useEarlyContinue | 2 | 好みであり強制しない |
| style/useConsistentTypeDefinitions | 15 | 既存混在の是正コストがかかる好みであり強制しない |
| style/useGlobalThis | 17 | 置換えの実益がなく churn のみのため見送る |
| style/noNegationElse | 52 | 好みであり強制しない |
| style/useDestructuring | 42 | 好みであり強制しない |
| style/noNestedTernary | 217 | 好みであり修正規模が大きい |
| style/useUnicodeRegex | 507 | 意味変更リスクがあり規模が大きい |
| performance/useTopLevelRegex | 477 | 微細性能であり規模が大きい |
| performance/noJsxPropsBind | 620 | 修正規模が大きく効果が限定的である |
| style/noMagicNumbers | 640 | 規模が大きく閾値調整なしではノイズになる |
| style/noJsxLiterals | 1263 | i18n 未導入のため時期尚早である |
| style/noTernary | 1316 | 好みであり JSX の慣用と相反する |
| nursery/noNull | 1221 | API の null 表現と共存できない |
| nursery/useExplicitType | 1682 | 型推論と併存する現行方針と相反し規模が大きい |
| nursery/useExplicitReturnType | 1322 | 同上 |
| nursery/useConsistentFunctionStyle | 819 | 好みであり修正規模が大きい |
| correctness/useImportExtensions | 1360 | ツールチェーンの解決と相反する |
| style/useNamingConvention | 4380 | API の snake_case と共存できず設定なしではノイズになる |
| security/noSecrets | 3444 | テストフィクスチャの誤検知が大量である |
| style/useFilenamingConvention | 141 | 大規模改名を伴い範囲外である |
| performance/noNamespaceImport | 172 | 修正規模が大きく効果が限定的である |
| style/useConsistentTestIt | 267 | ランナー別の使い分け（Playwright test／Vitest it）が正当である |
| nursery/useTopLevelDescribe | 118 | Playwright の慣用と相反する |
| nursery/useLowercaseTestTitle | 176 | 日本語タイトル運用と不整合である |
| nursery/useDescribeFunctionTitle | 63 | テスト構成の慣習と不整合である |
| nursery/noTestHooks | 53 | テスト構成の慣習と不整合である |
| nursery/useExpectToStrictEqual | 99 | 既存アサーションの意味変更リスクがある |
| nursery/useConsistentBooleanName | 88 | 既存命名の全面是正コストが大きい |
| style/useComponentExportOnlyModules | 85 | Next.js の慣用と相反する |
| style/useExportsLast | 79 | 好みであり強制しない |
| style/noDefaultExport | 79 | Next.js の制約と相反する（ページは既定エクスポート必須） |
| complexity/noVoid | 60 | fire-and-forget の正当パターンを禁止するため見送る |
| performance/noAwaitInLoops | 54 | E2E セットアップの逐次性は正当である |
| suspicious/noEmptyBlockStatements | 27 | テスト内の空ブロックは正当である |
| nursery/useStrictBooleanExpressions | 249 | 修正規模が大きく好みの側面がある |
| nursery/noUnsafeTypeAssertion | 229 | 修正規模が大きい（229 件） |
| nursery/useConsistentBooleanProps | 322 | 好みであり修正規模が大きい |
| style/noImplicitBoolean | 322 | 好みであり修正規模が大きい |
| style/useBlockStatements | 295 | 好みであり修正規模が大きい |
| style/noExcessiveLinesPerFile | 42 | 機械的な規模制限は設計判断になじまない |
| complexity/noExcessiveLinesPerFunction | 271 | メトリクス系であり閾値調整なしではノイズになる |
| complexity/noExcessiveCognitiveComplexity | 122 | 同上 |
| nursery/noExcessiveStatementsPerFunction | 437 | 同上 |
| nursery/useReactCompiler | 22 | React Compiler 未導入のため時期尚早（導入時に再評価） |
| performance/noDelete | 2 | テストヘルパーの微細性能であり対象外とする |
| nursery/useReactFunctionComponentDefinition | 1 | 好みであり強制しない |
| style/noIncrementDecrement | 2 | 好みであり強制しない |
| style/useDefaultSwitchClause | 28 | Union 網羅チェックと相反するため強制しない |
| style/useNamedCaptureGroup | 12 | 好みであり強制しない |
| style/noContinue | 12 | 好みであり強制しない |
| suspicious/noLeakedRender | 222 | boolean/string の安全な慣用が大半（スポット監査では数値リークなし） |
| complexity/useSimplifiedLogicExpression | 69 | 可読性を損なう書換えを伴う |
| nursery/noPlaywrightNthMethods | 67 | 曖昧さ解消の正当手段で Playwright の慣用と相反する |
| nursery/noDisabledAttribute | 59 | a11y 方針の決定が必要（フォローアップ候補） |
| nursery/useNullishCoalescing | 56 | `||` と `??` の意味差の精査が 56 件に必要（フォローアップ候補） |
| nursery/noMixedReturns | 31 | 31 件の意味決定が必要で規模過大（フォローアップ候補） |
| nursery/useTanstackQueryExhaustiveDependencies | 14 | nursery の誤検知リスクと精査コスト（フォローアップ候補） |
| nursery/usePackageJsonCpu | 1 | ネイティブパッケージ向けの指定で対象外である |

### 対象外（他フレームワーク向け）

| ルール | 件数 | 理由 |
|---|---|---|
| correctness/noReactNativeRawText | 1335 | React Native 向け |
| correctness/noSolidDestructuredProps | 719 | Solid 向け |
| correctness/useQwikValidLexicalScope | 182 | Qwik 向け |
| performance/useSolidForComponent | 122 | Solid 向け |

### フォローアップ候補

今回の規模・方針決定の都合で見送ったが、別 Issue での段階導入を検討する。

- nursery/noMixedReturns（31 件）: `noImplicitReturns` 有効化と併せて検討する。
- nursery/useNullishCoalescing（56 件）: 意味精査のうえ段階導入を検討する。
- nursery/useTanstackQueryExhaustiveDependencies（14 件）: 誤検知の見極めと段階導入を検討する。
- nursery/noDisabledAttribute（59 件）: a11y 方針決定後に検討する。

## types / TanStack Query ドメイン棚卸し（Issue #610、Biome 2.6.11）

- 対象: `types` ドメイン 27 ルールと `tanstackQuery` ドメイン 8 ルール（`noTanstackQueryVoidQueryFn` は両ドメインに属するため、重複を除くと 34 ルール）。
- 計測: `frontend/biome.json` を複製したスクラッチ設定で対象 34 ルールをすべて `warn` にして `biome lint` を実行し、ルール別に集計した（集計後にスクラッチ設定は削除）。ドメイン一括有効化（`types: all` 等）はせず、採用ルールは個別に `error` で明示する。`recommended` は nursery を含まないため、対象の nursery ルールはドメイン指定では有効化できない。
- 結果: 今回採用 3 件（うち違反ありは `noUnnecessaryConditions` の 8 件のみで、再代入されるテスト用フラグ 6 変数に `: boolean` 注釈を付けて解消。挙動・テスト期待値は不変）、既存採用 4 件、不採用（発火あり）5 件、未発火のため不採用（次回 Biome 更新時に再評価）22 件。

### 採用

| ルール | 件数 | 対応 |
|---|---|---|
| nursery/noFloatingPromises | 0 | 今回 `error` で有効化。await 漏れ・未処理 Promise の機械検出 |
| nursery/noMisusedPromises | 0 | 今回 `error` で有効化。条件式・forEach への async 関数渡しの機械検出 |
| suspicious/noUnnecessaryConditions | 8 | 今回 `error` で有効化。8 件はすべて再代入されるテスト用フラグ（クロージャ経由で後から `true` になる）を「常に偽」と誤検知したもので、宣言 6 件に `: boolean` 注釈を付けて解消。初回棚卸しの不採用判断を本項で置き換える |
| nursery/noUnsafeMemberAccess | 0 | 既存採用（初回棚卸しで `error` 化済み） |
| nursery/noUselessTypeConversion | 0 | 既存採用（同上） |
| nursery/useExhaustiveSwitchCases | 0 | 既存採用（同上） |
| suspicious/useArraySortCompare | 0 | 既存採用（同上） |

### 不採用（発火あり）

| ルール | 件数 | 理由 |
|---|---|---|
| nursery/noMisleadingReturnType | 25 | 公開型の意図的な拡張と相反する（初回棚卸しの判断を維持） |
| nursery/useNullishCoalescing | 56 | `||` と `??` の意味差の精査が 56 件に必要（フォローアップ候補を維持） |
| nursery/useStrictBooleanExpressions | 249 | 修正規模が大きく好みの側面がある（初回棚卸しの判断を維持） |
| nursery/useTanstackQueryExhaustiveDependencies | 14 | nursery の誤検知リスクと精査コスト（フォローアップ候補を維持） |
| nursery/useTanstackQueryQueryOptions | 1 | 共有クエリラッパーの設計判断が必要なため別途検討する（初回棚卸しの判断を維持） |

### 不採用（未発火・次回再評価）

下記 22 件はいずれも発火 0 件。現行コードに適用対象がなく、今回の Issue の範囲（上記 3 ルールの個別有効化と棚卸し）を超えて一括採用はしない。未発火候補の扱いは初回棚卸しの運用どおり、次回 Biome 更新時に再評価する。

| ルール | 件数 | 理由 |
|---|---|---|
| complexity/useArrayFind | 0 | 未発火。次回更新時に再評価 |
| nursery/noArrayDelete | 0 | 未発火。次回更新時に再評価 |
| nursery/noBaseToString | 0 | 未発火。次回更新時に再評価 |
| nursery/noMeaninglessVoidOperator | 0 | 未発火。次回更新時に再評価 |
| nursery/noMisusedSpread | 0 | 未発火。次回更新時に再評価 |
| nursery/noTanstackQueryRestDestructuring | 0 | 未発火。次回更新時に再評価 |
| nursery/noTanstackQueryUnstableDeps | 0 | 未発火。次回更新時に再評価 |
| nursery/noTanstackQueryVoidQueryFn | 0 | 未発火。次回更新時に再評価（types / tanstackQuery 両ドメイン所属） |
| nursery/noUnsafePlusOperands | 0 | 未発火。次回更新時に再評価 |
| nursery/noUnsafeReturn | 0 | 未発火。次回更新時に再評価 |
| nursery/noUnsafeUnaryMinus | 0 | 未発火。次回更新時に再評価 |
| nursery/noUselessDefaultAssignment | 0 | 未発火。次回更新時に再評価 |
| nursery/noUselessTypeAssertion | 0 | 未発火。次回更新時に再評価 |
| nursery/useAwaitThenable | 0 | 未発火。次回更新時に再評価 |
| nursery/useDisposables | 0 | 未発火。次回更新時に再評価 |
| nursery/useIncludes | 0 | 未発火。次回更新時に再評価 |
| nursery/useRegexpExec | 0 | 未発火。次回更新時に再評価 |
| nursery/useStringStartsEndsWith | 0 | 未発火。次回更新時に再評価 |
| nursery/useTanstackQueryInfiniteQueryPropertyOrder | 0 | 未発火。プロパティ順の好みであり、次回更新時に再評価 |
| nursery/useTanstackQueryMutationPropertyOrder | 0 | 未発火。プロパティ順の好みであり、次回更新時に再評価 |
| nursery/useTanstackQueryStableQueryClient | 0 | 未発火。次回更新時に再評価 |
| style/useConsistentEnumValueType | 0 | 未発火。次回更新時に再評価 |
