---
type: UseCase
title: 店舗の開設準備を中止する
description: 店舗の開設準備を中止する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../store.md
    title: 組織・基盤の関連仕様
---

# 店舗の開設準備を中止する

監査項目 STORE-M01 に対応する。

## 用語

- `店舗`
- `店舗営業状態`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。
- 対象店舗が開設準備中である。

## 基本フロー

店舗設定から準備中止に変更し、効力日から状態が切り替わったことを確認する。

## 例外・拒否フロー

開設準備中以外の状態から準備中止への変更は認めない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗の開設準備を中止する | 開設準備中の店舗を準備中止へ変更する | 準備中止へ遷移する | 単体（ドメイン） |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/domain/store/test_stores.py の test_store_business_status_allows_all_eight_valid_transitions（記載した操作・条件） | 対応する既存テストあり |
