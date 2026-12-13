---
type: UseCase
title: 法人の利用停止・解散・吸収合併を記録する
description: 法人の利用停止・解散・吸収合併を記録する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../corporate.md
    title: 組織・基盤の関連仕様
---

# 法人の利用停止・解散・吸収合併を記録する

監査項目 CORP-M02 に対応する。

## 用語

- `法人（個人開設者を含む）`
- `法人存続状態`
- `法人の利用状態`

## 事前条件・認可境界

- 主アクターはベンダー管理者。
- 対象法人と効力日を確認する。合併では存続法人も確認する。

## 基本フロー

利用停止はシステム利用状態を更新する。解散は存続状態を更新し、吸収合併は存続法人を指定して記録する。

## 例外・拒否フロー

自法人を承継先にした合併、存在しない承継先、または権限外の更新は拒否する。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人の利用停止・解散・吸収合併を記録する | 利用中の法人を解散として登録する | 存続状態は解散、システム利用状態は停止となる | API 統合 |
| AC-02 | 承継先の条件 | 有効でない法人を合併先として指定する | 合併が拒否される | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporation_history_api.py の test_usage_status_lifecycle_and_dissolution_sync（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_corporation_history_api.py の test_merge_requires_active_surviving_corporation（合併先の条件） | 対応する既存テストあり |
