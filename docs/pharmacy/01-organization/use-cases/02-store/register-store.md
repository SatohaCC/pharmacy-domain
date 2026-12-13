---
type: UseCase
title: 新しい店舗を登録する
description: ベンダースタッフが開設者と屋号を指定し、開設準備中の店舗を登録する。
status: stable
sources:
  - resource: ../../store.md
    title: 店舗
  - resource: ../../organization-contracts.md
    title: 用語・履歴と領域間の受け渡し
  - resource: ../../vendor-auth.md
    title: 共通認証・スコープ付きロール・権限管理
---

# 新しい店舗を登録する

新しい店舗の情報を管理できるように、ベンダースタッフが店舗を登録する。

## 事前条件・認可境界

- 主アクターはベンダースタッフ。

- ベンダー管理コンソールで対象店舗を操作できる `vendor_admin` または `vendor_member` が行う。更新 API には CSRF 対策ヘッダが必要。
- 開設準備として登録する場合、開設者の法人は存続（`active`）状態である。登録 API は `POST /api/stores`。

## 基本フロー

1. 法人詳細から店舗登録画面を開く。使う屋号が法人にまだなければ、法人詳細の「屋号」タブで先に登録する。
2. 法人が管理する屋号を選び、店舗名を入力し、開設準備（`preparing`）として登録する。効力日の既定は日本時間の当日。過去店舗の取り込みでは、営業中または閉店を初期状態に指定できる。
3. 登録後に店舗IDと所属法人、登録履歴を確認する。開設準備が完了したら [店舗の開設を登録する](open-store.md)。

## 例外・拒否フロー

- ベンダーコンソールの一覧画面から店舗を新規登録する場合は、先に法人詳細を開く。
- 開設準備での登録時に所属法人が存続状態でない場合や、未来の効力日を指定した場合は拒否される。
- 未認証の店舗一覧取得は 401、テナントの店舗一覧取得と CSRF ヘッダを欠く登録は 403。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 店舗登録 | 存続状態の法人と屋号があり、ベンダー管理者が屋号と店舗名を指定して開設準備で登録する | 登録に成功し、店舗IDと所属法人IDが返る。店舗名の前後の空白は除かれ、登録イベントが履歴に残る | API 統合 |
| AC-05 | 認可と CSRF | 未認証またはテナントとして一覧を取得するか、ベンダーが CSRF ヘッダなしで登録する | 未認証の一覧取得は 401、テナントによる一覧取得と CSRF ヘッダなしの登録は 403 | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-10 | backend/tests/integration/test_stores_api.py の test_stores_api_lifecycle_bitemporal_and_corporation_transfer（201 と登録結果） | 検証済み |
| AC-01 | TC-12 | frontend/e2e/stores-lifecycle.spec.ts の 「店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する」（営業中を初期状態とした登録と再読み込み） | 画面の登録操作を確認。開設準備での登録は API 統合で確認 |
| AC-05 | TC-11 | backend/tests/integration/test_stores_api.py の test_stores_api_requires_vendor_auth_and_csrf | 検証済み |
