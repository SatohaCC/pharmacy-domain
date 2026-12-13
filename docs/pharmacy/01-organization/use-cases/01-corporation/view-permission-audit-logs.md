---
type: UseCase
title: 権限変更の監査記録を照会する
description: 権限変更の監査記録を照会する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../tenant-access.md
    title: 組織・基盤の関連仕様
---

# 権限変更の監査記録を照会する

監査項目 CORP-M08 に対応する。

## 事前条件・認可境界

- 主アクターは法人管理者・法人一般者・店舗管理者（管理対象店舗のみ）。
- 担当の法人または管理対象店舗を確認する。

## 基本フロー

権限監査ログを開き、付与や取消の実行者、対象と操作結果を確認する。

## 例外・拒否フロー

許可されていないアカウントへ監査ログの内容を開示しない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 権限変更の監査記録を照会する | 権限の付与と取消の後に法人管理者が監査ログを照会する | 両操作の監査記録を確認できる | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_tenant_access_api.py の test_tc03_corp_and_store_admin_grant_revoke_and_audit_logs（記載した操作・条件） | 対応する既存テストあり |
