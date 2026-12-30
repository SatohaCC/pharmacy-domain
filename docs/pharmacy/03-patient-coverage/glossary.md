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

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。患者の臨床情報（アレルギー歴・副作用歴・併用薬・生活習慣・疾患等）は頭書き（[薬歴・服薬ケアの用語集](../05-pharmaceutical-care/glossary.md) の `ClinicalProfile`）へ記載し、構造化した検査値は同用語集の `LabResult`（`medication_history/entities.py`）で管理する。

## 患者

[患者の仕様](patient.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 患者 | `Patient` | Planned | `-` | テナント内全店舗で共通に管理する一人の患者。別テナントの同一人物とは自動共有しない。 | 将来Entity。根拠: patient.md |
| 患者ID | `PatientId` | Planned | `-` | 内部患者ID。テナント内で患者を一意に識別する。 | 将来Identifier。薬歴患者ID（`CarePatientId`）と同一の内部患者IDとする（決定1）。レセコン共通患者番号とは別番号。型名は推測 |
| 外部患者番号対応 | `ExternalPatientMapping` | Planned | `-` | レセコン共通患者番号と内部患者IDの対応。店舗を番号の識別範囲に含めない。 | 将来Entity。内部患者ID（`PatientId`＝`CarePatientId`）とレセコン共通患者番号を区別する。根拠: patient.md |
| 患者氏名 | `PatientName` | Planned | `-` | 漢字・カナの対。処方箋・資格確認書等と一致させ、JAHIS／レセ電の文字制約を考慮する。 | 将来VO。型名は推測。根拠: patient.md、JAHIS 26-101 |
| 生年月日 | `BirthDate` | Planned | `-` | 患者の生年月日。西暦で保持し和暦変換できる。 | 将来Primitive。型名は推測。一覧検索キー |
| 性別 | `-` | Concept | `-` | 患者の性別。区分値はREレコード区分に合わせ、画面表示用の別区分は持たない。 | 現行実装は [薬歴・服薬ケアの用語集](../05-pharmaceutical-care/glossary.md) の `PatientSex`（`medication_history/value_objects.py`、REレコード区分 `1`/`2`/未設定と対応）。患者コンテキスト移管時に再整理（決定5） |
| 患者利用状態 | `PatientUsageStatus` | Planned | `-` | 利用中・転出・死亡等の患者の利用状態。 | 将来VO。型名は推測 |
| 緊急連絡先 | `EmergencyContact` | Planned | `-` | 緊急連絡先の氏名・続柄・電話番号。 | 将来VO。型名は推測 |
| 最終来局日 | `-` | Concept | `-` | 患者が最後に来局した日。全イベントを対象とする一覧表示用の導出値。 | 指導イベントには相談イベントも含む（決定6） |
| 患者住所 | `PatientAddress` | Planned | `-` | 患者の住所・郵便番号。薬歴基礎情報の必須項目であり、麻薬処方箋の法定記載事項。 | 将来VO。型名は推測。根拠: `chouzai-tensuuhyou-jikou-r8` 通則(4)ア p.19、麻薬及び向精神薬取締法第27条第6項・同施行規則第9条の3第1号、不詳請求 `TK` 830000505/830000506（`rece-denpyo-tebiki-chouzai-r8-10` p.16-17） |
| 照会番号 | `EligibilityInquiryNumber` | Planned | `-` | オンライン資格確認等システムで医療機関コードと組にして患者紐付けに用いる最大50文字の任意番号。 | 将来Primitive。型名は推測。根拠: `online-eligibility-vendor-guide` 表1.2-2 p.13・p.31-32 |
| 家族関係 | `PatientFamilyRelation` | Planned | `-` | 自局患者同士の続柄・同居/別居区分・期間。在宅単一建物診療患者1人特例の判定材料。 | 将来EntityまたはVO。重複統合の親患者・子患者や薬歴閲覧権限・代理同意とは別概念。根拠: `patient.md`、`chouzai-tensuuhyou-jikou-r8` 区分15 1(12) p.47 |
| 家族連絡先 | `PatientFamilyContact` | Planned | `-` | 患者外の家族・介護者・キーパーソンの氏名・続柄・連絡先・役割（緊急連絡先・主介護者・代理受取・在宅立会者等）。 | 将来EntityまたはVO。既存 `緊急連絡先`（`EmergencyContact`：患者基本属性）より広い患者外キーパーソンであり将来統合検討可。処方箋なしの架空患者として登録しない。根拠: `patient.md` |
| 患者統合（親患者・子患者） | `-` | Concept | `-` | M&A等で重複取り込みされた同一人物を非破壊で統合・分離する際の業務行為と役割（親＝統合先・子＝統合元）。 | 統合上の役割であり、家族関係（`PatientFamilyRelation`）とは別概念。根拠: `patient.md` |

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
| 本人・家族区分 | `InsuredPersonCategory` | Planned | `-` | 被保険者・被扶養者の別。保険調剤録の通知記載事項および調剤報酬明細書「本人・家族」欄・レセプト種別コードの区分。 | 将来VO。型名は推測。根拠: 令和2年11月10日保医発1110第1号（`hoken-chouzai-rikai-r8` p.18）、`seikyu-kisei-yoryo-r8` p.93、`rece-denpyo-tebiki-chouzai-r8-10` 別表5 p.124 |
| 法別番号 | `PublicExpenseLawNumber` | Planned | `-` | 公費負担医療の制度を表す2桁の番号（公費負担者番号の先頭2桁）。 | 将来Primitive。型名は推測。記載要領別添2別表1（`seikyu-kisei-yoryo-r8` p.309-311）では社会保険制度側にも2桁の法別番号が定義されているため混同注意（本型は公費専用） |
| 公費負担者番号 | `PublicExpensePayerNumber` | Planned | `-` | 公費の負担者を識別する8桁の番号。 | 将来Primitive。型名は推測。店舗の公費指定番号と区別する |
| 受給者番号 | `PublicExpenseRecipientNumber` | Planned | `-` | 公費の受給者を識別する7桁以内の番号。 | 将来Primitive。型名は推測 |
| 公費優先順位 | `PublicExpensePriority` | Planned | `-` | 第1〜第4公費の併用順序。KOレコードの記録順。 | 将来VO。型名は推測 |
| 限度額・特例情報 | `CopaymentLimit` | Planned | `-` | 限度額適用認定区分・特定疾病療養受療証・窓口負担額区分等と適用期間。 | 将来VO。根拠: coverage.md |
| 資格確認記録 | `EligibilityVerification` | Planned | `-` | 資格確認の方法・日時・確認者・確認後情報・処方箋記載との一致結果の記録。 | 将来Entity。出典はオンライン資格確認の資料（reference manifest 登録名 `online-eligibility-vendor-guide`、決定8） |
| 資格確認方法 | `EligibilityVerificationMethod` | Planned | `-` | マイナ保険証（実物・スマートフォン）・資格確認書・居宅同意取得型・目視確認モード・資格情報のお知らせ併用・被保険者資格申立書（不詳請求）等の別。 | 将来VO。型名は推測。「災害時医療情報閲覧」は確認方法ではなく閲覧機能として区別する。根拠: `online-eligibility-madoguchi-guide` p.5, p.16、`myna-shikakukakuninsho-2026-08` p.17, p.19、`rece-denpyo-tebiki-chouzai-r8-10` p.16-17、薬担規則第3条（決定8） |
| 資格適用セット | `CoverageSnapshot` | Planned | `-` | 調剤日時点で使用すると確定した保険＋公費の組み合わせ。 | 将来VO。参照系スライスでは表示のみで、確定操作は対象外 |
| 要介護度 | `CareLevel` | Planned | `-` | 介護保険の要支援・要介護区分。医療保険と介護保険の給付調整（居宅療養管理指導の優先判定等）に用いる。 | 将来VO。03受給資格側へ配置（`coverage.md`・#649決定7・#651 03該当分置き換え）。根拠: 健康保険法第55条第3項・介護調整告示、`hoken-chouzai-rikai-r8` Ⅳ.4 p.90-91 |
| 一部負担割合（負担区分特記） | `CopaymentRatio` | Planned | `-` | 年齢・所得区分に応じた法定の一部負担割合（1〜3割）と年齢所得区分特記（`6歳`/`高一`/`高7`/`高8`/`高9`）。 | 将来VO。型名は推測。オンライン資格確認の結果を正とし割合はマスタ保持。根拠: `iryouhi-jikofutan-wariai` p.1-2, p.4、`kougakuryouyouhi-minaoshi-r8-08` p.4-5、`seikyu-kisei-yoryo-r8` p.93, p.302、`jahis-shohousen-2d-26-101-v111` 表3-16・3-20 p.12-13 |
| 職務上の事由 | `OccupationalInjuryReason` | Planned | `-` | 船員保険・共済組合船員組合員の `HO` 項目（別表9: `1:職上`/`2:下3`/`3:通災`、非該当時は記録省略）。 | 将来VO。型名は推測。根拠: `rece-denpyo-tebiki-chouzai-r8-10` p.15, p.126、`seikyu-kisei-yoryo-r8` p.94-95 |
| 窓口負担額区分 | `WindowCopaymentCategory` | Planned | `-` | `MF` レコードの数字2バイト固定区分（別表23: `00` 現物給付なし / `01` 現物給付あり）。未記録時は基準点数超のレセプト振替・分割対象外。 | 将来VO。型名は推測。任意項目だが原則常時記録（`coverage.md`）。根拠: `rece-denpyo-tebiki-chouzai-r8-10` 第7章 p.24-25・別表23 p.133 |
| 確認区分・負担者種別（資格確認） | `-` | Concept | `-` | `SN` レコードの負担者種別（1桁: `1`医療保険〜`5`第4公費）および確認区分（2桁: 一次請求 `01`、補正データ `02`変更なし/`03`確認不能/`04`振替/`05`分割等）。 | 資格確認記録（`EligibilityVerification`）のレセ電出力区分。根拠: `rece-denpyo-tebiki-chouzai-r8-10` 第5章・別表20/21 p.21-22, p.133、`reden-code-shiyou-chouzai-r8-06` 第1章2(2)イ(ア)b・別表6/7 p.26, p.50 |
| 被保険者資格申立書（不詳請求・旧資格情報） | `-` | Concept | `-` | マイナ保険証によるオンライン資格確認不能時の例外請求区分（旧資格情報 `820000245`、不詳請求 `77777777`・`820000246`・`830000501`〜`830000508`）。 | 例外請求・資格確認方法の業務概念。根拠: `rece-denpyo-tebiki-chouzai-r8-10` 第3章3(2) p.16-17 |
