---
type: UseCase
title: 閉店・休止店舗の閲覧オプションを切り替える
description: 閉店・休止店舗の閲覧オプションを切り替える操作と完了条件を定める。
status: stable
sources:
  - resource: ../../tenant-access.md
    title: 組織・基盤の関連仕様
---

# 閉店・休止店舗の閲覧オプションを切り替える

監査項目 STORE-M08 に対応する。

## 事前条件・認可境界

- 主アクターはベンダースタッフ。
- 対象店舗と契約上の閲覧可否を確認する。

## 基本フロー

閲覧オプションを切り替え、テナント側の一覧・直接アクセスで対象店舗の見え方を確認する。

## 例外・拒否フロー

準備中止など対象外の状態では有効化を拒否する。閉店店舗が表示されても編集は許可しない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 閉店・休止店舗の閲覧オプションを切り替える | 閉店または休止の店舗の閲覧オプションを有効にする | 対象店舗の参照条件が変わり、準備中止の店舗には設定できない | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_tenant_store_access_api.py の test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards（記載した操作・条件） | 対応する既存テストあり |
