---
type: UseCase
title: 法人間関係を訂正・終了する
description: 法人間関係を訂正・終了する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../corporate.md
    title: 組織・基盤の関連仕様
---

# 法人間関係を訂正・終了する

監査項目 CORP-M03 に対応する。

## 用語

- `法人間関係`
- `法人間関係改訂`

## 事前条件・認可境界

- 主アクターはベンダー管理者。
- 既存の法人間関係を特定する。

## 基本フロー

関係の訂正では対象記録を選び、終了では終了日と根拠を指定する。基準日ごとの関係と変更履歴を確認する。

## 例外・拒否フロー

入力と矛盾する期間や、根拠のない終了は拒否される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人間関係を訂正・終了する | 既存の親子関係に根拠を付けて終了日を登録する | 終了したことを確認でき、根拠のない終了は拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporate_relations_api.py の test_reopening_an_ended_relation_checks_the_new_parent（記載した操作・条件） | 対応する既存テストあり |
