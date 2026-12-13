---
type: UseCase
title: 法人が管理する屋号を登録する
description: 法人が管理する屋号を登録する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../store.md
    title: 組織・基盤の関連仕様
---

# 法人が管理する屋号を登録する

監査項目 CORP-M04 に対応する。

## 用語

- `法人（個人開設者を含む）`
- `屋号`
- `屋号名`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。
- 屋号を管理する法人を特定する。

## 基本フロー

法人詳細の屋号欄で名称を登録し、同じ法人の店舗で選べる屋号として確認する。

## 例外・拒否フロー

屋号の登録と店舗への屋号割当は別操作。法人が異なる屋号はそのまま割り当てられない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人が管理する屋号を登録する | 法人に屋号を追加する | 新しい屋号はその法人に紐づく | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporation_store_brands_api.py の test_legacy_brand_and_new_registration_stay_with_the_original_corporation（記載した操作・条件） | 対応する既存テストあり |
