---
type: Glossary
title: 処方・調剤の用語集
description: 処方箋の受付・取込、処方内容、処方監査・照会補助、調剤・鑑査の業務用語とドメイン型を対応付ける。
status: stable
tags: [04-prescription-dispensing, glossary]
sources:
  - resource: /glossary.md
---
# 処方・調剤の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。

本領域では、処方＝処方箋に記載している内容（NSIPS で受け取る外部データ）、調剤・薬歴＝薬局内でのドメインとする（決定1）。本領域（04）は処方の受付・取込を中心に扱い、処方監査（`PrescriptionAudit`）・疑義照会（`PrescriptionInquiry`）は薬局内の行為として [薬歴・服薬ケアの用語集](../05-pharmaceutical-care/glossary.md) に置き、04 へ移設しない。外部関係者の用語は [医薬品・チェック基盤の用語集](../02-reference/glossary.md)、患者・受給資格の用語は [患者・受給資格の用語集](../03-patient-coverage/glossary.md) を参照する。

## 処方・調剤

[レセコン入力・連携の仕様](reception-entry.md)・[処方箋と処方内容の仕様](prescription.md)・[処方監査・疑義照会の仕様](prescription-review.md)・[調剤・鑑査の仕様](dispensing.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 受付 | `Reception` | Planned | `-` | 店舗が処方箋等を受け付けた出来事（受付番号・日時・経路・種別・状態）。 | `reception-entry.md`・`prescription.md` に型名既出。受付番号の一意範囲は店舗単位 |
| 患者対応づけ | `PatientMatching` | Planned | `-` | 入力・受信患者情報と内部患者ID（`PatientId`）の対応結果および照合根拠。 | `reception-entry.md` に型名既出。同姓同名だけで自動統合しない |
| 受付媒体取込 | `PrescriptionIntake` | Planned | `-` | 紙スキャン画像・JAHIS QR読取・電子処方箋取得データ・NSIPS受信生データの取込単位。 | `reception-entry.md` に型名既出。原データ（生データ）と構造化処方内容を区別する |
| 同時受付グループ | `ConcurrentReceptionGroup` | Planned | `-` | 同一患者・同日・複数医療機関から同時に受け付けた受付群。 | `reception-entry.md` に型名既出。R8調剤基本料注3（同時受付減算）の判定材料 |
| 処方箋 | `PrescriptionDocument` | Planned | `-` | 発行された処方箋文書の同一性・媒体種別・発行時原記載・原本保管参照。 | `prescription.md` に型名既出。決定1: 処方＝処方箋記載内容（NSIPS外部データ）／調剤・薬歴＝薬局内ドメイン |
| 処方内容 | `PrescriptionContent` | Planned | `-` | 患者に対するRp・薬剤明細・用法・用量・日数・変更可否等の処方指示。 | `prescription.md` に型名既出。決定1: 処方＝処方箋記載内容（NSIPS外部データ）。原記載・変更後指示・調剤実績を分離する |
| 処方内容の変更 | `PrescriptionAmendment` | Planned | `-` | 疑義照会等による処方変更前後の差分・理由・根拠・照会相手・確認薬剤師の記録。 | `prescription.md` に型名既出。原記載を上書きしない |
| 処方のまとまり（Rp・剤） | `PrescriptionRp` | Planned | `-` | 剤形区分・用法・日数で束ねる処方の単位（別剤判定）。 | 型名は推測。根拠: `prescription.md`。同一服用時点でも日数違いは別剤 |
| 薬剤明細 | `PrescriptionItem` | Planned | `-` | 処方薬品名称・コード・分量・単位・変更不可・患者希望区分等の明細。 | 型名は推測。根拠: `prescription.md` |
| 処方箋の媒体種別 | `PrescriptionMedium` | Planned | `-` | 紙処方箋と電子処方箋の媒体区分。 | 型名は推測。根拠: `prescription.md` |
| 処方箋使用期間 | `-` | Concept | `-` | 交付日を含めて原則4日以内（休日含む）の処方箋有効期限と延長特例。 | 根拠: `reception-entry.md`、保険調剤の理解のためにR8 |
| リフィル指示 | `RefillInstruction` | Planned | `-` | リフィル可否と総使用回数（最大3回）の処方指示。 | 型名は推測。根拠: `prescription.md` |
| 分割調剤区分 | `SplitDispensingKind` | Planned | `-` | 保存困難（注9）・後発品お試し（注10）・医師分割指示（注11）・リフィルの区分。 | 型名は推測。根拠: `reception-entry.md` |
| 受入禁止処方箋 | `-` | Concept | `-` | 二枚処方箋・翌週以降交付予定・同意なき持参・非保険医交付など受付を禁止する処方箋。 | 根拠: `reception-entry.md` |
| 重複・相互作用確認 | `SafetyCheckLog` | Planned | `-` | 薬歴・電子処方箋重複投薬等チェック・お薬手帳等による確認結果と判断理由の証跡。 | `prescription-review.md` に型名既出。決定1により処方監査（`PrescriptionAudit`）・疑義照会（`PrescriptionInquiry`）は 05 用語集に置き、04 へ移設しない |
| 照会回答・変更 | `InquiryResponse` | Planned | `-` | 疑義照会に対する回答日時・回答者・処方変更有無・差分・調整日数の記録。 | `prescription-review.md` に型名既出。決定1により疑義照会本体（`PrescriptionInquiry`）は 05 用語集に置く |
| 処方前提案 | `PrePrescriptionProposal` | Planned | `-` | 在宅患者等への処方箋交付前の処方相談・提案内容と反映結果。 | `prescription-review.md` に型名既出。R8調剤管理料注3イ・注4イに対応 |
| 取りそろえ前確認 | `-` | Concept | `-` | 受付後・ピッキング前に保険薬剤師専権で行う患者状況の確認。 | 根拠: `prescription-review.md` |
| 形式監査・薬学的監査 | `-` | Concept | `-` | 処方箋の形式的適法性と薬学的安全性・妥当性の監査観点。 | 根拠: `prescription-review.md`。決定1により処方監査（`PrescriptionAudit`）・疑義照会（`PrescriptionInquiry`）は 05 用語集に置き、04 へ移設しない |
| 残薬調整 | `ResidualMedicationAdjustment` | Planned | `-` | 残薬確認に基づく処方医照会・日数調整（7日以上／6日以下理由）の記録。 | 型名は推測。根拠: `prescription-review.md`。残薬調整IDを調剤録・薬歴から単一ソース引用する |
| 調剤指示展開 | `DispensingPlan` | Planned | `-` | 確定処方指示をRp・剤形・用法・変更可否単位で調剤作業へ展開した指示。 | `dispensing.md` に型名既出。調剤・薬歴は薬局内ドメイン（決定1） |
| 調剤明細実績 | `DispensedItem` | Planned | `-` | 実際に調剤した製品・剤形別用量・特定器材・ロット・変更区分・選定療養区分の実績。 | `dispensing.md` に型名既出。レセ電 `IY` 用量定義に従う |
| 調剤手技記録 | `CompoundingRecord` | Planned | `-` | 一包化・自家製剤・計量混合・無菌製剤処理等の手技工程・薬学的判断・理由記録。 | `dispensing.md` に型名既出 |
| 供給不安対応記録 | `SupplyShortageRecord` | Planned | `-` | 供給不安時の他薬局在庫案内（別紙様式4-2）・分譲（別紙様式4-1）と2年保存管理。 | `dispensing.md` に型名既出 |
| 規制薬品取扱い | `ControlledDrugHandling` | Planned | `-` | 麻薬・向精神薬・覚醒剤原料・毒薬の該当区分・使用数量・帳簿連携情報。 | `dispensing.md` に型名既出 |
| 分割調剤の進捗 | `SplitDispensingRecord` | Planned | `-` | 分割調剤（保存困難注9・お試し注10・医師指示注11）の総回数・今回回数・照会記録・次回予定。 | `dispensing.md` に型名既出。決定9によりリフィル調剤の進捗（`RefillDispensingRecord`）と分離する |
| リフィル調剤の進捗 | `RefillDispensingRecord` | Planned | `-` | リフィル処方箋（最大3回）の各回実績・残回数・チェック欄記入・次回予定日の記録。 | 型名は推測。決定9により分割調剤の進捗（`SplitDispensingRecord`）と分離する。根拠: `dispensing.md` |
| 最終鑑査 | `FinalVerification` | Planned | `-` | 薬剤師による最終鑑査（確認方法・判定・差し戻し理由）の記録。 | `dispensing.md` に型名既出。調製者と鑑査者を区別する |
| 調剤記録・調剤録元データ | `DispensingRecord` | Planned | `-` | 保険調剤／自費等を排他分離した法定全項目・薬剤師署名・3年（公費5年）保存の調剤録元データ。 | `dispensing.md` に型名既出。調剤・薬歴は薬局内ドメイン（決定1） |
| 調剤録訂正履歴 | `DispensingRevision` | Planned | `-` | 確定済み調剤録に対する二本線抹消相当の追記型訂正履歴。 | `dispensing.md` に型名既出。確定後の物理上書きは禁止 |
| 変更調剤区分 | `DispensingChangeKind` | Planned | `-` | 通常後発変更・含量規格変更・類似別剤形変更・バイオ後続品等の変更調剤区分。 | 型名は推測。根拠: `dispensing.md` |
