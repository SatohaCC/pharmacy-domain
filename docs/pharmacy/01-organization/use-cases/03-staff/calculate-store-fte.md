---
type: UseCase
title: 店舗別の常勤換算を集計する
description: 店舗別の常勤換算を集計する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../staff.md
    title: 組織・基盤の関連仕様
---

# 店舗別の常勤換算を集計する

監査項目 STAFF-M08 に対応する。

## 用語

- `勤務記録`
- `常勤換算の規則`

## 事前条件・認可境界

- 主アクターは法人管理者・法人一般者。
- 対象店舗、集計期間、目的、分母、対象資格を決める。

## 基本フロー

店舗の常勤換算を実行し、確認済み勤務実績とスタッフ別の根拠を確認する。

## 例外・拒否フロー

対象外の操作区分・テナントでは算出できない。未確認・予定の記録は根拠に含めない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗別の常勤換算を集計する | 対象期間の確認済み勤務実績を集計する | 常勤換算と計算根拠を参照できる | API 統合 |
| AC-02 | 認可境界 | 法人一般者、店舗権限のみのユーザー、または他法人のユーザーが集計を試みる | 法人一般者は集計でき、権限外のユーザーを拒否する | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_staff_api.py の test_fte_uses_confirmed_store_hours_and_replays_original_revision（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_staff_api.py の test_fte_allows_tenant_viewer_and_denies_store_user_and_other_tenant（法人一般者と権限外の境界） | 対応する既存テストあり |
