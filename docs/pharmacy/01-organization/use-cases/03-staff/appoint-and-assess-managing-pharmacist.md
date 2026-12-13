---
type: UseCase
title: 空席店舗の管理薬剤師就任を登録する
description: 空席店舗の管理薬剤師就任を登録する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../staff.md
    title: 組織・基盤の関連仕様
---

# 空席店舗の管理薬剤師就任を登録する

監査項目 STAFF-M05 に対応する。

## 用語

- `管理薬剤師就任`
- `他法人兼務申告状態`
- `店舗在籍期間`

## 事前条件・認可境界

- 主アクターは法人管理者（業務主体：管理薬剤師となるスタッフ）。
- 自法人の対象店舗に就任の空席があり、スタッフの薬剤師資格を確認する。

## 基本フロー

就任期間・店舗在籍期間・週勤務時間を入力する。兼務申告があれば申告と確認結果を記録し、対象日時点の要件評価を確認する。

## 例外・拒否フロー

資格が有効でない場合は就任登録を拒否する。施設基準に関わる要件未充足は警告として確認する。交代は別のユースケースを参照する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 空席店舗の管理薬剤師就任を登録する | 有効資格のあるスタッフの就任を登録する | 就任を登録でき、対象日時点の要件未充足は警告として得られる | API 統合 |
| AC-02 | 指定日の要件評価 | 兼務申告がある場合の指定日の要件を評価する | 申告と有効な記録を参照した評価を確認できる | API 統合 |
| AC-03 | 兼務の確認 | 兼務申告と確認結果を記録する | 確認した申告が評価に利用できる | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_statutory_posts_api.py の test_managing_pharmacist_qualification_guard_warnings_and_store_admin_assist（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_staff_api.py の test_managing_pharmacist_assessment_uses_notification_and_effective_records（指定日の要件評価） | 対応する既存テストあり |
| AC-03 | TC-03 | backend/tests/integration/test_staff_api.py の test_staff_appointment_remains_effective_across_license_renewal（兼務の確認） | 対応する既存テストあり |
