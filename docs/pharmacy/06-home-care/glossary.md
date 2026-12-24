---
type: Glossary
title: 在宅医療・訪問契約の用語集
description: 在宅療養契約、訪問指示、薬学的管理指導計画、訪問実施記録、多職種連携の業務用語とドメイン型を対応付ける。
status: stable
tags: [06-home-care, glossary]
sources:
  - resource: /glossary.md
---
# 在宅医療・訪問契約の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。要介護度（`CareLevel`）は決定2により [患者・受給資格の用語集](../03-patient-coverage/glossary.md) に置き、本用語集へ重複登録しない。外部連携薬局は [医薬品・チェック基盤の用語集](../02-reference/glossary.md) を参照する。

## 在宅医療・訪問契約

[在宅医療・訪問薬剤管理の仕様](home-care.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 在宅契約・同意 | `HomeCareAgreement` | Planned | `-` | 患者・対象店舗・利用制度（医療保険／介護保険）・同意日・期間・交通費説明を保持する契約。 | `home-care.md` に型名既出。要介護度（`CareLevel`）は決定2により 03 受給資格側に置く |
| 在宅契約状態 | `HomeCareAgreementStatus` | Planned | `-` | 在宅療養契約の状態（契約準備 → ACTIVE → TERMINATED）。 | 型名は推測。根拠: `home-care.md` |
| 医師の訪問指示 | `HomeCareOrder` | Planned | `-` | 指示医療機関・指示医師・指示日・期間・頻度・緊急訪問指示有無・経過措置該当。 | `home-care.md` に型名既出。定期訪問確定の事前条件 |
| 薬学的管理指導計画 | `PharmaceuticalCarePlan` | Planned | `-` | 担当薬剤師・策定／見直し日・管理目標・訪問予定頻度・配薬方法の指導計画。 | `home-care.md` に型名既出。計画外の臨時疾病対応と区別する |
| 居住建物・距離判定 | `ResidenceContext` | Planned | `-` | 患家住所・建物ID・単一建物訪問対象者数・店舗からの直線距離判定材料。 | `home-care.md` に型名既出。16km判定とR8点数区分の根拠 |
| 単一建物診療患者人数 | `-` | Concept | `-` | 同一建物内の当該薬局訪問対象者数区分（1人／2〜9人／10人以上）。 | 根拠: `home-care.md` |
| 16km制限 | `-` | Concept | `-` | 薬局と患家の直線距離が16kmを超える場合は特殊事情・経過措置を除き算定不可とする制限。 | 根拠: `home-care.md` |
| 訪問実施記録 | `HomeVisitRecord` | Planned | `-` | 訪問日時・区分・実施薬剤師・加算要素・交通費実費を持つ実施記録。 | `home-care.md` に型名既出。月4回／週2回月8回／週40回上限のカウント元 |
| 訪問区分 | `HomeVisitKind` | Planned | `-` | 計画・緊急・医師同時・複数名・退院時共同・緊急時共同・在宅移行初期管理等の訪問区分。 | 型名は推測。根拠: `home-care.md` |
| 多職種情報提供・カンファレンス | `MultidisciplinaryReport` | Planned | `-` | 指示医・連携医・ケアマネ等への情報提供文書および共同指導カンファレンスの記録。 | `home-care.md` に型名既出。服薬情報等提供料との排他管理に使う |
| 居宅療養管理指導 | `-` | Concept | `-` | 介護保険優先原則に基づき要介護・要支援認定患者の計画訪問で適用する介護給付サービス。 | 根拠: `home-care.md`。介護保険優先・医療保険との重複禁止。要介護度（`CareLevel`）は決定2により 03 受給資格側に置く |
| 在宅基幹薬局・在宅協力薬局 | `-` | Concept | `-` | 在宅の分析・指導・複数名訪問で連携する薬局の役割区分（連携区分 `調管`・`調時`・`支B`）。 | 根拠: `home-care.md`。役割概念であり、実体は 02 の外部連携薬局（`PartnerPharmacy`） |
| ケアプラン連携 | `-` | Concept | `-` | 居宅療養管理指導における居宅介護支援事業所・ケアマネジャーとのケアプラン情報連携。 | 根拠: `home-care.md`、`external-parties.md` |
