# 02〜08領域の用語集とドメイン型の対応棚卸し

親 Issue #589 の準備4（[#593](https://github.com/SatohaCC/pharmacy-domain/issues/593)）の成果物です。領域の OKF 移行時に、用語集検査へ編入するドメインパッケージと、型を持たない Concept の扱いを判断できる一覧を用意します。用語集本体の移行、ドメイン型の新設・改名、用語集検査の対象追加は範囲外です。

## 現行の割当（確認）

- 共通用語集は `foundation/`、01-organization の用語集は `auth/`・`corporate/`・`store/`・`staff/`・`tenant_access/`・`facility_compliance/`・`medication_history/` を検査対象にしています。いずれも `backend/app/domain/` 配下です（[用語集と型の同期](../INDEX.md#用語集と型の同期) による）。
- 用語の分類は Python 型に対応する 4 分類（`Identifier` / `Primitive` / `VO` / `Entity`）と、型に対応しない用語（`Concept`）で切り分けます。追加・改名・削除時は同じ PR で用語集を更新します。

## 02〜08 の棚卸し表（AC-01）

02〜08 領域に対応する用語集は存在しません。ドメインパッケージは `medication_history/` が05の概念に対応しますが、現行の検査割当は01-organization用語集です（下表）。それ以外の領域に対応する既存パッケージはありません。移行時に新設・再割当てするパッケージは、下の分類基準に従って用語集へ編入します。

| 領域 | 対応する既存パッケージ・モジュール | 移行時に検査へ含める範囲 | 対象なしの理由 |
| --- | --- | --- | --- |
| 02-reference | なし | 移行時新設（医薬品・外部関係者の型） | 未実装 |
| 03-patient-coverage | なし | 移行時新設（患者・資格の型） | 未実装 |
| 04-prescription-dispensing | なし | 移行時新設（処方・調剤の型） | 未実装 |
| 05-pharmaceutical-care | `medication_history/`（現行の検査割当は01-organization用語集） | 所有先の整理後に05側へ割当て（01に残すか05へ移すかは領域別移行時に判断） | - |
| 06-home-care | なし | 移行時新設（在宅契約・訪問の型） | 未実装 |
| 07-reimbursement-billing | なし | 移行時新設（算定・請求の型） | 未実装 |
| 08-inventory-retail | なし | 移行時新設（在庫・物販の型） | 未実装 |

架空の型で未対応を埋めていません。対象の有無は `backend/app/domain/` の実ファイル照合で確認しました。`medication_history/` と05の対応は、01用語集の関連仕様に `05-pharmaceutical-care/medication-history.md` が挙がっていることで確認しました。

## 型と Concept の分類基準と例（AC-02）

基準は現行規則のまま使い、領域ごとに例外を作りません。新設する型は `entities.py`・`value_objects.py`・`primitives.py`・`identifiers.py` の標準モジュール名に従い、用語集の分類欄へ対応付けます。型に対応しない業務上の概念（運用区分・連携区分・集計観点等）は `Concept` とし、対応する型名欄は `-` のままにします。

既存の分類例（01-organization の用語集より、考え方の参照用）:

- 型: `QualificationKind` → `Primitive`、`StaffAppointment` → `Entity`（`staff/` の標準モジュール名で分類）。
- Concept: `かかりつけ`（対応する型なし、テナント単位の指導管理区分）、`テナント`（`TenantId` で識別されるが概念自体に型なし）。

## 領域横断の所有先（AC-01）

`medication_history/` は01用語集に割当てつつ05の概念（薬歴・イベント・追記訂正）に対応する既存の割当てで、移行時に所有先を整理します（05行）。それ以外の領域横断の該当はありません。移行時に横断型が生じた場合は次の規則で所有先を決め、複数領域に重複登録しません。

- 状態遷移とライフサイクルを持つ領域に置く（例: 契約・イベントの所有領域）。
- どこにも属さないものだけ `foundation` へ置く。

## 検証（AC-03）

現行の用語集、既存の型名・分類・検査対象に変更はありません。`pnpm check:docs-glossary` が通過します。
