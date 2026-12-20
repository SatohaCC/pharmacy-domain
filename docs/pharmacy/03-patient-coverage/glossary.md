---
type: Glossary
title: 患者・受給資格の用語集
description: 患者と受給資格（保険・公費・資格確認）の業務用語とドメイン型を対応付ける。
status: stable
tags: [03-patient-coverage, glossary]
sources:
  - resource: /glossary.md
---
# 患者・受給資格の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。患者の臨床情報（アレルギー歴・副作用歴・併用薬・生活習慣・疾患・検査値等）は構造化した型を持たず、頭書きフリーテキスト（[薬歴・服薬ケアの用語集](../05-pharmaceutical-care/glossary.md) の `ClinicalProfile`）へ記載する。

## 患者

[患者の仕様](patient.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 患者 | `Patient` | Planned | `-` | テナント内全店舗で共通に管理する一人の患者。別テナントの同一人物とは自動共有しない。 | 将来Entity。根拠: patient.md |
| 患者ID | `PatientId` | Planned | `-` | 内部患者ID。テナント内で患者を一意に識別する。 | 将来Identifier。薬歴患者ID（`CarePatientId`）と同一の内部患者IDとする（決定1）。レセコン共通患者番号とは別番号。型名は推測 |
| 外部患者番号対応 | `ExternalPatientMapping` | Planned | `-` | レセコン共通患者番号と内部患者IDの対応。店舗を番号の識別範囲に含めない。 | 将来Entity。内部患者ID（`PatientId`＝`CarePatientId`）とレセコン共通患者番号を区別する。根拠: patient.md |
| 患者氏名 | `PatientName` | Planned | `-` | 漢字・カナの対。処方箋・資格確認書等と一致させ、JAHIS／レセ電の文字制約を考慮する。 | 将来VO。型名は推測。根拠: patient.md、JAHIS 26-101 |
| 生年月日 | `BirthDate` | Planned | `-` | 患者の生年月日。西暦で保持し和暦変換できる。 | 将来Primitive。型名は推測。一覧検索キー |
| 性別 | `PatientSex` | Planned | `-` | 患者の性別。区分値はREレコード区分に合わせ、画面表示用の別区分は持たない。 | 将来VO。REレコードおよび薬学管理料通則の必須項目（決定5）。型名は推測 |
| 患者利用状態 | `PatientUsageStatus` | Planned | `-` | 利用中・転出・死亡等の患者の利用状態。 | 将来VO。型名は推測 |
| 緊急連絡先 | `EmergencyContact` | Planned | `-` | 緊急連絡先の氏名・続柄・電話番号。 | 将来VO。型名は推測 |
| 最終来局日 | `-` | Concept | `-` | 患者が最後に来局した日。全イベントを対象とする一覧表示用の導出値。 | 指導イベントには相談イベントも含む（決定6） |

## 受給資格

[受給資格の仕様](coverage.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 受給資格 | `-` | Concept | `-` | 医療保険・介護保険・公費負担医療等の費用負担条件の総称。 | スタッフ資格（`StaffQualification`）と区別する呼称 |
| 保険資格 | `InsuranceCoverage` | Planned | `-` | 患者の医療保険等の資格。保険種別・保険者番号・記号番号枝番・適用期間を持つ。 | 将来Entity。介護保険資格も含め、要介護度だけ別VO候補とする（決定7）。根拠: coverage.md、レセ電記録条件仕様 |
| 公費資格 | `PublicExpenseCoverage` | Planned | `-` | 患者の公費負担医療の受給資格。法別番号・負担者番号・受給者番号・優先順位・適用期間を持つ。 | 将来Entity。店舗が受ける公費指定（`PublicProgramDesignation`）と区別する |
| 保険種別 | `InsuranceKind` | Planned | `-` | 社保・国保・後期高齢・介護保険・労災・自賠責等の別。 | 将来VO。型名は推測。介護保険は `InsuranceCoverage` に含める（決定7） |
| 保険者番号 | `InsurerNumber` | Planned | `-` | 保険者を識別する番号（8桁／6桁）。 | 将来Primitive。型名は推測 |
| 記号・番号・枝番 | `InsuranceSymbolNumber` | Planned | `-` | 被保険者の記号・番号・枝番（2桁）。レセ電の形式制約と省略ルールに従う。 | 将来VO。型名は推測。後期高齢は記号・枝番なし |
| 本人・家族区分 | `InsuredPersonCategory` | Planned | `-` | 被保険者・被扶養者の別。調剤録の法定記載事項。 | 将来VO。型名は推測。根拠: 記載要領（推測） |
| 法別番号 | `PublicExpenseLawNumber` | Planned | `-` | 公費負担医療の制度を表す2桁の番号。 | 将来Primitive。型名は推測 |
| 公費負担者番号 | `PublicExpensePayerNumber` | Planned | `-` | 公費の負担者を識別する8桁の番号。 | 将来Primitive。型名は推測。店舗の公費指定番号と区別する |
| 受給者番号 | `PublicExpenseRecipientNumber` | Planned | `-` | 公費の受給者を識別する7桁以内の番号。 | 将来Primitive。型名は推測 |
| 公費優先順位 | `PublicExpensePriority` | Planned | `-` | 第1〜第4公費の併用順序。KOレコードの記録順。 | 将来VO。型名は推測 |
| 限度額・特例情報 | `CopaymentLimit` | Planned | `-` | 限度額適用認定区分・特定疾病療養受療証・窓口負担額区分等と適用期間。 | 将来VO。根拠: coverage.md |
| 資格確認記録 | `EligibilityVerification` | Planned | `-` | 資格確認の方法・日時・確認者・確認後情報・処方箋記載との一致結果の記録。 | 将来Entity。出典はオンライン資格確認の資料（reference manifest 登録名 `online-eligibility-vendor-guide`、決定8） |
| 資格確認方法 | `EligibilityVerificationMethod` | Planned | `-` | マイナ保険証・資格確認書・災害時医療情報閲覧・目視等の別。 | 将来VO。型名は推測。出典はオンライン資格確認の資料（決定8） |
| 資格適用セット | `CoverageSnapshot` | Planned | `-` | 調剤日時点で使用すると確定した保険＋公費の組み合わせ。 | 将来VO。参照系スライスでは表示のみで、確定操作は対象外 |
