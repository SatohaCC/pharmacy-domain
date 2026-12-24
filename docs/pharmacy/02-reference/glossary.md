---
type: Glossary
title: 医薬品・チェック基盤の用語集
description: 医薬品マスタ、処方監査チェック基盤、および医療機関・外部関係者マスタの業務用語とドメイン型を対応付ける。
status: stable
tags: [02-reference, glossary]
sources:
  - resource: /glossary.md
---
# 医薬品・チェック基盤の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。医薬品情報マスタの責務と3層構造は [医薬品情報マスタ](medicine-catalog.md)、医療機関・外部関係者マスタは [医療機関・外部関係者マスタ](external-parties.md) を参照する。算定用マスタの配信・適用追跡（`ReimbursementMasterRollout` 等、[組織・基盤の用語集](../01-organization/glossary.md)）は医薬品マスタ本体とは別物である。

## 医薬品・チェック基盤

[医薬品情報マスタの仕様](medicine-catalog.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 一般名・成分 | `GenericDrugConcept` | Planned | `-` | 一般名コード・成分名・標準用法等を持つ一般名／成分の概念。 | medicine-catalog.md に型名既出。根拠: Xlib一般名処方マスタDB |
| 調剤単位製品 | `DispensingProduct` | Planned | `-` | 調剤・算定上の単位（1錠・1g・1mL等）で管理する製品。 | medicine-catalog.md に型名既出。包装・販売単位と区別する。根拠: Xlib医療用医薬品マスタDB |
| 薬価・選定療養・経過措置 | `DrugPricingVersion` | Planned | `-` | 薬価・適用期間・経過措置満了日・長期収載品選定療養対象区分の版。 | medicine-catalog.md に型名既出。根拠: Xlib医療用医薬品マスタDB、長期収載品選定療養DB |
| 規制・安全管理プロファイル | `DrugSafetyProfile` | Planned | `-` | 毒劇薬・麻薬・向精神薬等の規制区分と安全管理上の属性。 | medicine-catalog.md に型名既出。根拠: Xlib医療用医薬品マスタDB、ハイリスク薬DB |
| 包装・販売単位 | `PackageUnit` | Planned | `-` | GTIN・JAN・包装形態・入数を持つ包装／販売の単位。 | medicine-catalog.md に型名既出。調剤単位製品と区別する。根拠: Xlib包装単位DB |
| 特定保険医療材料 | `SpecificMedicalMaterial` | Planned | `-` | 特定器材コード・名称・規格・所定価格を持つ保険請求可能な材料。 | medicine-catalog.md に型名既出。請求不可の衛生材料と区別する |
| 個別医薬品コード（YJコード） | `YjCode` | Planned | `-` | 個別医薬品を識別するYJコード。全チェックの結合キーになる。 | 型名は推測。根拠: Xlib医療用医薬品マスタDB |
| レセプト電算処理システム用コード | `ReceiptDrugCode` | Planned | `-` | レセプト電算処理で使う医薬品コード。 | 型名は推測。YJコードと区別する。根拠: Xlib医療用医薬品マスタDB |
| HOTコード | `HotCode` | Planned | `-` | 医薬品HOTコード（HOT-13／9／7）。 | 型名は推測。根拠: Xlib医薬品HOTコード管理DB |
| 一般名コード | `GenericNameCode` | Planned | `-` | 一般名処方で使う一般名のコード。 | 型名は推測。根拠: Xlib一般名処方マスタDB |
| 医薬品名称（商品名・一般名） | `DrugName` | Planned | `-` | 医薬品の商品名と一般名の名称。 | 型名は推測。根拠: Xlib医療用医薬品マスタDB |
| 規格・単位 | `DrugSpecification` | Planned | `-` | 医薬品の規格と単位（規格単位・薬価単位）。 | 型名は推測。根拠: Xlib医療用医薬品マスタDB |
| 剤形 | `DosageForm` | Planned | `-` | 剤形の区分。割線・腸溶錠等の詳細剤形を含む。 | 型名は推測。根拠: Xlib剤形DB |
| 薬効分類 | `TherapeuticClassification` | Planned | `-` | 薬効による分類（標榜薬効・ATC分類等）。 | 型名は推測。根拠: Xlib医療用医薬品マスタDB、カテゴリー・標榜薬効DB、ATC分類DB |
| 同効薬分類 | `SameEfficacyClassification` | Planned | `-` | 同効薬として重複チェックの相手になる分類。 | 型名は推測。根拠: Xlib治療薬・同効薬分類DB、同効薬重複チェックDB |
| 成分（有効成分）・成分量 | `ActiveIngredient` | Planned | `-` | 有効成分とその量。配合剤・塩水和物基違い・プロドラッグを含む成分重複の照合相手。 | 型名は推測。根拠: Xlib成分量DB、成分重複チェックDB |
| 添加物 | `Excipient` | Planned | `-` | 製剤に含まれる添加物。アレルギーチェックの照合相手になる。 | 型名は推測。根拠: Xlib OTC医薬品添付文書DB、アレルギーチェックDB |
| 先発品・後発品区分 | `BrandGenericCategory` | Planned | `-` | 先発品・後発品・オーソライズドジェネリック・バイオ後続品等の区分。 | 型名は推測。根拠: Xlib医療用医薬品マスタDB、オーソライズドジェネリックDB、バイオ後続品DB |
| 適応病名（効能・効果） | `IndicationDisease` | Planned | `-` | 添付文書の効能・効果に対応する適応病名。 | 型名は推測。根拠: Xlib適応病名DB（添付文書準拠版／レセプト病名リンク） |
| レセプト病名（標準病名） | `StandardDiseaseName` | Planned | `-` | レセプトで使う標準病名とICD10コードとの対応。 | 型名は推測。根拠: Xlib適応病名DBリンク版、病名－ICD10リンクDB |
| 禁忌病名 | `ContraindicatedDisease` | Planned | `-` | 投与が禁忌となる病名。 | 型名は推測。根拠: Xlib禁忌病名チェックDB |
| 投与制限レベル | `AdministrationRestrictionLevel` | Planned | `-` | 禁忌／原則禁忌／慎重投与等の投与制限の段階。 | 型名は推測。根拠: Xlib禁忌病名チェックDB、問診疾患禁忌病名DB |
| 相互作用（併用禁忌・併用注意） | `DrugInteraction` | Planned | `-` | 併用禁忌・併用注意の相互作用。発現事象・作用機序・チェックレベルを属性に持つ。 | 型名は推測。飲食物・サプリメントとの相互作用を含む。根拠: Xlib相互作用チェックDB、サプリメント相互作用DB |
| 副作用・初期症状 | `AdverseDrugReaction` | Planned | `-` | 副作用とその初期症状。重大な副作用・発現頻度を含む。 | 型名は推測。患者側の副作用歴は頭書きフリーテキストへ記載し、本概念はマスタ側の照合相手とする。根拠: Xlib副作用DB、副作用初期症状DB、問診副作用DB |
| アレルゲン | `Allergen` | Planned | `-` | アレルギーの原因物質（成分・系統・添加物・食品・ラテックス由来）。マスタ側の照合対象。 | 型名は推測。患者のアレルギー歴（頭書きフリーテキスト）とは別物。根拠: XlibアレルギーチェックDB |
| 用法・用量 | `DosageAndAdministration` | Planned | `-` | 1回量・1日量・最小最大用量等の用法・用量。 | 型名は推測。根拠: Xlib投与量チェックDB、一日用量DB |
| 投与タイミング | `AdministrationTiming` | Planned | `-` | 朝昼夕・食前食後・就寝前等の投与タイミング。 | 型名は推測。根拠: Xlib用法・投与タイミングDB |
| 投与期間・休薬期間 | `AdministrationPeriod` | Planned | `-` | 投与期間・休薬期間・累積連続投与期間とコース。 | 型名は推測。根拠: Xlib投与期間・漫然投与注意DB、投与スケジュール管理DB |
| 添付文書・インタビューフォーム | `PackageInsert` | Planned | `-` | 医療用医薬品添付文書とインタビューフォームの文書情報。 | 型名は推測。根拠: Xlib医療用医薬品添付文書DB、インタビューフォームDB |
| 改訂情報・RMP | `DrugSafetyRevision` | Planned | `-` | 添付文書改訂情報（DSU等）と医薬品リスク管理計画（RMP）の情報。 | 型名は推測。根拠: Xlib改訂情報DB、医薬品リスク管理計画（RMP）DB |
| 薬物動態 | `Pharmacokinetics` | Planned | `-` | 半減期・Cmax・AUC・代謝酵素・腎排泄型／肝消失型等の薬物動態情報。 | 型名は推測。根拠: Xlib薬物動態DB |
| 検査項目・基準値 | `LabTestItem` | Planned | `-` | 検査項目と基準値。マスタ側の項目・基準値で、投与可否や副作用のチェック相手になる。 | 型名は推測。患者側の検査値（頭書きフリーテキスト）とは別物。根拠: Xlib検査値チェックDB群、検査実施喚起DB |
| 問診疾患 | `ScreeningDisease` | Planned | `-` | 問診で確認する代表疾患と、適応症から推測する禁忌疾患。 | 型名は推測。根拠: Xlib問診疾患禁忌病名DB（代表25疾患）、適応症－禁忌チェックDB |

## 外部関係者

[医療機関・外部関係者マスタの仕様](external-parties.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 保険医療機関 | `MedicalInstitution` | Planned | `-` | 処方箋発行元や連携先となる保険医療機関のマスタ（機関コード・所在地・届出状態・有効期間）。 | `external-parties.md` に型名既出。処方箋原記載のスナップショットと区別する |
| 処方医・保険医 | `PrescribingPhysician` | Planned | `-` | 処方箋を交付する医師（所属医療機関・診療科・保険医該当確認・麻薬施用者免許番号）。 | `external-parties.md` に型名既出。非保険医処方の保険調剤ブロックおよび麻薬処方箋監査の参照元 |
| 介護施設・居住系施設 | `CareFacility` | Planned | `-` | 在宅訪問や施設連携の対象となる介護施設・居住系施設（所在地・距離判定用座標・施設種別）。 | `external-parties.md` に型名既出。施設種別により外来服薬管理指導料3と在宅訪問指導料／居宅療養管理指導費が分岐 |
| 居宅介護支援事業所・ケアマネジャー | `CareManagerContact` | Planned | `-` | 居宅療養管理指導におけるケアプラン連携・情報提供文書送付先の事業所と担当ケアマネジャー。 | `external-parties.md` に型名既出 |
| 外部連携薬局 | `PartnerPharmacy` | Planned | `-` | 在宅協力薬局や医薬品分譲・在庫案内先となる他薬局（機関コード・許可番号・連携区分・同一グループ外フラグ）。 | `external-parties.md` に型名既出。06在宅の「在宅基幹薬局・在宅協力薬局」は役割概念であり実体は本型 |
| 医療機関コード | `MedicalInstitutionCode` | Planned | `-` | 保険医療機関を識別するコード（都道府県番号2桁＋点数表区分1桁＋医療機関コード7桁）。 | 根拠: `external-parties.md`。保険薬局コード（`InsurancePharmacyCode`）と区別する |
| 介護施設種別 | `CareFacilityKind` | Planned | `-` | 特養（介護老人福祉施設）・老健・介護医療院・有料老人ホーム・サ高住・グループホーム等の施設区分。 | 根拠: `external-parties.md`。算定区分（外来3・施設連携・在宅・特養末期特例）の判定に必須 |
| 外部連携薬局の連携区分 | `PartnerPharmacyKind` | Planned | `-` | 外部連携薬局との連携種別（在宅協力薬局／医薬品分譲・在庫案内先薬局）。 | 型名は推測。根拠: `external-parties.md` |
