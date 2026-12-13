---
type: UseCase
title: 法人間の関係を登録する
description: ベンダー管理者が二つの法人の関係を開始日とともに記録する。
status: stable
sources:
  - resource: ../../corporate.md
    title: 法人と法人間関係
---

# 法人間の関係を登録する

ベンダー管理者が二つの法人の関係を開始日とともに記録する。

## 事前条件・認可境界

- 主アクターはベンダー管理者。

関係元・関係先の法人が登録済みであり、ベンダー管理者が操作する。

## 基本フロー

法人間関係の登録画面で関係元、関係先、関係種別、開始日と根拠を入力して登録する。親子関係では親法人を関係元に選ぶ。登録した関係を一覧で確認する。

## 例外・拒否フロー

同じ法人を両端に選ぶと拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人間の関係を登録する | 二つの登録済み法人を選んで関係を登録する | 登録に成功する。同一法人同士の登録は拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporate_relations_api.py の test_api_rejects_missing_self_and_invalid_corrections | API で検証済み |
