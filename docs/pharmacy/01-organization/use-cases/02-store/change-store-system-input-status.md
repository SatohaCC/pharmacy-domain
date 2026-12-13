---
type: UseCase
title: 店舗のシステム入力状態を切り替える
description: 店舗のシステム入力状態を切り替える操作と完了条件を定める。
status: stable
sources:
  - resource: ../../store.md
    title: 組織・基盤の関連仕様
---

# 店舗のシステム入力状態を切り替える

監査項目 STORE-M04 に対応する。

## 用語

- `店舗`
- `店舗の入力状態`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。
- 営業状態と、システムで書き込みを許すかを分けて判断する。

## 基本フロー

店舗設定から入力可または参照のみを選び、保存後に入力状態を確認する。

## 例外・拒否フロー

営業中でも参照のみの状態ではテナント側の書き込みが拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗のシステム入力状態を切り替える | 営業中の店舗を参照のみに設定する | 営業状態を変えず、テナント側の書き込みを拒否する | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_tenant_store_access_api.py の test_open_store_with_read_only_system_input_status_blocks_writes（記載した操作・条件） | 対応する既存テストあり |
