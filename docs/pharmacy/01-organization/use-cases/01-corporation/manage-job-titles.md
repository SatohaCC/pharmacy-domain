---
type: UseCase
title: 職種と既定の操作権限を設定する
description: 職種と既定の操作権限を設定する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../tenant-access.md
    title: 組織・基盤の関連仕様
---

# 職種と既定の操作権限を設定する

監査項目 CORP-M05 に対応する。

## 用語

- `職種`
- `直接操作権限`

## 事前条件・認可境界

- 主アクターはベンダースタッフ・法人管理者（各自の管理範囲内）。
- ベンダー既定テンプレートと、自法人の職種設定を区別する。

## 基本フロー

ベンダーは新規法人向けの既定職種を設定する。法人管理者は法人内の職種と既定操作権限を保存し、既存利用者への適用は対象を選んで実行する。

## 例外・拒否フロー

既定権限の変更を既存アカウントへ暗黙に適用しない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 職種と既定の操作権限を設定する | 法人の職種の既定権限を変更する | 保存済みの既存権限は保たれ、明示適用で反映される | API 統合 |
| AC-02 | 既定職種 | 既定職種を設定して法人を登録する | 新規法人に既定職種が反映される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_tenant_access_api.py の test_tc02_job_title_default_update_preserves_saved_permissions_and_applies_explicitly（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_vendor_default_job_titles_api.py の test_vendor_default_job_titles_crud_and_auto_apply_on_corporation_create（既定職種の新規法人への適用） | 対応する既存テストあり |
