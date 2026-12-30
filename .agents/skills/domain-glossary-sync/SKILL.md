---
name: domain-glossary-sync
description: 薬局ドメインの業務用語や型を追加・改名・削除するときに、参照資料から実装までの整合と型の配置を確認するために使う。
---

# 用語集とドメイン型の同期

## 参照順と配置

業務用語や型を変更するときは、参照資料 → 共通・領域用語集 → UseCase → ドメイン層の順に照合する。参照資料の登録先、用語集と型の同期条件、仕様を先に記載する手順は [docs/INDEX.md](../../../docs/INDEX.md) に従う。

実装済みの型は、Entity を `entities.py`、VO を `value_objects.py`、Primitive を `primitives.py`、Identifier を `identifiers.py` に置く。コンテキストごとの標準7ファイルと `__init__.py` の構成は [Backend 設計ルール §5](../ddd-onion-bestpractices/references/backend-architecture.md#5-ドメイン層の標準ファイル構成正本) に従う。型を追加・改名・削除したら、同じ変更で対応する用語集を更新し、関連テストも同じ PR で更新したうえで、`pnpm gen:docs-index` で索引を再生成する。

## 自動検査

配置と同期の違反は CI（層6）と回帰テスト（層3）で自動検出する。

- ファイル名と階層は [配置検査](../../../.agents/skills/domain-glossary-sync/scripts/check-store-domain-layout.mts) が `backend/app/domain` 配下の Python ファイルを再帰走査し、`ALLOWED_DOMAIN_FILES` に基づいて標準外の配置を違反にする。回帰テストは [配置検査のテスト](../../../.agents/skills/domain-glossary-sync/scripts/check-store-domain-layout.test.mts) にあり、[CI](../../../.github/workflows/ci.yml) の `pnpm test` から `pnpm test:scripts` 経由で実行される。
- 用語集の実装済み分類は [同期検査](../../../.agents/skills/domain-glossary-sync/scripts/check-glossary-sync.py) が型名・モジュール・分類を実装と突合する。実行コマンドは `pnpm check:docs-glossary`、回帰テストは [同期検査のテスト](../../../backend/tests/test_check_glossary_sync.py) を参照する。

## 禁止事項

- 配置例外を許す `CLASSIFICATIONS` を復活させず、新たな配置例外・一時免除も設けない。
- 標準名を揃えるためだけの空ファイルを作らない。
- `Planned` / `Concept` を実装済み型の配置検査に含めない。既存の存在・参照検査を適用する。
- `index.md` などの生成物を直接編集しない。

## 検証コマンド

| コマンド | 検証内容 |
| --- | --- |
| `pnpm check:docs-glossary` | 用語集と実装の同期 |
| `pnpm check:docs` | 用語集を含む文書の整合と生成物の鮮度 |
| `pnpm test:scripts` | ドメイン配置検査を含むスクリプトの回帰テスト |
| `pnpm check` | 配置検査と文書検査を含むリポジトリ全体の静的検査 |
