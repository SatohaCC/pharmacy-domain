---
type: UseCase
title: 情報セキュリティ責任者の交代を記録する
description: 情報セキュリティ責任者の交代を記録する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../staff.md
    title: 組織・基盤の関連仕様
---

# 情報セキュリティ責任者の交代を記録する

監査項目 CORP-M07 に対応する。

## 用語

- `その他法定・責任者ポスト就任`
- `責任者ポストの種別`

## 事前条件・認可境界

- 主アクターは法人管理者・ベンダースタッフ（法人ごとの許可範囲内）。
- 対象法人と後任となるスタッフを確認する。

## 基本フロー

責任者ポストの現在の就任者を確認し、同じ法人の後任へ切り替える。退任のみの場合は当該就任を終了する。

## 例外・拒否フロー

同時に複数名を就任させない。権限外の更新は拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 情報セキュリティ責任者の交代を記録する | 就任者がいる法人で後任へ切り替える | 同時に1名を超えず、権限不足の更新は拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_statutory_posts_api.py の test_security_officer_optional_max_one_handover_and_rbac（記載した操作・条件） | 対応する既存テストあり |
| AC-01 | TC-02 | backend/tests/integration/test_vendor_staff_operations_api.py の test_vendor_qualifications_job_titles_and_security_officer（ベンダーの責任者設定） | 対応する既存テストあり |
