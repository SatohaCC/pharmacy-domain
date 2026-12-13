---
type: UseCase
title: 管理薬剤師の交代を登録する
description: 法人管理者が前任者の就任を終了し、同じ店舗に後任者の就任を登録する。
status: stable
sources:
  - resource: ../../staff.md
    title: スタッフと就任履歴
  - resource: ../../tenant-access.md
    title: テナント・アクセス管理
---

# 管理薬剤師の交代を登録する

店舗の管理薬剤師が交代すると決まったとき、法人管理者が前任者の退任日と後任者の就任開始日を登録する。

空席時の就任登録・兼務確認・要件評価は [空席店舗の管理薬剤師就任を登録する](appoint-and-assess-managing-pharmacist.md) を参照する。

## 用語

- `店舗`
- `管理薬剤師就任`
- `法定・責任者ポスト就任`

## 事前条件・認可境界

- 主アクターは法人管理者。業務上の責任者は交代日の前後で前任・後任の管理薬剤師に切り替わる。

- 法人管理者が、自法人の店舗とスタッフを対象に行う。対象店舗に前任者の就任記録があり、後任者には就任開始日時点で有効な薬剤師資格が必要。
- 入口はスタッフ詳細の管理薬剤師欄。前任者の終了は `PUT /api/tenant/staff/{staff_id}/appointments/{appointment_id}`、後任者の就任登録は `POST /api/tenant/staff/{staff_id}/appointments`。どちらも CSRF 対策ヘッダが必要。

## 基本フロー

1. 前任者のスタッフ詳細で対象店舗を選び、既存の就任記録を開く。「訂正後の終了日（退任日・任意）」に交代日を入力して保存する。
2. 後任者のスタッフ詳細で同じ店舗を選び、就任開始日（画面の「任命開始日」）に交代日を入力する。在籍開始日と週勤務時間を入力して就任を登録する。
3. 就任履歴で、前任者の終了日と後任者の開始日が交代日でつながっていることを確認する。就任期間の終了日は期間に含まれない。

## 例外・拒否フロー

- 前任者の就任期間と重なる後任者の就任登録は 409 で拒否される。先に前任者の終了日を確認する。
- 就任開始日に有効な薬剤師資格がない場合は就任を登録できない。就任を登録できても、施設基準に関わる要件を満たさない場合は警告が表示される。
- 前任者の終了と後任者の就任登録は別々に保存される。後任者の登録に失敗した場合は、エラーを解消して就任登録を再試行し、両方の記録を確認する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 同じ店舗での交代 | 法人管理者が前任者を交代日で終了し、同じ店舗に有効な資格のある後任者の就任を同日開始で登録する | 前任者の終了の更新が 200、後任者の就任登録が 201 で成功する | API 統合 |
| AC-02 | 重複する就任の拒否 | 法人管理者が前任者の就任期間と重なる期間に後任者の就任を登録する | 409 が返り、後任者の就任は登録されない | API 統合 |
| AC-03 | 資格の確認 | 法人管理者が有効な薬剤師資格を持たないスタッフの就任を登録する | 就任登録は拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-02 | backend/tests/integration/test_staff_api.py の test_appointment_enforces_single_managing_pharmacist_per_store（前任者終了後の同日の就任登録） | API で検証済み。画面での交代一連操作は未検証 |
| AC-02 | TC-01 | backend/tests/integration/test_staff_api.py の test_appointment_enforces_single_managing_pharmacist_per_store（就任期間の重複拒否） | API で検証済み |
| AC-03 | TC-03 | backend/tests/integration/test_statutory_posts_api.py の test_managing_pharmacist_qualification_guard_warnings_and_store_admin_assist | API で検証済み |
