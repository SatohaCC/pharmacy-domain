---
type: UseCase
title: 店舗名を変更する
description: 店舗名を変更する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../store.md
    title: 組織・基盤の関連仕様
---

# 店舗名を変更する

監査項目 STORE-M03 に対応する。

## 用語

- `店舗`
- `店舗名`
- `店舗改称イベント`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。
- 変更対象店舗と、新しい店舗名の効力日を確認する。

## 基本フロー

店舗編集の店舗設定で名称を変更し、同じ店舗の履歴を確認する。

## 例外・拒否フロー

屋号の切替は別操作。新しい店舗として登録し直さない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗名を変更する | 指定日から名称を変更する | 基準日で旧名・新名を参照できる | 単体（ドメイン） |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/domain/store/test_stores.py の test_store_history_tracks_bitemporal_snapshots_corporation_transfer_and_renames（記載した操作・条件） | 対応する既存テストあり |
