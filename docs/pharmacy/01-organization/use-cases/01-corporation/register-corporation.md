---
type: UseCase
title: 新規契約の法人を登録する
description: ベンダースタッフが利用契約を結んだ法人（個人開設者を含む）の基本情報を登録し、法人IDを取得する。
status: stable
sources:
  - resource: ../../corporate.md
    title: 法人
  - resource: ../../vendor-auth.md
    title: ベンダー認証と権限
---

# 新規契約の法人を登録する

新しく利用契約を結んだ法人を、ベンダースタッフが管理コンソールの法人一覧（画面では「企業」）に登録する。

## 用語

- `法人（個人開設者を含む）`
- `法人区分`
- `法人名`
- `法人番号`
- `法人キー`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。

- ベンダースコープの `vendor_admin` または `vendor_member` が登録する。
- 入口は法人一覧の「新規企業を登録」。登録 API は `POST /api/corporations` で、CSRF 対策ヘッダが必要。

## 基本フロー

1. 「新規企業を登録」を開き、開設者の区分、名称、代表者名、法人Keyを入力する。法人の場合は法人番号も任意で入力できる。
2. 保存し、法人一覧の登録完了通知と登録した法人を確認する。法人IDが発行される。
3. 初回法人管理者の発行が必要になったら [ベンダー認証](../../vendor-auth.md) の発行手順に進む。

## 例外・拒否フロー

- 法人Keyや法人番号が重複する場合は登録できない。不正な値は修正してから再送信する。
- 未認証の登録は 401、CSRF 対策ヘッダを欠く登録は 403 で拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人を登録する | ベンダースタッフが法人区分の有効な基本情報を指定して登録する | 201 が返り、新しい法人IDで基本情報を取得できる | API 統合 |
| AC-02 | 重複登録を拒否する | 登録済みと同じ法人番号で別の法人を登録する | 409 が返り、新しい法人は登録されない | API 統合 |
| AC-03 | 認証と CSRF を確認する | 未認証または CSRF 対策ヘッダなしで登録する | 未認証は 401、ヘッダ欠落は 403 で拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporations_api.py の test_corporations_api_crud_and_validation_flow | API で検証済み |
| AC-01 | TC-02 | frontend/src/features/corporations/CorporationFormPage.test.tsx の「登録モードでバリデーション後に新規企業を登録できる」 | 画面フォームをコンポーネントテストで確認 |
| AC-02 | TC-01 | backend/tests/integration/test_corporations_api.py の test_corporations_api_crud_and_validation_flow | API で検証済み |
| AC-03 | TC-03 | backend/tests/integration/test_corporations_api.py の test_corporations_and_relations_require_vendor_auth_and_csrf | API で検証済み |
