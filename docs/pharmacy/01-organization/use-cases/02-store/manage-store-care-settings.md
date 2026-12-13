---
type: UseCase
title: 店舗の薬歴・NSIPS の設定を上書きする
description: 店舗の薬歴・NSIPS の設定を上書きする操作と完了条件を定める。
status: stable
sources:
  - resource: ../../tenant-access.md
    title: 組織・基盤の関連仕様
---

# 店舗の薬歴・NSIPS の設定を上書きする

監査項目 STORE-M07 に対応する。

## 用語

- `店舗`
- `薬歴設定`

## 事前条件・認可境界

- 主アクターは法人管理者・店舗設定変更権限を持つ店舗管理者。
- 法人の既定値と対象店舗の上書き値を確認する。

## 基本フロー

店舗の薬歴設定を開き、確認項目や NSIPS 変更時の扱いを指定する。適用結果を確認する。

## 例外・拒否フロー

別店舗の設定は委任範囲外。作成済みの薬歴イベントは作成時の設定を保持する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗の薬歴・NSIPS の設定を上書きする | 店舗設定変更を委任された店舗管理者が対象店舗の薬歴設定を更新する | 対象店舗の設定が保存され、委任されていない操作は拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_medication_history_api.py の test_delegated_store_settings_and_personal_settings（記載した操作・条件） | 対応する既存テストあり |
