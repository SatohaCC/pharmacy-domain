---
type: Glossary
title: 在庫・物販の用語集
description: 調達・在庫管理と商品・物販管理の業務用語とドメイン型を対応付ける。
status: stable
tags: [08-inventory-retail, glossary]
sources:
  - resource: /glossary.md
---
# 在庫・物販の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。本用語集は決定7により `inventory`（調達・在庫）と `retail`（商品・物販）の2節構成とする。外部連携薬局は [医薬品・チェック基盤の用語集](../02-reference/glossary.md)、スタッフ資格は [組織・基盤の用語集](../01-organization/glossary.md) を参照する。

## 調達・在庫

[調達・在庫管理の仕様](inventory.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 在庫アイテム・ロット | `InventoryLot` | Planned | `-` | 店舗・品目・ロット番号・使用期限・保管ロケーション・現在庫数量の単位。 | `inventory.md` に型名既出。期限切れロットは通常引当不可 |
| 発注 | `PurchaseOrder` | Planned | `-` | 仕入先への発注・発注済み未入荷・発注残・納期遅れを管理する発注伝票。 | 型名は推測。決定3により入庫（`PurchaseReceipt`）と分離する（一般的な在庫管理ソフトの水準）。根拠: `inventory.md` |
| 入庫 | `PurchaseReceipt` | Planned | `-` | 納品検品・GS1包装単位・入数・入庫数量・仕入伝票参照を保持する入庫記録。 | `inventory.md` に型名既出。決定3により発注（`PurchaseOrder`）と分離する。妥結率報告の基礎 |
| 在庫受払トランザクション | `StockMovement` | Planned | `-` | すべての在庫変動を追記型で記録するトランザクション（物理削除・直接上書き禁止）。 | `inventory.md` に型名既出。訂正時は戻入（逆仕訳）を記録する |
| 在庫受払種別 | `StockMovementKind` | Planned | `-` | 仕入入庫・調剤払出・戻入・店舗間移動・他薬局分譲/譲受・棚卸調整・廃棄の種別。 | 型名は推測。根拠: `inventory.md` |
| 他薬局分譲・譲受記録 | `InterPharmacyTransfer` | Planned | `-` | 別法人薬局との医薬品分譲払出・譲受入庫の記録（別紙様式4-1・2年保存）。 | `inventory.md` に型名既出。同一法人店舗間移動と区別する |
| 規制薬品管理帳簿 | `ControlledSubstanceLedger` | Planned | `-` | 麻薬・向精神薬・覚醒剤原料・毒劇薬の受払残高および届出写し参照を保持する法定帳簿。 | `inventory.md` に型名既出 |
| 保管ロケーション | `StorageLocation` | Planned | `-` | 冷所・麻薬金庫・毒薬庫・通常棚等の保管場所区分。 | 型名は推測。根拠: `inventory.md` |
| 棚卸 | `-` | Concept | `-` | 実地在庫と帳簿在庫を突合し差異を棚卸調整として記録する業務。 | 根拠: `inventory.md` |
| 妥結率 | `-` | Concept | `-` | 卸との価格妥結済み取引割合（調剤基本料注4減算判定の基礎）。 | 根拠: `inventory.md`、`reimbursement.md` |

## 商品・物販

[商品・物販管理の仕様](retail.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 物販商品 | `RetailProduct` | Planned | `-` | JANコード・商品名・リスク区分・濫用懸念フラグ・セルフメディ税制フラグ・税率区分。 | `retail.md` に型名既出 |
| 商品分類（リスク区分） | `RetailProductCategory` | Planned | `-` | 要指導・第1〜3類・指定第2類・指定医薬部外品・医療機器・衛生用品・健康食品・日用品の区分。 | 型名は推測。根拠: `retail.md` |
| 医薬品販売確認記録 | `OtcComplianceRecord` | Planned | `-` | 対応資格者・使用者確認・情報提供・濫用懸念医薬品の法定確認記録。 | `retail.md` に型名既出。薬機法第36条の5〜10に対応 |
| 物販取引・明細 | `RetailTransaction` | Planned | `-` | 店舗・取引日時・明細・税率別合計・状態（確定／返品・取消）・関連OTC相談イベントID。 | `retail.md` に型名既出。保険調剤と厳格分離 |
| 濫用等のおそれのある医薬品 | `-` | Concept | `-` | 指定成分を含み若年者氏名年齢・他店購入・数量理由の確認が必須となる医薬品。 | 根拠: `retail.md` |
| セルフメディケーション税制対象 | `-` | Concept | `-` | 医療費控除特例の対象となるOTC医薬品区分（領収証識別マーク出力対象）。 | 根拠: `retail.md` |
| 登録販売者 | `-` | Concept | `-` | 第2類・第3類医薬品の販売に関与・確認できる販売資格者。 | 根拠: `retail.md`。スタッフ資格（`StaffQualification`）との関係は [組織・基盤の用語集](../01-organization/glossary.md) を参照 |
