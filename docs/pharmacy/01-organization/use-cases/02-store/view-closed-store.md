---
type: UseCase
title: 閉店した店舗の記録を参照する
description: 閲覧権限のあるアカウントが、閉店店舗の記録を参照する。
status: stable
sources:
  - resource: ../../store.md
    title: 店舗
  - resource: ../../organization-contracts.md
    title: 用語・履歴と領域間の受け渡し
  - resource: ../../tenant-access.md
    title: テナント・アクセス管理
---

# 閉店した店舗の記録を参照する

権限のあるアカウントが、閉店した店舗の過去の記録を確認する。

## 用語

- `店舗`
- `店舗営業状態`
- `利用可能店舗`
- `店舗アクセスモード`

## 事前条件・認可境界

- 主アクターは法人管理者・法人一般者・店舗管理者・店舗一般者のうち、対象店舗の閲覧を許可されたアカウント。

- 対象店舗が閉店しており、利用者がテナント側の閲覧権限を持つ。利用者の法人と対象店舗とのアクセス境界は [テナント・アクセス管理](../../tenant-access.md) に従う。
- ベンダーが対象店舗の閲覧オプションを有効にしている。閲覧 API は `GET /api/tenant/stores` と `GET /api/tenant/stores/{store_id}`。

## 基本フロー

1. テナント側の店舗一覧または店舗への直接アクセスから対象店舗を開く。
2. 店舗の記録を参照のみ（`read_only`）で確認する。

## 例外・拒否フロー

- 閲覧オプションが無効な閉店店舗・休止店舗は一覧に表示されず、直接アクセスも拒否される。準備中止の店舗は閲覧オプションを有効化できない。
- 閉店店舗への編集権限付与、店舗管理者指定、営業時間の保存は拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-04 | 閉店後の閲覧 | 閲覧権限のあるアカウントが、閲覧オプションの有効・無効それぞれの閉店店舗を一覧・直接アクセスで開くか、編集権限の付与や保存を試みる | 有効時は参照のみで閲覧でき、編集権限付与と保存は拒否される。無効時は一覧に現れず直接アクセスも拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-04 | TC-11 | backend/tests/integration/test_tenant_store_access_api.py の test_tc01_and_tc03_store_list_filtering_and_direct_access_denial と test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards | 検証済み |
