---
type: UseCase
title: 法人の基本情報を変更・訂正する
description: 法人の基本情報を変更・訂正する操作と完了条件を定める。
status: stable
sources:
  - resource: ../../corporate.md
    title: 組織・基盤の関連仕様
---

# 法人の基本情報を変更・訂正する

監査項目 CORP-M01 に対応する。

## 用語

- `法人（個人開設者を含む）`
- `法人履歴`
- `法人名`
- `法人所在地`

## 事前条件・認可境界

- 主アクターはベンダースタッフ（履歴の訂正はベンダー管理者）。
- 登記・連絡内容の変更日や、訂正する既存記録を確認する。

## 基本フロー

法人詳細で変更する項目を保存する。過去の誤記は対象の履歴を指定して訂正し、基準日と記録時点で照会する。

## 例外・拒否フロー

基本情報の変更と履歴の訂正には、対応する入口の認可が適用される。

## 受入条件（AC）と検証マッピング

| AC ID | 観点 | 条件（Given / When） | 観測可能な結果（Then） | 推奨テストレベル |
| --- | --- | --- | --- | --- |
| AC-01 | 法人の基本情報を変更・訂正する | 効力日に合わせて基本情報を変更する | 変更前後を基準日で照会できる | API 統合 |
| AC-02 | 履歴訂正 | 合併後の法人の過去記録を訂正する | 訂正を記録し、現在の法人情報を保持する | API 統合 |

### AC–TC 対応

| AC ID | TC ID | テストファイル・ケース名 | 検証状態 |
| --- | --- | --- | --- |
| AC-01 | TC-01 | backend/tests/integration/test_corporation_history_api.py の test_backdated_update_returns_current_state_period（記載した操作・条件） | 対応する既存テストあり |
| AC-02 | TC-02 | backend/tests/integration/test_corporation_history_api.py の test_corrections_after_merger_preserve_recorded_state_and_latest_identity（合併後の履歴訂正） | 対応する既存テストあり |
