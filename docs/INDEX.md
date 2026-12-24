# 薬局ドメイン文書への案内

このファイルは手書きの上位ルーティング表であり、OKF バンドル（`docs/pharmacy/`）の索引ではありません。バンドルの入口は [薬局ドメイン索引](pharmacy/index.md) です。

## 作業別の参照順

| 作業 | 参照順 |
| --- | --- |
| E2E で確認するユースケース | [ユースケース一覧](usecase-catalog.md) → 対応するテスト・業務仕様 |
| 仕様と実装のずれ検出の試行（準備2） | [試行記録](okf-tenant-access-pilot.md) → 契約表・試行結果・準備6への採否 |
| 領域間の依存方向の設計（準備3） | [設計文書](okf-context-dependencies.md) → 許可方向・双方向の整理・編入手順 |
| 02〜08領域の用語集棚卸し（準備4） | [棚卸し表](okf-glossary-inventory.md) → 領域別の対象有無・分類基準・横断型の所有先 |
| OKF移行の単位・順序と並行開発（準備5） | [移行計画](okf-migration-plan.md) → 移行単位・領域順序・並行時の進め方 |
| 移行の完了条件と進捗の確認（準備6） | [進捗文書](okf-migration-progress.md) → 完了条件・領域別の件数・未完了理由 |
| 公的根拠資料の引用（#601） | [根拠資料の一覧](reference/manifest.yaml) → 登録名・版・ハッシュ・入手先 |
| 組織・基盤のモデル変更（法人・店舗・スタッフ・認証・テナント・施設基準） | [組織・基盤の索引](pharmacy/01-organization/index.md) → 対象の DomainModel → [用語・履歴と領域間の受け渡し](pharmacy/01-organization/organization-contracts.md) |
| 業務用語・型名の確認や変更 | [共通用語集](pharmacy/glossary.md) → 領域用語集（[組織・基盤](pharmacy/01-organization/glossary.md)・[医薬品・チェック基盤](pharmacy/02-reference/glossary.md)・[患者・受給資格](pharmacy/03-patient-coverage/glossary.md)・[処方・調剤](pharmacy/04-prescription-dispensing/glossary.md)・[薬歴・服薬ケア](pharmacy/05-pharmaceutical-care/glossary.md)・[在宅医療・訪問契約](pharmacy/06-home-care/glossary.md)・[算定・会計・請求](pharmacy/07-reimbursement-billing/glossary.md)・[在庫・物販](pharmacy/08-inventory-retail/glossary.md)） → 対象仕様 |
| 全体業務フローの変更 | [全体業務フロー](pharmacy/workflow.md) → 関連領域の README（下表） |
| 領域横断の用語・履歴ルールの変更 | [用語・履歴と領域間の受け渡し](pharmacy/01-organization/organization-contracts.md) |

