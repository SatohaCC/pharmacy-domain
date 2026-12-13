---
type: UseCase
title: 勤務予定・勤務実績を登録・確認・訂正する
description: 勤務予定・勤務実績を登録・確認・訂正する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../staff.md
    title: 組織・基盤の関連仕様
---

# 勤務予定・勤務実績を登録・確認・訂正する

監査項目 STAFF-M07 に対応する。

## 用語

- `勤務記録`
- `勤務区分`
- `勤務・休憩時間帯`

## 事前条件・認可境界

- 主アクターは法人管理者。
- 勤務店舗と期間、予定か実績かを確認する。

## 基本フロー

勤務時間と休憩を登録し、勤務実績は確認操作で確定する。訂正時は根拠を記載して履歴を確認する。

## 例外・拒否フロー

同時刻の重複勤務は許可しない。勤務予定は確認済み勤務実績として集計しない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 勤務予定・勤務実績を登録・確認・訂正する | 勤務実績を登録して訂正する | 履歴を保持し、重複が拒否される | API 統合 |
| AC-02 | 勤務実績の確定 | 勤務実績の確認操作を実行する | 対象実績が確認済みになり、集計対象になる | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_staff_api.py の test_staff_work_rejects_concurrent_overlap_and_retains_corrections（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_staff_api.py の test_work_record_confirm_planned_overlap_and_fte_qualification_filter（勤務実績の確定） | 対応する既存テストあり |
