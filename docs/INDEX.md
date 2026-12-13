# 薬局ドメイン文書への案内

このファイルは手書きの上位ルーティング表であり、OKF バンドル（`docs/pharmacy/`）の索引ではありません。バンドルの入口は [薬局ドメイン索引](pharmacy/index.md) です。

## 作業別の参照順

| 作業 | 参照順 |
| --- | --- |
| 店舗の登録・開設者切替・閉店 | [組織・基盤の索引](pharmacy/01-organization/index.md) → [ユースケース索引](pharmacy/01-organization/use-cases/index.md) → [店舗ライフサイクル](pharmacy/01-organization/use-cases/store-lifecycle.md) → `sources` の参照先と[組織・基盤の用語集](pharmacy/01-organization/glossary.md) |
| 組織・基盤のモデル変更（法人・店舗・スタッフ・認証・テナント・施設基準） | [組織・基盤の索引](pharmacy/01-organization/index.md) → 対象の DomainModel → [用語・履歴と領域間の受け渡し](pharmacy/01-organization/organization-contracts.md) |
| 業務用語・型名の確認や変更 | [共通用語集](pharmacy/glossary.md) → [組織・基盤の用語集](pharmacy/01-organization/glossary.md) → 対象仕様 |
| 全体業務フローの変更 | [全体業務フロー](pharmacy/workflow.md) → 関連領域の README（下表） |
| 領域横断の用語・履歴ルールの変更 | [用語・履歴と領域間の受け渡し](pharmacy/01-organization/organization-contracts.md) |

## 領域別の案内（移行対象外）

02〜08 は Phase 1 の OKF 移行対象ではなく、既存 README へ案内します。

| 領域 | README |
| --- | --- |
| 02 マスタ・外部参照 | [02-reference/README.md](pharmacy/02-reference/README.md) |
| 03 患者・受給資格 | [03-patient-coverage/README.md](pharmacy/03-patient-coverage/README.md) |
| 04 処方・調剤 | [04-prescription-dispensing/README.md](pharmacy/04-prescription-dispensing/README.md) |
| 05 服薬持続・薬歴・継続ケア | [05-pharmaceutical-care/README.md](pharmacy/05-pharmaceutical-care/README.md) |
| 06 在宅医療・訪問契約 | [06-home-care/README.md](pharmacy/06-home-care/README.md) |
| 07 算定・会計・請求 | [07-reimbursement-billing/README.md](pharmacy/07-reimbursement-billing/README.md) |
| 08 在庫・物販 | [08-inventory-retail/README.md](pharmacy/08-inventory-retail/README.md) |

## 除外対象

- `docs/pharmacy/discussion-log.md` と `docs/pharmacy/**/*.html`（図解）: ユーザーが明示した場合にのみ読みます。通常の参照順には含めません。
- 02〜08 の個別仕様（`*.md`）: Phase 1 の OKF 検査対象ではなく、上表の README から案内します。
- `docs/pharmacy/01-organization/organization.md`、`docs/pharmacy/01-organization/cross-cutting-issues.md`、`docs/pharmacy/01-organization/doc-impl-gap-review.md`、`docs/pharmacy/domain-candidates.md`、`docs/pharmacy/domain-overview.md`、`docs/pharmacy/external-integration.md`: Phase 1 の移行対象外です。

## 正本の区別

- フロントマターを持つ移行対象文書（`type`・`title`・`description`・`status`）が正本です。索引は `pnpm gen:docs-index` で生成します（`docs/pharmacy/index.md`、`docs/pharmacy/01-organization/index.md`、`docs/pharmacy/01-organization/use-cases/index.md`。直接編集しません）。
- README 群は案内であり、正本ではありません。
- 移行対象文書の一覧は `scripts/docs-okf.mts` の `TARGET_DOCS` を正とします。

## 機械規則（検査・生成）

- `type` は DomainModel / DomainContract / Workflow / Glossary / UseCase の5種、`title` と1文の `description`、`status`（stable / draft / deprecated）はいずれも必須です。
- `sources[].resource`: 先頭 `/` はバンドルルート `docs/pharmacy/` 起点、相対参照は対象ファイルのディレクトリ起点です。いずれもバンドル外（symlink 経由を含む）を指す参照は拒否します。完全な URL は外部資料としてそのまま受け入れます。URL を持たない外部資料名（例: 外部カタログの名称）は、スラッシュも拡張子も含まない名前として識別し、受け入れます。パスらしく見える参照（スラッシュ・拡張子を含む不在参照）はエラーです。
- `x-pharmacy-code-refs`: リポジトリルート起点のローカルファイルのみを指せます（先頭 `/` は取り除きます）。URL や外部資料名は使えません。
- 日時（`generated.at`・`verified[].at`・`stale_after`）は時差付き RFC 3339 でなければなりません（日付のみ・時差なしは拒否します）。
- 検査: `pnpm check:docs-okf`（メタデータと参照）、`pnpm check:docs-index`（索引の鮮度のみ。差分があれば非ゼロ終了し、書き換えません）、`pnpm check:docs-glossary`（用語集とドメイン型）、これらをまとめる `pnpm check:docs`。生成: `pnpm gen:docs-index`。

## 用語集と型の同期

- 共通用語集は `foundation/`、組織・基盤の用語集は `auth/`・`corporate/`・`store/`・`staff/`・`tenant_access/` の公開対象型を扱います。モジュール列は `backend/app/domain/` からの相対パスです。
- 標準モジュールの分類は `entities.py` が Entity、`value_objects.py` が VO、`primitives.py` が Primitive、`identifiers.py` が Identifier です。履歴・就任など複数の種類を含む補助モジュールと `JobTitleName` は [検査スクリプト](../scripts/check-glossary-sync.py) の型単位の分類を参照します。
- 対象6パッケージで公開クラスを追加した場合は、分類の指定と用語表への登録を確認し、索引を再生成します。非公開クラス、抽象メソッドの定義を持つ型、リポジトリの Protocol、例外モジュールのエラー型を除外します。用語表の前後は空行で区切ります。共通基盤では、抽象型の `DomainPrimitive` と具象の共通基底も記載します。型エイリアス・関数・定数はクラス照合の対象外です。
- 未実装の型は Planned として記載します。ドメイン内にその型名の公開クラスが追加されると、実装済み分類への更新が必要です。

## ユースケースの記載

- `use-cases/` の文書は `TARGET_DOCS` に登録し、`type: UseCase` を指定します。事前条件・認可境界、基本フロー / 例外・拒否フロー、受入条件（AC）と検証マッピングを記載します。
- AC 表は「AC ID / 観点 / 条件（Given / When） / 観測可能な結果（Then） / 推奨テストレベル」の5列です。AC ID は文書内で一意にし、その下の AC–TC 対応表で「AC ID / TC ID / テストファイル・ケース名 / 検証状態」を対応付けます。
- `stable` と `deprecated` には `x-pharmacy-code-refs` を1件以上記載します。`draft` も参照を記載した場合はリンク切れを検査します。
