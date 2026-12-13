---
type: UseCase
title: 行政許可・免許を登録・更新する
description: ベンダースタッフが店舗の行政許可・免許の取得や更新を記録し、基準日の状態を確認する。
status: stable
sources:
  - resource: ../../store.md
    title: 店舗
  - resource: ../../organization-contracts.md
    title: 行政手続きの分類
---

# 行政許可・免許を登録・更新する

店舗が行政許可・免許を取得または更新したとき、ベンダースタッフが根拠と有効期限を店舗に記録する。現行の許可種別は店舗仕様を参照する。高度管理医療機器等を個別種別とする拡張は今後の設計で扱う。

## 用語

- `店舗`
- `行政許可・免許`
- `行政許可種別`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。対象店舗を管理できる範囲で操作する。
- 対象店舗と、許可・免許の種類、行政機関の文書が特定できている。

## 基本フロー

1. 対象店舗を開き、種類、名義人、発行者、番号、効力日と必要な有効期限を入力する。
2. 更新の場合は先行記録を特定し、新旧の確認状態と履歴を追えるように記録する。
3. 確認した根拠を記録し、基準日時点の許可・免許を確認する。

## 例外・拒否フロー

- 種類ごとの必須項目が欠ける場合は登録を拒否し、補う項目を示す。
- 保険薬局指定、薬局認定、行政届出・定期報告は、それぞれの手続と記録に従う。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 種類を区別して登録 | 対象店舗に対応種別の行政許可・免許を登録する | 種類、名義人、発行者、番号と該当する有効期限を区別して参照できる | API 統合 |
| AC-02 | 更新の履歴 | 登録済みの許可・免許を更新する | 更新前後の記録と確認根拠を基準日から確認できる | API 統合 |
| AC-03 | 必須項目の検証 | 麻薬小売業免許を有効期限なしで作成する | 必須の有効期限を欠くため登録を拒否する | 単体（ドメイン） |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_facility_licenses_api.py の test_license_generation_and_confirmation_are_bitemporal（薬局開設・麻薬小売の登録） | API 統合 |
| AC-02 | TC-01 | backend/tests/integration/test_facility_licenses_api.py の test_license_generation_and_confirmation_are_bitemporal（確認と更新の履歴） | API 統合 |
| AC-03 | TC-02 | backend/tests/domain/store/test_facility_licenses.py の test_number_is_available_only_for_confirmed_license_within_effective_period | 単体 |