[ユースケース一覧](usecase-catalog.md) は、`frontend/e2e/` の実行対象テストにある対応注記から `pnpm gen:usecase-catalog` で生成します。`pnpm check:usecase-catalog` は出力を変更せずに鮮度を検査し、CI の `pnpm check:docs` でも実行します。上の用途別案内にあった法人・店舗・スタッフのユースケース入口は一覧に統合しました。業務上の意図・禁止事項やモデルへの参照は、[法人](pharmacy/01-organization/use-cases/01-corporation/index.md)・[店舗](pharmacy/01-organization/use-cases/02-store/index.md)・[スタッフ](pharmacy/01-organization/use-cases/03-staff/index.md)の領域別索引から各 UseCase 本文を参照してください。入力方針と今回の試行範囲は [#543](https://github.com/SatohaCC/pharmacy-domain/issues/543) と [#584](https://github.com/SatohaCC/pharmacy-domain/issues/584) を参照してください。

[試行記録](okf-tenant-access-pilot.md) は、tenant-access の認可・状態遷移・エラーコード各2件で契約表照合・コード参照・LLMレビューを試した結果です。再試行は `pnpm trial:tenant-access-pilot` で行います。詳細は [#591](https://github.com/SatohaCC/pharmacy-domain/issues/591) を参照してください。

[設計文書](okf-context-dependencies.md) は、02〜08 の `sources` が領域をまたぐ場合の許可方向と既存検査への編入手順です。詳細は [#592](https://github.com/SatohaCC/pharmacy-domain/issues/592) を参照してください。

[棚卸し表](okf-glossary-inventory.md) は、02〜08 領域のドメインパッケージと用語集の対応有無、型と Concept の分類基準、領域横断型の所有先ルールです。詳細は [#593](https://github.com/SatohaCC/pharmacy-domain/issues/593) を参照してください。

[移行計画](okf-migration-plan.md) は、02〜08 の移行単位・順序と並行開発時の進め方です。詳細は [#594](https://github.com/SatohaCC/pharmacy-domain/issues/594) を参照してください。

[進捗文書](okf-migration-progress.md) は、`.agents/skills/docs-maintenance/scripts/okf-migration-targets.json` の登録一覧から `pnpm gen:okf-migration-progress` で生成する、02〜08 の移行完了条件と領域別の進捗です。`pnpm check:okf-migration-progress` は出力を変更せずに鮮度を検査し、CI の `pnpm check:docs` でも実行します。詳細は [#595](https://github.com/SatohaCC/pharmacy-domain/issues/595) を参照してください。

[根拠資料の一覧](reference/manifest.yaml) は、発行元・文書名・版・取得日・SHA-256・入手先URLを管理する正本です（直接編集して登録・更新します）。本文から引用するときは `[表示](reference:<登録名>)` と書き、版の表示が必要な場合は `[表示](reference:<登録名> "版など")` のように末尾へタイトルを付けることができます。`pnpm check:reference-manifest` が必須項目・形式・ハッシュ一致（ローカルにPDFがある場合）・未登録PDF・Git管理下PDF・未登録の引用名を検査します。PDF本体はリポジトリに入れず、各環境で必要に応じてダウンロードします（ダウンロード済みであることを前提・必須条件にはしません）。SHA-256 は各環境でダウンロードしたPDFが登録時点の資料と同一かを確認するために記録し、原典の改版を確認した場合は `manifest.yaml` の版・取得日・SHA-256 を直接更新します。詳細は [#601](https://github.com/SatohaCC/pharmacy-domain/issues/601) と [#654](https://github.com/SatohaCC/pharmacy-domain/issues/654) を参照してください。

## 領域別の案内（移行対象外）

02〜08 の個別仕様（19 文書）は Phase 1 の OKF 移行対象ではなく、既存 README へ案内します（各領域の用語集 `glossary.md` は OKF 索引へ編入済み）。

| 領域 | README |
| --- | --- |
| 02 マスタ・外部参照 | [02-reference/README.md](pharmacy/02-reference/README.md) |
| 03 患者・受給資格 | [03-patient-coverage/README.md](pharmacy/03-patient-coverage/README.md) |
| 04 処方・調剤 | [04-prescription-dispensing/README.md](pharmacy/04-prescription-dispensing/README.md) |
| 05 服薬指導・薬歴・継続ケア | [05-pharmaceutical-care/README.md](pharmacy/05-pharmaceutical-care/README.md) |
| 06 在宅医療・訪問契約 | [06-home-care/README.md](pharmacy/06-home-care/README.md) |
| 07 算定・会計・請求 | [07-reimbursement-billing/README.md](pharmacy/07-reimbursement-billing/README.md) |
| 08 在庫・物販 | [08-inventory-retail/README.md](pharmacy/08-inventory-retail/README.md) |

## 除外対象

- `docs/pharmacy/discussion-log.md` と `docs/pharmacy/**/*.html`（図解）: ユーザーが明示した場合にのみ読みます。通常の参照順には含めません。
- 02〜08 の個別仕様（`*.md`）: Phase 1 の OKF 検査対象ではなく、上表の README から案内します。
- `docs/pharmacy/01-organization/organization.md`、`docs/pharmacy/01-organization/cross-cutting-issues.md`、`docs/pharmacy/01-organization/doc-impl-gap-review.md`、`docs/pharmacy/domain-candidates.md`、`docs/pharmacy/domain-overview.md`、`docs/pharmacy/external-integration.md`: Phase 1 の移行対象外です。

## 正本の区別

- フロントマターを持つ移行対象文書（`type`・`title`・`description`・`status`）が正本です。バンドル、組織・基盤、ユースケースの索引（領域別の子索引を含む）は `pnpm gen:docs-index` で生成します。索引は直接編集しません。
- README 群は案内であり、正本ではありません。
- 移行対象文書の一覧は `.agents/skills/docs-maintenance/scripts/docs-okf.mts` の `TARGET_DOCS` を正とします。

## 機械規則（検査・生成）

- `type` は DomainModel / DomainContract / Workflow / Glossary / UseCase の5種、`title` と1文の `description`、`status`（stable / draft / deprecated）はいずれも必須です。
- `sources[].resource`: 先頭 `/` はバンドルルート `docs/pharmacy/` 起点、相対参照は対象ファイルのディレクトリ起点です。いずれもバンドル外（symlink 経由を含む）を指す参照は拒否します。完全な URL は外部資料としてそのまま受け入れます。URL を持たない外部資料名（例: 外部カタログの名称）は、スラッシュも拡張子も含まない名前として識別し、受け入れます。パスらしく見える参照（スラッシュ・拡張子を含む不在参照）はエラーです。
- `sources` の内部参照は根拠の依存方向（Glossary → DomainModel → UseCase）および領域間の依存方向（`ALLOWED_CONTEXT_DEPENDENCIES`: まず `01-organization` を最上流とし、他領域 `02〜08` への `sources` 参照を禁止）に従います。共通用語集は内部参照を持たず、各領域（01〜08）の用語集は共通用語集のみ、DomainContract は Glossary のみ、DomainModel は Glossary・DomainContract・別の DomainModel、UseCase は DomainModel・DomainContract を参照できます（`pnpm check:docs` で検査します）。参照の循環と自己参照は表記の違いによらず検出します。安定版 UseCase は DomainModel への参照を1件以上持ち、draft は根拠未確定でも作成できますが、記載した内部参照には同じ方向検査を適用します。
- `01-organization` 配下の登録文書は、本文中の内部 Markdown リンクの実在（リンク切れ）と、UseCase 本文から DomainModel / DomainContract への参照が `sources` にも記載されていることを `pnpm check:docs` で検査します。外部資料と DomainModel 等の本文案内リンクは方向検査の対象外です。
- `01-organization` 配下の移行対象外文書（`organization.md`・`cross-cutting-issues.md`・`doc-impl-gap-review.md`）は `.agents/skills/docs-maintenance/scripts/docs-okf.mts` の `EXCLUDED_01_ORG_DOCS` で明示管理し、それ以外の未登録 `.md` 追加はフロントマターの有無にかかわらず検出します。`Workflow` と 02〜08 の個別仕様の移行は後続フェーズに委ね、新領域に着手するタイミングで順次 `TARGET_DOCS` と `ALLOWED_CONTEXT_DEPENDENCIES` へ編入します。
- 日時（`generated.at`・`verified[].at`・`stale_after`）は時差付き RFC 3339 でなければなりません（日付のみ・時差なしは拒否します）。
- 検査: `pnpm check:docs-okf`（メタデータと参照）、`pnpm check:docs-index`（索引の鮮度のみ。差分があれば非ゼロ終了し、書き換えません）、`pnpm check:docs-glossary`（用語集とドメイン型）、これらをまとめる `pnpm check:docs`。生成: `pnpm gen:docs-index`。

## 用語集と型の同期

### 分類の使い分け（型がある 4 分類 vs クラスを作らない Concept）

用語集の分類は、Python に専用ドメインクラスが存在する 4 分類（`Identifier` / `Primitive` / `VO` / `Entity`）と、独立クラスを作らない業務語（`Concept`）で切り分けます。

| 分類 | Python の専用クラス | 役割 | 例 |
| --- | --- | --- | --- |
| `Identifier` | あり（`identifiers.py`） | ID 専用の型 | `CorporationId`, `StoreId`, `TenantId` |
| `Primitive` | あり（`primitives.py`） | 単一の値（文字列・数値・日時等）に制約を付けた最小の型 | `CorporationName`, `UserEmail`, `AwareDatetime` |
| `VO` | あり（`value_objects.py`） | 複数の値・期間・列挙を束ねた不変の値型 | `EffectiveDateRange`, `StoreSnapshot`, `RoleName` |
| `Entity` | あり（`entities.py`） | ID で識別され状態遷移するモデル | `Corporation`, `User`, `GroupAssessment` |
| `Concept` | なし | 独立クラスにしない業務上の役割・導出結果・総称・境界ルール | 開設者、薬局名、利用可能店舗、法定・責任者ポスト就任 |

- **`Concept` の線引き**: 独立したドメインクラスを作ると過剰モデリングになる「役割（ロール）」「導出結果」「複数モデルの総称」「期間や境界の約束事」だけを `Concept` に置きます。すでに 1 対 1 のドメイン型が存在する項目は該当する型分類（`Entity` / `VO` / `Primitive` / `Identifier`）へ記載し、今後型を作る予定の項目は `Planned` とします。

### 同期・検査ルール

- 共通用語集は `foundation/`、組織・基盤の用語集は `auth/`・`corporate/`・`store/`・`staff/`・`tenant_access/`・`facility_compliance/`・`medication_history/` の公開対象型を扱います。モジュール列は `backend/app/domain/` からの相対パスです。
- 標準モジュールの分類は `entities.py` が Entity、`value_objects.py` が VO、`primitives.py` が Primitive、`identifiers.py` が Identifier です。履歴・就任など複数の種類を含む補助モジュールと `JobTitleName` は [検査スクリプト](../scripts/check-glossary-sync.py) の型単位の分類を参照します。
- 対象7パッケージで公開クラスを追加した場合は、分類の指定と用語表への登録を確認し、索引を再生成します。非公開クラス、抽象メソッドの定義を持つ型、リポジトリの Protocol、例外モジュールのエラー型を除外します。用語表の前後は空行で区切ります。共通基盤では、抽象型の `DomainPrimitive` と具象の共通基底も記載します。型エイリアス・関数・定数はクラス照合の対象外です。
- 実装済みの Entity・VO・Primitive・Identifier の「型名」には、指定モジュールの Python クラス名をそのまま記載します。`pnpm check:docs-glossary` で型名・モジュール・分類を実装と突合します。
- 実装済みの Concept は型名を `-` とし、モジュール欄に `domain/<領域>/<モジュール>.py::型.メンバー` の形式で、意味を担う実装を記載します。`backend/app/` の `domain/` と `application/` が対象で、モジュール直下の関数・型と、クラス直下のメソッド・属性を参照できます。呼称として使う Concept はモジュール欄に `呼称`、展開前の項目には `-` を記載します。
- ユースケースに用語一覧は必須としません。意味の説明が必要な場合は、本文から用語集を参照します。用語集の型名・実装参照・共有列挙値の検査は維持します。
- 業務語やその実装を追加・改名・削除するときは、用語集と関連テストを同じ PR で更新します。
- 同じ値を共有する列挙は、用語集の `## 共有する列挙値` で、2つのコード参照をそれぞれバッククォートで囲み、`=` で結んだ箇条書きにします。検査は文字列リテラルの集合を比較します。
- 未実装の型は Planned として記載します。ドメイン内にその型名の公開クラスが追加されると、実装済み分類への更新が必要です。

## 仕様を先に記載する

- 業務上の用語、操作、認可と期待結果を変更する場合は、先に用語集・ユースケース・関連するドメイン仕様を更新します。受入条件からテストを設計し、仕様に沿って実装します。
- 実装前の用語は、型を作ることが決まっていれば `Planned`、業務上の呼称なら `Concept` として記載します。実装後に実際のクラス名と分類を反映します。
- 実装前のユースケースは `draft` にし、操作主体、前提と認可、基本・拒否フロー、受入条件を記載します。合意した受入条件を実装の基準にします。実装と検証が揃ったら `stable` にします。受け入れ条件とテストの対応は開発側で管理し、テストからユースケースを参照します。

## ユースケースの記載

- 主アクターにはシステム上の認可区分を記載します。業務上の責任者も関わる場合は、認可区分と責任者の役割を併記します。区分の名称は [組織・基盤の用語集](pharmacy/01-organization/glossary.md) と [テナント・アクセス管理](pharmacy/01-organization/tenant-access.md) を参照します。
- ユースケースは `use-cases/` 配下の `01-corporation`（法人）、`02-store`（店舗）、`03-staff`（スタッフ）に配置します。操作文書からは `sources` のドメイン仕様を参照します。
- 1文書に、利用者またはベンダースタッフが一つの業務結果を得る操作を記載します。タイトルは「新しい店舗を登録する」のように利用者の言葉で操作を表し、冒頭に誰が、何をきっかけに、何を完了するかを示します。画面・API は操作の入口として記載します。

- `use-cases/` の文書は `TARGET_DOCS` に登録し、`type: UseCase` を指定します。事前条件・認可境界、基本フロー / 例外・拒否フロー、受入条件を記載します。
- 受入条件には、業務上の期待結果を自然文・箇条書き・表のいずれかで記載します（必須）。AC ID や固定形式の表は必須としません。テストファイル・ケース名・検証状態はユースケースに記載せず、開発側で管理します。
- テストからユースケースへの参照は、テスト直前に連続するブロックコメントに `対応ユースケース:` 行と文書のリポジトリ相対パスの箇条書きで記載します（1テストで複数文書を検証する場合は複数行）。対応粒度は文書単位とします。
- ヘルスチェックなど業務対象外のテストには文書参照を要求しません。
- 上記参照の対応は `pnpm check:docs` の検査（`.agents/skills/docs-maintenance/scripts/check-usecase-e2e-coverage.mts`）で検証します。`type: UseCase` かつ `status: stable` の全文書に、スキップされていない実行対象E2Eが1件以上結びついていることと、参照先の実在を検査します。対象はCIでDBを伴って実行されるPlaywrightプロジェクト（bootstrap・chromium）に沿い、`health`と`corporation-filters`を除く `frontend/e2e/*.spec.ts` です。アサーションの妥当性はレビューで確認し、この検査は参照と実行対象の存在のみを保証します。
