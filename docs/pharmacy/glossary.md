---
type: Glossary
title: 共通用語集
description: 共通ドメイン基盤の型、分類規約、文脈によって意味が変わる語をまとめる。
status: stable
tags: [foundation, glossary]
---
# 共通用語集

組織・店舗・認証などで使う共通の型を記載する。業務領域固有の語と型は、[組織・基盤の用語集](01-organization/glossary.md)、[医薬品・チェック基盤の用語集](02-reference/glossary.md)、[患者・受給資格の用語集](03-patient-coverage/glossary.md)、[処方・調剤の用語集](04-prescription-dispensing/glossary.md)、[薬歴・服薬ケアの用語集](05-pharmaceutical-care/glossary.md)、[在宅医療・訪問契約の用語集](06-home-care/glossary.md)、[算定・会計・請求の用語集](07-reimbursement-billing/glossary.md)、[在庫・物販の用語集](08-inventory-retail/glossary.md) を参照する。

## 分類

- **Entity** は固有のIDを持ち、状態や履歴が変わっても同じ対象として追跡する。
- **VO** は値で等価性を判断する。状態の列挙型、履歴の投影、スナップショット、業務ルールを表す不変の値も含む。
- **Primitive** は一つの業務値を保持し、制約・正規化などを型に閉じ込める。
- **Identifier** は Entity を一意に識別し、他の種類のIDとの取り違えを防ぐ。
- **Concept** は既存モデルの役割や関係として表す業務語。型名には `-` を置き、実装済みの業務語はモジュール欄にコード参照を記載する。呼称として使う語は `呼称`、展開前の項目は `-` を記載する。
- **Planned** は仕様で定義済みで、まだ未実装の型。型名を記載し、モジュールには `-` を置く。実装と同じ PR で実際の分類を登録する。

## 共通基盤の型

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 識別子の基底 | `EntityId` | Identifier | `foundation/identifiers.py` | 不変かつ自己検証を行う識別子の基底クラス。 | 個別エンティティでは共通基底をそのまま使わず専用 ID 型を使う |
| 単一値型の基底 | `DomainPrimitive` | Primitive | `foundation/primitives.py` | 不変性と値による等価性を備えた単一値 Domain Primitive の基底クラス。 | 共通基盤で説明する抽象型 |
| 文字列基底 | `StringPrimitive` | Primitive | `foundation/primitives.py` | 文字列型 Domain Primitive の基底クラス。 | — |
| 非空文字列 | `NonEmptyString` | Primitive | `foundation/primitives.py` | 空文字および前後空白を許容しない文字列 Primitive の基底クラス。 | — |
| マスク付き非空文字列 | `MaskedPiiString` | Primitive | `foundation/primitives.py` | ログや例外文字列への平文漏洩を防ぐ PII マスク付き非空文字列 Primitive の基底クラス。 | マスク表示と保存・アクセス制御は別 |
| 整数型 | `IntPrimitive` | Primitive | `foundation/primitives.py` | 真偽値を除いた整数型 Domain Primitive の基底クラス。 | — |
| 有限浮動小数点型 | `FiniteFloatPrimitive` | Primitive | `foundation/primitives.py` | 真偽値および非有限値（NaN/Inf）を除いた浮動小数点 Primitive の基底クラス。 | — |
| タイムゾーン付き日時 | `AwareDatetime` | Primitive | `foundation/primitives.py` | タイムゾーン情報（aware）を持つ日時の Domain Primitive。 | — |
| 効力期間 | `EffectiveDateRange` | VO | `foundation/value_objects.py` | 日単位の半開区間 [valid_from, valid_to) を表す不変 Value Object。 | 記録日時と効力日の区別を保つ |

## 文脈によって意味が変わる語

| 業務語 | 組織・基盤での意味 | 関連する区別 |
| --- | --- | --- |
| グループ | 企業グループは法人間関係を説明する呼称 | 報酬上の同一グループ判定は制度版・基準日・対象期間に基づく判定結果 |
| ID・コード | 対象の同一性を示す型、または業務上の管理コード | 店舗ID、行政許可番号、保険薬局コードは別の識別に使う |
| 開設者 | 基準日に店舗が所属する法人の業務上の役割 | 法人のID、店舗のID、許可世代の各履歴は別々に管理する |
| アカウント・スタッフ | ログインする主体と業務に従事する人物 | 店舗への配属と操作権限は別々の業務操作 |
