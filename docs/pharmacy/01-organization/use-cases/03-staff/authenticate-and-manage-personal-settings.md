---
type: UseCase
title: アカウント本人が法人システムを利用する
description: アカウント本人が法人システムを利用する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../vendor-auth.md
    title: 組織・基盤の関連仕様
---

# アカウント本人が法人システムを利用する

監査項目 STAFF-M09 に対応する。

## 用語

- `アカウント`
- `テナント`
- `ログインID`
- `利用可能店舗`

## 事前条件・認可境界

- 主アクターはアカウント本人。
- 法人Key、ログインID、パスワードを用意する。

## 基本フロー

法人ログイン後、初回はパスワードを変更する。管理区分に応じて利用可能店舗を開き、許可があれば個人設定を変更する。終了時はログアウトする。

## 例外・拒否フロー

パスワード変更が必須の間は保護機能を使用できない。店舗切替は利用可能店舗に限られる。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | アカウント本人が法人システムを利用する | 初回パスワード変更が必須のアカウントでログインする | 変更まで保護 API は拒否され、本人の変更後に利用できる | API 統合 |
| AC-02 | 個人設定 | 本人に個人設定の操作権限がある | 個人設定を保存できる | API 統合 |
| AC-03 | 店舗切替の認可 | 利用権限のある店舗と権限外店舗へアクセスする | 許可された店舗だけ表示できる | API 統合 |
| AC-04 | ログアウト | 認証済みアカウントがログアウトし、再度保護 API にアクセスする | 保護 API が拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_auth_api.py の test_tc05_force_password_change_blocks_protected_apis_until_changed（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_medication_history_api.py の test_delegated_store_settings_and_personal_settings（本人の個人設定） | 対応する既存テストあり |
| AC-03 | TC-03 | backend/tests/integration/test_tenant_store_access_api.py の test_tc01_and_tc03_store_list_filtering_and_direct_access_denial（店舗切替の認可） | 対応する既存テストあり |
| AC-04 | TC-04 | backend/tests/integration/test_auth_api.py の test_unified_auth_api_end_to_end_flow（ログアウト） | 対応する既存テストあり |
