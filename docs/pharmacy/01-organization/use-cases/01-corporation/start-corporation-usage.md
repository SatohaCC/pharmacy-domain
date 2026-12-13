---
type: UseCase
title: 法人のシステム利用を開始する
description: ベンダー管理者が利用開始の決まった法人を利用中に切り替える。
status: stable
sources:
  - resource: ../../corporate.md
    title: 法人のシステム利用状態
---

# 法人のシステム利用を開始する

ベンダー管理者が利用開始の決まった法人を利用中に切り替える。

## 事前条件・認可境界

- 主アクターはベンダー管理者。

法人が存続中で利用未開始である。ベンダー管理者が操作する。

## 基本フロー

法人詳細のシステム利用状態を「利用中」に変更し、保存後に利用中の表示を確認する。

## 例外・拒否フロー

利用状態の変更にはベンダー管理者の権限が必要。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人のシステム利用を開始する | ベンダー管理者が利用未開始の法人を利用中に切り替える | 利用状態が利用中になり、基本情報を更新しても維持される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporation_history_api.py の test_usage_status_lifecycle_and_dissolution_sync | API で検証済み |
