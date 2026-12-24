---
type: Glossary
title: 算定・会計・請求の用語集
description: 調剤報酬算定、窓口会計、保険等の請求・審査支払の業務用語とドメイン型を対応付ける。
status: stable
tags: [07-reimbursement-billing, glossary]
sources:
  - resource: /glossary.md
---
# 算定・会計・請求の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。報酬制度版（`ReimbursementRegimeVersion`）と特別調剤基本料区分（`SpecialDispensingBasicCategory`）は [組織・基盤の用語集](../01-organization/glossary.md) に既存のため再登録しない。算定の入出力VO群は決定6により候補名で `Planned` 登録し、実装段で確定する。レセ電レコードは決定4変更により、16種を個別登録せず「レセ電レコード」`Concept` 1件へ集約する。

## 算定・会計・請求

[調剤報酬算定の仕様](reimbursement.md)・[窓口会計の仕様](payment.md)・[保険等の請求・審査支払の仕様](billing-claim.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 施設算定プロフィール | `FacilityBillingProfile` | Planned | `-` | 調剤日時点で有効な基本料区分・注4・加算届出状態を束ねた算定入力VO。 | 型名は推測（決定6）。報酬制度版（`ReimbursementRegimeVersion`）・特別調剤基本料区分（`SpecialDispensingBasicCategory`）は 01 用語集に既存のため再登録しない。根拠: `reimbursement.md` |
| 調剤・薬歴算定コンテキスト | `DispensingBillingContext` | Planned | `-` | 時間区分・同時受付・剤/薬剤/特定器材・特殊調製・承認済み管理料根拠を束ねた算定入力VO。 | 型名は推測（決定6）。未承認薬歴による算定は禁止。根拠: `reimbursement.md` |
| 過去算定履歴サマリ | `BillingHistorySummary` | Planned | `-` | 当月・過去3月・過去6月・生涯1回限りの既算定回数を集約した算定入力VO。 | 型名は推測（決定6）。算定頻度制限判定に使用。根拠: `reimbursement.md` |
| 調剤報酬算定明細 | `ReimbursementStatement` | Planned | `-` | 調剤基本料・薬剤調製料・調剤管理料・薬学管理料・薬剤料・器材料・その他の算定結果VO。 | 型名は推測（決定6）。根拠: `reimbursement.md` |
| 必須摘要欄コメント | `RequiredSummaryComment` | Planned | `-` | 算定項目に連動しレセプト摘要欄（`TK`）へ記載必須となる選択式コメント出力VO。 | 型名は推測（決定6）。フリーテキスト単独記載不可。根拠: `reimbursement.md` |
| 選択式コメントコード | `SelectiveCommentCode` | Planned | `-` | 摘要欄（`TK`）に記載するレセプト電算処理システム用の選択式コメントコード。 | 型名は推測（決定6）。根拠: `reimbursement.md`、レセ電記録条件仕様 |
| 一部負担金・選定療養明細 | `CopaymentBreakdown` | Planned | `-` | 負担割合・公費負担額・患者一部負担金額・長期収載品特別の料金の内訳VO。 | 型名は推測（決定6）。根拠: `reimbursement.md` |
| 併算定可否 | `-` | Concept | `-` | 主たる指導料と各種薬学管理料・加算の組合せ可否（別表1マトリクス）。 | 根拠: `reimbursement.md` |
| 算定頻度制限 | `-` | Concept | `-` | 「3月に1回」「6月に1回」「1回まで」等の算定間隔・回数上限ルール。 | 根拠: `reimbursement.md` |
| 精算伝票 | `PaymentStatement` | Planned | `-` | 保険一部負担金・選定療養費・自費・物販を明細分離して合算する窓口精算伝票。 | `payment.md` に型名既出 |
| 自費・実費項目 | `OutOfPocketItem` | Planned | `-` | 容器代・小型吸入器実費・希望一包化・交通費等の保険外実費項目（徴収可否ルール付き）。 | `payment.md` に型名既出 |
| 入金・返金記録 | `PaymentTransaction` | Planned | `-` | 精算伝票に対する入金・返金の取引履歴（手段・金額・日時・担当者）。 | `payment.md` に型名既出。過誤精算時も元履歴を消去しない |
| 未収金・債権 | `Receivable` | Planned | `-` | 未収残高・回収状態・催促履歴を保持する債権記録（発生時法人を保持）。 | `payment.md` に型名既出。M&A譲渡前債権の帰属追跡に使う |
| 領収証・明細書交付記録 | `ReceiptIssueLog` | Planned | `-` | 領収証・明細書の無償交付（0円患者含む）および内容変更時通知の証跡。 | `payment.md` に型名既出。薬担規則第4条の2に対応 |
| 精算状態 | `PaymentStatus` | Planned | `-` | 精算伝票の状態（未精算・一部入金・精算済・取消）。 | 型名は推測。根拠: `payment.md` |
| 月次レセプト | `MonthlyReceipt` | Planned | `-` | 保険者・公費組合せ・提出先機関単位で月次編成する調剤報酬明細書（16レコード）。 | `billing-claim.md` に型名既出。5大整合チェック通過が提出条件 |
| 請求提出スナップショット | `ClaimSubmissionSnapshot` | Planned | `-` | 提出した原本データ・受付回数・合計点数をデータ識別コードで不変保持する世代記録。 | `billing-claim.md` に型名既出 |
| 資格確認補正・振替記録 | `EligibilityAdjustmentRecord` | Planned | `-` | オンライン資格確認による保険者振替・分割の差分履歴（`JY`・`ON`等）。 | `billing-claim.md` に型名既出 |
| 返戻・再請求記録 | `ReturnAndReclaimRecord` | Planned | `-` | 返戻理由（`HR`）・是正内容・再請求スナップショットを連結管理する記録。 | `billing-claim.md` に型名既出 |
| 再審査等記録 | `ReexaminationRecord` | Planned | `-` | 保険者からの再審査申し出（`MD`・`RT`・`JR`）と結果（`MK`等）の記録。 | `billing-claim.md` に型名既出 |
| 請求前突合点検記録 | `PreClaimReconciliation` | Planned | `-` | 処方箋・調剤録・レセプトの3者突合を保険薬剤師が確認完了した業務証跡。 | `billing-claim.md` に型名既出 |
| 増減通知管理 | `AssessmentAdjustmentNotice` | Planned | `-` | 増減点通知書の保管・減点事由分析・翌月以降の是正アクション記録。 | `billing-claim.md` に型名既出 |
| レセ電レコード | `-` | Concept | `-` | 調剤レセ電の16レコード（`YK`薬局情報・`RE`レセプト共通・`HO`保険者・`KO`公費・`SN`資格確認・`JD`受診日等・`MF`窓口負担額・`SH`処方基本・`CZ`調剤情報・`IY`医薬品・`TO`特定器材・`CO`コメント・`TK`摘要欄・`KI`基本料/薬学管理料・`ST`分割技術料・`GO`調剤報酬請求書）の総称。 | 決定4変更により16種を個別登録せずConcept 1件へ集約する。根拠: `billing-claim.md`、レセ電記録条件仕様 |
| データ識別コード | `ClaimDataCategory` | Planned | `-` | 一次請求・資格確認補正・返戻再請求等の世代を識別するコード（`1`〜`16`）。 | 型名は推測。根拠: `billing-claim.md` |
| 介護給付費明細書 | `CareInsuranceClaim` | Planned | `-` | 要介護被保険者の居宅療養管理指導費等を国保連へ提出する介護保険系統の明細書。 | 型名は推測。根拠: `billing-claim.md` |
