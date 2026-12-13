---
type: UseCase
title: 店舗の開設者変更を登録する
description: ベンダースタッフが指定日から店舗の所属法人を切り替える。
status: stable
sources:
  - resource: ../../store.md
    title: 店舗
  - resource: ../../organization-contracts.md
    title: 用語・履歴と領域間の受け渡し
  - resource: ../../vendor-auth.md
    title: 共通認証・スコープ付きロール・権限管理
---

# 店舗の開設者変更を登録する

店舗を運営する法人が変わったときに、ベンダースタッフが開設者の変更を登録する。

## 用語

- `開設者`
- `店舗`
- `店舗所属法人の有効期間`
- `店舗スナップショット`

## 事前条件・認可境界

- 主アクターはベンダースタッフ。

- ベンダー管理コンソールで対象店舗を操作できる `vendor_admin` または `vendor_member` が行う。更新 API には CSRF 対策ヘッダが必要。
- 切替先の法人は存続（`active`）状態である。切替 API は `PATCH /api/stores/{store_id}/corporation`。

## 基本フロー

1. 店舗編集の「所属法人」タブで新しい法人と切替日を指定して保存する。
2. 保存後に画面を再読み込みし、新しい法人を確認する。履歴では切替日直前までが旧法人、切替日からが新法人となり、効力日と記録日時が残る。
3. 使用中の屋号は次の屋号切替まで引き継ぐ。許可・保険指定やデータの承継条件は [組織契約](../../organization-contracts.md) を参照する。

## 例外・拒否フロー

- 存続状態でない法人への切替、同日の再切替、直近の営業状態変更日より前への遡及切替は拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-02 | 指定日切替と履歴 | 営業中の店舗と存続状態の切替先法人があり、効力日を指定して開設者を切り替える | 切替日直前は旧法人、切替日以降は新法人となり、適用期間が切替日で連続する | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-02 | TC-10 | backend/tests/integration/test_stores_api.py の test_stores_api_lifecycle_bitemporal_and_corporation_transfer（基準日照会と所属期間） | 検証済み |
| AC-02 | TC-12 | frontend/e2e/stores-lifecycle.spec.ts の 「店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する」（開設者切替と再読み込み） | 検証済み |
