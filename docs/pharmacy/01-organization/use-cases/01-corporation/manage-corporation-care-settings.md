---
type: UseCase
title: 法人の薬歴既定値とイベント種別を設定する
description: 法人の薬歴既定値とイベント種別を設定する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../tenant-access.md
    title: 組織・基盤の関連仕様
---

# 法人の薬歴既定値とイベント種別を設定する

監査項目 CORP-M06 に対応する。

## 事前条件・認可境界

- 主アクターは法人管理者。
- 編集対象が自法人の既定値であることを確認する。

## 基本フロー

法人設定で薬歴の確認項目等の既定値を保存する。独自イベント種別は法人の一覧に追加して管理する。

## 例外・拒否フロー

個人設定や店舗設定の変更は各自の入口を使う。既存イベントは作成時の設定を保持する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人の薬歴既定値とイベント種別を設定する | 法人の既定値を設定し、イベント作成後に設定を変更する | 作成時に解決した値が既存イベントで維持される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_medication_history_api.py の test_event_keeps_resolved_checklist_and_nsips_policy_at_creation（記載した操作・条件） | 対応する既存テストあり |
