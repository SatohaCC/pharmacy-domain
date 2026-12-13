---
type: UseCase
title: 店舗の営業時間・連絡先・掲示を設定する
description: 店舗の営業時間・連絡先・掲示を設定する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../store.md
    title: 組織・基盤の関連仕様
---

# 店舗の営業時間・連絡先・掲示を設定する

監査項目 STORE-M05 に対応する。

## 用語

- `店舗`
- `営業日時の設定`
- `店舗連絡先`
- `店舗の掲示・掲載`

## 事前条件・認可境界

- 主アクターはベンダースタッフ・法人管理者・店舗設定変更権限を持つ店舗管理者（許可された項目のみ）。
- 対象店舗を確認する。ベンダー画面の運用情報全体と、テナント側の営業時間更新の操作範囲を区別する。

## 基本フロー

ベンダーは連絡先、通常営業時間、例外・輪番・掲示を設定し、基準日時点で照会する。法人側は権限のある店舗の営業時間を更新する。

## 例外・拒否フロー

許可されない店舗や項目の更新は拒否する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗の営業時間・連絡先・掲示を設定する | 店舗の運用情報を改訂する | 基準日と記録日時から営業時間等の状態を照会できる | API 統合 |
| AC-02 | 保存の拒否 | 閉店・休止店舗の営業時間を保存する | 保存が拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_store_operations_api.py の test_api_round_trip_and_bitemporal_snapshots（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_tenant_store_access_api.py の test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards（法人側の営業時間の保存拒否） | 対応する既存テストあり |
