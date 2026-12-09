# AST コードモッド運用方針（層 1: コードベースの形）

リポジトリ全体に及ぶ一括変更・リファクタリングでは、文字列の検索と置換（`sed` や正規表現置換）ではなく、構文木（AST / CST）を扱うツールを使用して意図しない部分一致・構文破壊・コメント消失を防ぐ。

## 1. ツール選定の 3 段階基準

| 対象・要件 | 採用ツール | 用途の例 |
| --- | --- | --- |
| **構文パターンで書ける横断置換（TS / TSX / Python 共通）** | **`ast-grep`** | 関数呼び出し・JSX 属性・import パスのパターン置換、8 割の定型コードモッド |
| **型解決・シンボル参照・import 整理が必要な TS 書き換え** | **`ts-morph`** | 型推論に基づくプロパティ変更、シンボルのリネーム・参照先追従、型安全な import 再構成 |
| **コメント・日本語 docstring を保持したままの複雑な Python 書き換え** | **`LibCST`** | 引数注入やデコレータ・型注釈の条件付き書き換え（標準 `ast` はコメントを失うため使わない） |

## 2. Biome GritQL（層 2）との役割分担

- **常設の Frontend 静的検査（層 2）**: 既存どおり `frontend/biome.json` の Biome GritQL プラグイン（`frontend/config/*.grit`）を優先する。
- **一時的な横断書き換え（層 1）**: `ast-grep` を使い、置換ルールをリポジトリに常設しない。再発防止のため常時禁止したいパターンがある場合は、別途層 2（Biome GritQL / Ruff / AST 境界検査）へ昇格する。

## 3. 標準実行フロー（整形は既存フォーマッターへ委譲）

コードモッド側で空白や改行を完璧に制御しようとせず、**意味とコメントの保持だけを AST / CST ツールに任せ、最終整形は既存フォーマッターへ委譲する**。

1. **対象範囲の確認**: 対象ディレクトリと期待する差分を決め、ドライラン（`ast-grep --pattern ...` の検索のみ、または変更前出力）でヒット箇所を確認する。
2. **構文木変換の実行**: `ast-grep` / `ts-morph` / `LibCST` で変換を適用する。
3. **既存フォーマッターで整形**: `pnpm format`（Biome / Ruff）を実行してインデント・改行・import 順を整える。
4. **静的検査とテストで検証**: `pnpm check` および影響範囲のテスト（`pnpm test:frontend` / `pnpm test:backend`）を実行する。
5. **差分レビュー**: `git diff` で意図しない箇所やコメント・docstring（日本語維持）の欠損がないか確認する。

## 4. オンデマンド実行とロックファイル保護

`ast-grep`・`ts-morph`・`LibCST` は日常のアプリ開発や CI には不要なため、**`package.json` や `backend/pyproject.toml` の常設依存には追加せず**、必要時にオンデマンドで実行する。

- **`ast-grep`（`--package=` 指定が必要）**:
  `@ast-grep/cli` は `sg` と `ast-grep` の 2 バイナリを含むため、必ず `--package` を明示する。
  ```powershell
  pnpm dlx --package=@ast-grep/cli ast-grep --version
  pnpm dlx --package=@ast-grep/cli ast-grep run --pattern '<検索パターン>' --rewrite '<置換パターン>' frontend/src
  ```
- **`ts-morph`（スクラッチディレクトリ等から実行）**:
  一時スクリプトをリポジトリ作業ツリー外（スクラッチディレクトリ等）に置き、`pnpm dlx --package=ts-morph` 等で実行して作業ツリーや `pnpm-lock.yaml` を汚さない。
- **`LibCST`（`backend/uv.lock` を書き換えない実行）**:
  `backend/` 配下で `uv run` を素実行すると `backend/uv.lock` が意図せず書き換わる場合があるため、必ず `uvx` を使う。
  ```powershell
  uvx --python 3.14 --from libcst python -c "import libcst; print(libcst.parse_module('x: int = 1').code)"
  ```

## 5. 実機環境・互換性確認メモ（2026-12-09 時点）

- **Frontend TypeScript**: `7.0.2` / `ts-morph@28.0.0`（`pnpm dlx` 取得確認済み）
- **Backend Python**: `3.14.9` / `LibCST`（`uvx --python 3.14 --from libcst` にて構文解析・復元動作確認済み）
- **`ast-grep`**: `@ast-grep/cli@0.51.3`（`pnpm dlx --package=@ast-grep/cli ast-grep` にて動作確認済み）
