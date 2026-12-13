---
type: UseCase
title: 店舗の休止を登録する
description: 休止が決まった営業中の店舗を休止中として記録する。
status: stable
sources:
  - resource: ../../store.md
    title: 店舗
  - resource: ../../organization-contracts.md
    title: 用語・履歴と領域間の受け渡し
  - resource: ../../vendor-auth.md
    title: 共通認証・スコープ付きロール・権限管理
---

# 店舗の休止を登録する

ベンダースタッフは、営業を休止した店舗を休止中として登録する。

## 用語

- `店舗`
- `店舗営業状態`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。

- ベンダー管理コンソールで対象店舗を操作できる `vendor_admin` または `vendor_member` が行う。更新 API には CSRF 対策ヘッダが必要。
- 対象店舗は営業中である。
- 店舗編集の「店舗設定」は `PATCH /api/stores/{store_id}/settings` を使う。営業状態だけを効力日付きで変更する API は `PATCH /api/stores/{store_id}/business-status`。

## 基本フロー

1. 店舗編集の「店舗設定」で営業状態を「休止中」に変更して保存する。画面操作の効力日は日本時間の当日で、任意の根拠メモを添えられる。
2. 保存し、画面を再読み込みして休止中であることを確認する。

## 例外・拒否フロー

- 開設準備中の店舗を直接休止中にはできない。
- 未来の効力日や許可されない状態遷移を指定した場合は、営業状態は変わらない。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-03 | 営業状態の変更 | 営業中の店舗に休止を指定する | 指定日から休止中になる。開設準備中の店舗への休止は拒否される。 | 単体（ドメイン） |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-03 | TC-12 | backend/tests/domain/store/test_stores.py の test_store_business_status_allows_all_eight_valid_transitions と test_store_business_status_rejects_invalid_transitions | 検証済み |
| AC-03 | TC-12 | frontend/e2e/stores-lifecycle.spec.ts の 「店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する」（休止への変更と再読み込み） | 検証済み |
