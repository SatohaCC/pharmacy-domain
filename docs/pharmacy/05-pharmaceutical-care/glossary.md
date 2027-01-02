---
type: Glossary
title: 薬歴・服薬ケアの用語集
description: 薬歴・服薬指導・フォローアップ・品質の業務用語とドメイン型を対応付ける。
status: stable
tags: [05-pharmaceutical-care, glossary]
sources:
  - resource: /glossary.md
---
# 薬歴・服薬ケアの用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パスで、未実装の型は分類 **Planned**・モジュール `-` とし、実装と同じ PR で実際の分類へ昇格する。患者と受給資格の用語は [患者・受給資格の用語集](../03-patient-coverage/glossary.md)、医薬品・チェック基盤の用語は [医薬品・チェック基盤の用語集](../02-reference/glossary.md) を参照する。

## 薬歴（実装済み型）

[薬歴記載の仕様](medication-history.md)・[テナント・アクセス管理の仕様](../01-organization/tenant-access.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 薬歴患者ID | `CarePatientId` | Identifier | `medication_history/identifiers.py` | 薬歴の対象患者を法人内で参照するための ID。 | 患者ID（`PatientId`、[患者・受給資格の用語集](../03-patient-coverage/glossary.md)）と同一の内部患者IDとする（決定1）。レセコン共通患者番号とは別番号 |
| 薬歴イベントID | `CareEventId` | Identifier | `medication_history/identifiers.py` | 薬歴記載が属するイベントを一意に識別する ID。 | — |
| NSIPS変更方針 | `NsipsChangePolicy` | VO | `medication_history/value_objects.py` | 完了後の NSIPS 変更時に未完了へ戻すか完了を維持するかの方針。 | — |
| 薬歴表示順 | `HistoryOrder` | VO | `medication_history/value_objects.py` | 本人の薬歴一覧表示順（新しい順・古い順）。 | — |
| 患者一覧の並べ替え | `PatientListSortOrder` | VO | `medication_history/value_objects.py` | 患者一覧の表示順（最新受付順・氏名あいうえお順・患者ID昇順）。 | 患者IDは表示順の決定にのみ使う。 |
| 患者性別区分 | `PatientSex` | VO | `medication_history/value_objects.py` | 患者の性別区分（male・female・unknown）。レセ電 RE レコード区分コード（1・2・なし）と対応する。 | 既存互換のため既定値は unknown |
| 日別一覧記載進捗 | `DailyProgressStatus` | VO | `medication_history/value_objects.py` | 本日の患者一覧における各イベントの記載進捗区分（未記載・下書き中・確定済・差分確認待ち）。 | イベント単位の進捗状態を表す |
| 患者氏名検索クエリ | `PatientNameQuery` | VO | `medication_history/value_objects.py` | 患者氏名検索用の正規化入力語（NFKC・空白除去・カナ統一・小文字化後 2〜100 文字）。 | 監査ログ等へ生値は出力しない |
| 本文検索クエリ | `TextSearchQuery` | VO | `medication_history/value_objects.py` | 薬歴本文を語句・フレーズと AND・OR で照合する条件。 | 監査ログ等へ生値は出力しない |
| 薬品名検索クエリ | `DrugNameQuery` | VO | `medication_history/value_objects.py` | 薬品名横断検索用の正規化入力語（正規化後 2〜100 文字）。 | 監査ログ等へ生値は出力しない |
| 処方・調剤／併用薬エントリ | `MedicationEntry` | VO | `medication_history/value_objects.py` | 検索対象の薬品 3 属性（販売名・一般名・成分名、いずれか 1 つ以上必須・各 120 文字以内）。 | — |
| 業務条件・患者区分 | `CareStatusFilter` | VO | `medication_history/value_objects.py` | 本日未確定、継続的留意点あり、本日フォロー予定、かかりつけ同意中、特定管理指導対象の抽出条件。 | — |
| 薬品名検索一致区分 | `DrugMatchCategory` | VO | `medication_history/value_objects.py` | 薬品名横断検索の一致区分（処方・調剤／薬歴内併用薬・OTC／頭書き併用薬）。 | — |
| 記載チェック項目 | `CheckItem` | Primitive | `medication_history/primitives.py` | イベント種別ごとの記載チェック項目名。 | — |
| イベント種別名 | `EventTypeName` | Primitive | `medication_history/primitives.py` | 法人独自イベント種別の表示名。 | — |
| 薬歴記載設定 | `CareSettings` | VO | `medication_history/value_objects.py` | 設定された項目だけを保持し未設定項目は上位から継承する記載設定。 | 変更は追記で行い既存イベントの解決値は変えない |
| 解決済み薬歴記載設定 | `ResolvedCareSettings` | VO | `medication_history/value_objects.py` | イベント作成時点の版と適用値（チェックリスト・NSIPS 変更方針）。 | — |
| 検査値項目 | `LabItem` | VO | `medication_history/value_objects.py` | 検査値マスタの1項目（名称・単位・基準範囲）。 | — |
| 店舗マスタ | `StoreMasters` | VO | `medication_history/value_objects.py` | 店舗設定のマスタ系（検査値・問診票・今回記載欄）。 | 各100件以内・重複なし |
| フッター表示項目 | `FooterItem` | VO | `medication_history/value_objects.py` | 患者詳細フッターの表示可否。並び順は列挙順。 | 少なくとも1項目を表示 |
| 独自イベント種別 | `CustomEventType` | Entity | `medication_history/entities.py` | 法人内の独自イベント種別。利用停止後も既存イベントが参照する。 | 共通種別と区別 |
| 患者臨床プロファイル（頭書き） | `ClinicalProfile` | VO | `medication_history/value_objects.py` | テナント共通の患者頭書きおよび基本識別属性（公開参照キー `pat_` 形式・氏名漢字・カナ・生年月日・性別・身長・体重・住所・電話番号・楽観的排他用の版番号・継続的留意点有無・かかりつけ同意先と期間・特定管理指導対象と有効期間・更新日時・アレルギー・副作用反応・併用薬）。 | 閉店・休止店舗の薬歴除外でも参照可能。頭書き番号・保険記号番号・内部患者IDは画面・URL・監査ログに非露出 |
| 指導当時の頭書きスナップショット | `ClinicalProfileSnapshot` | VO | `medication_history/value_objects.py` | 確定時点のアレルギー・副作用・併用薬・継続的留意点の有無と取得日時。 | 現在頭書きが更新されても確定済み薬歴に保存した値を保持する。 |
| 薬歴下書き | `MedicationDraft` | VO | `medication_history/value_objects.py` | イベントに一件だけ存在する薬歴記載（代行入力を含む）。 | 確定後は上書きできない |
| 薬歴イベント | `CareEvent` | Entity | `medication_history/entities.py` | イベントと薬歴記載の確定を一緒に管理する。確定後は原記載を残す。 | 処方・調剤の正本とは別 |
| 追記・訂正ID | `MedicationRevisionId` | Identifier | `medication_history/identifiers.py` | 確定済み薬歴への追記・訂正履歴を一意に識別する ID。 | — |
| イベント関連ID | `CareEventLinkId` | Identifier | `medication_history/identifiers.py` | イベント間関連を一意に識別する ID。 | — |
| フォローアップ記録ID | `FollowUpRecordId` | Identifier | `medication_history/identifiers.py` | フォローアップ実施記録を一意に識別する ID。 | — |
| 追記・訂正種別 | `RevisionKind` | VO | `medication_history/value_objects.py` | 確定済み薬歴への追記・訂正の別（追記・訂正）。 | — |
| 追記・訂正理由 | `RevisionReason` | Primitive | `medication_history/primitives.py` | 追記・訂正を行う理由。訂正の経緯追跡のため必須とする。 | — |
| NSIPS受信版 | `NsipsReceiptVersion` | Primitive | `medication_history/primitives.py` | 同一受付内での NSIPS 受信順序を表す 1 以上の整数。 | — |
| 確定済み薬歴の追記・訂正 | `MedicationRevision` | Entity | `medication_history/entities.py` | 原記載を変更せず追記型履歴として保持する。確定は実施薬剤師本人が行う。 | 確定済み行の物理上書きは禁止 |
| NSIPS差分確認 | `NsipsDifferenceConfirmation` | VO | `medication_history/value_objects.py` | 記載修正が不要な場合の差分確認だけで再完了するための確認記録。 | 記載内容自体は変更しない |
| イベント関連種別 | `CareEventRelationType` | VO | `medication_history/value_objects.py` | イベント間関連の種別（関連・フォローアップ元）。 | — |
| イベント間関連 | `CareEventLink` | Entity | `medication_history/entities.py` | 同一テナント・同一患者の範囲で張るイベント間関連。 | 関連で権限は変わらない |
| フォローアップ引継ぎ | `FollowUpHandover` | Entity | `medication_history/entities.py` | フォローアップの店舗間引継ぎ。引継ぎ先の実施記録は別イベントとして残す。 | 引継ぎで元薬歴への権限は付与しない |
| 検査値ID | `LabResultId` | Identifier | `medication_history/identifiers.py` | 検査値の追記行 1 件を一意に識別する ID。 | — |
| 検査値シリーズID | `LabResultSeriesId` | Identifier | `medication_history/identifiers.py` | 初回登録と後続訂正を束ねる検査値シリーズ ID。 | 初回行は `series_id == id` とする |
| 検査値項目名 | `LabItemName` | Primitive | `medication_history/primitives.py` | 検査値の項目名（1〜60文字の表示可能文字）。 | 初期項目 eGFR・Cr・HbA1c および汎用名称の自由入力に用いる |
| 検査値単位 | `LabResultUnit` | Primitive | `medication_history/primitives.py` | 検査値の単位（1〜30文字の表示可能文字）。 | — |
| 検査値出典 | `LabResultSource` | Primitive | `medication_history/primitives.py` | 検査値の出典・根拠（1〜120文字の表示可能文字。検査結果用紙・お薬手帳・医療機関連携等）。 | evidence として必須で永続化する |
| 検査値測定値 | `LabMeasuredValue` | VO | `medication_history/value_objects.py` | 検査値の測定数値（有限 Decimal・0以上1,000,000以下・小数4桁以内）。 | 不正値・負値・NaN・無限大を拒否する |
| 検査値 | `LabResult` | Entity | `medication_history/entities.py` | 患者の検査値1回分を表す追記専用エンティティ。未来検査日は登録・訂正を拒否し、訂正は追記型で行い物理上書きを禁止する。 | 店舗マスタ `LabItem` への紐付けは任意。一覧ではシリーズ最新改訂の有効値のみを表示する |
| 処方監査ID | `PrescriptionAuditId` | Identifier | `medication_history/identifiers.py` | 処方監査記録 1 件を一意に識別する ID。 | — |
| 疑義照会ID | `PrescriptionInquiryId` | Identifier | `medication_history/identifiers.py` | 処方監査に連動する疑義照会記録 1 件を一意に識別する ID。 | — |
| 処方監査確認内容 | `PrescriptionAuditNote` | Primitive | `medication_history/primitives.py` | 相互作用・重複・禁忌の確認内容と判断根拠（1〜2000文字、改行可・制御文字不可）。 | evidence として必須で永続化する |
| 疑義照会内容 | `PrescriptionInquiryContent` | Primitive | `medication_history/primitives.py` | 処方医等への疑義照会内容（1〜2000文字、改行可・制御文字不可）。 | evidence として必須で永続化する |
| 疑義照会回答内容 | `PrescriptionInquiryResponse` | Primitive | `medication_history/primitives.py` | 疑義照会に対する回答・対応内容（1〜2000文字、改行可・制御文字不可）。 | 回答未受領時は未設定可 |
| 処方監査確認区分 | `AuditCheckStatus` | VO | `medication_history/value_objects.py` | 相互作用・重複・禁忌それぞれの確認結果区分（問題なし・要注意確認済・疑義あり）。 | 自動判定エンジンではなく薬剤師の確認結果を表す |
| 処方監査 | `PrescriptionAudit` | Entity | `medication_history/entities.py` | 受付に対する相互作用・重複・禁忌の確認結果と確認内容を保持する追記専用エンティティ。未来日時の登録・履歴表示を禁止し、同一受付の重複登録を拒否する。 | 自動判定エンジンは含まない。04 領域の用語集方針（決定1）に従い 05 に配置する |
| 疑義照会 | `PrescriptionInquiry` | Entity | `medication_history/entities.py` | 処方監査に連動して処方医等へ行う照会内容・回答・処方変更有無を保持する追記専用エンティティ。未来日時の登録・表示を禁止し、記録元店舗のみ登録可とする。 | 処方・調剤・照会参照（参照概念）とは別に照会自体を定義する |
| 残薬確認ID | `RemainingMedicationStatusId` | Identifier | `medication_history/identifiers.py` | 残薬確認記録 1 件を一意に識別する ID。 | — |
| 残薬数 | `RemainingMedicationQuantity` | Primitive | `medication_history/primitives.py` | 残薬数（1〜120文字、単一行の制御文字不可）。 | 受付1件に複数薬剤をまとめる運用に対応する |
| 残薬確認理由 | `RemainingMedicationReason` | Primitive | `medication_history/primitives.py` | 残薬確認の理由・未確認理由（1〜1000文字、改行可・制御文字不可）。 | evidence として永続化する |
| 次回確認計画 | `NextConfirmationPlan` | Primitive | `medication_history/primitives.py` | 残薬確認の次回確認計画（1〜1000文字、改行可・制御文字不可）。 | 未確認時は必須とする |
| 残薬状況 | `RemainingMedicationStatus` | Entity | `medication_history/entities.py` | 受付に対する確認有無・残薬有無・残薬数・理由・次回確認計画を保持する追記専用エンティティ。未来受付・未実施予定への登録を禁止し、同一受付の重複登録を拒否する。 | 法定確認事項の内訳。受付ごとに1件のみ登録する |
| NSIPS取込台帳 | `NsipsImportFile` | Entity | `nsips/entities.py` | 受信ファイル1件の取込状態・一括フラグ（`is_bulk`）・生データ・対象受付・失敗理由を保持する台帳集約。 | 生データは `repr`・監査・エラー応答へ出さない。失敗からの再処理を許可し適用済みの再遷移は拒否する |
| NSIPS取込台帳ID | `NsipsImportFileId` | Identifier | `nsips/identifiers.py` | NSIPS取込台帳レコード1件を一意に識別する ID。 | — |
| NSIPS操作区分 | `NsipsOperation` | VO | `nsips/value_objects.py` | ファイル名先頭1文字（大小無視）から判定される正規化済み操作（`create`・`update`・`delete`）。 | `B_`（一括）は `is_bulk=True` で識別し、適用済み `A_` 登録が無ければ `create`、あれば `update` として扱う |
| NSIPS取込状態 | `NsipsImportStatus` | VO | `nsips/value_objects.py` | 取込台帳の処理状態（処理待ち `pending`・適用済み `applied`・失敗 `failed`）。 | — |
| NSIPSファイル名 | `NsipsFileName` | Primitive | `nsips/primitives.py` | 受信ファイル名（1〜255文字、制御文字・パス区切り不可）。 | — |
| NSIPSファイルID | `NsipsFileId` | Primitive | `nsips/primitives.py` | ファイル名から抽出した論理識別子（1〜100文字、先頭英数字、英数字・ドット・ハイフン・アンダースコア）。 | （店舗・ファイルID・操作・一括フラグ）の組で再送を冪等に扱う |
| NSIPS取込失敗理由 | `NsipsFailureReason` | Primitive | `nsips/primitives.py` | 取込失敗時の安全な失敗理由（1〜500文字、制御文字不可）。 | 生データや患者識別子を含めない |
| NSIPS保険記号 | `NsipsInsuranceSymbol` | Primitive | `nsips/primitives.py` | 健康保険証の記号（全角英数字を半角化・trim、空文字許容）。 | 記号なし保険を許容する |
| NSIPS保険番号 | `NsipsInsuranceNumber` | Primitive | `nsips/primitives.py` | 健康保険証の番号（全角数字を半角化・空白除去、空文字不可）。 | 保険者番号とは別 |
| NSIPS患者性別区分 | `GenderEnum` | VO | `nsips/value_objects.py` | NSIPS 患者性別区分（`male`・`female`・`unknown`）。 | — |
| NSIPS算定区分 | `BillingPointCategory` | VO | `nsips/value_objects.py` | NSIPS 算定点数区分（`base` 基本料・`addition` 加算）。 | — |
| NSIPS薬品情報区分 | `DrugInfoCategory` | VO | `nsips/value_objects.py` | NSIPS 薬品情報区分（`drug`・`medical_material`）。 | 未知値は `drug` へフォールバック |
| 診療報酬点数表区分 | `MedicalScoreType` | VO | `nsips/value_objects.py` | 別表1: 診療報酬点数表区分（`1` 医科・`3` 歯科）。 | 未知値は `1` へフォールバック |
| 性別コード | `GenderCode` | VO | `nsips/value_objects.py` | 別表5: 性別コード（`1` 男・`2` 女）。 | 未知値は `1` へフォールバック |
| 一部負担金区分コード | `CopayCategoryCode` | VO | `nsips/value_objects.py` | 別表6: 一部負担金区分コード（`1`・`2`・`3`・`5`）。 | — |
| 保険種別コード | `InsuranceTypeCode` | VO | `nsips/value_objects.py` | 別表7: 保険種別コード（`1`・`2`・`7`）。 | — |
| 被保険者区分 | `InsuredType` | VO | `nsips/value_objects.py` | 別表8: 被保険者／被扶養者区分（`1`・`2`）。 | — |
| 職務上事由コード | `WorkReasonCode` | VO | `nsips/value_objects.py` | 別表9: 職務上事由コード（`1`・`2`・`3`）。 | — |
| 残薬確認対応フラグ | `ResidualDrugAction` | VO | `nsips/value_objects.py` | 別表11: 残薬確認対応フラグ（`1`・`2`）。 | — |
| 処方箋備考種別コード | `RemarkTypeCategory` | VO | `nsips/value_objects.py` | 別表12: 処方箋備考種別コード（`1` 一包化・`2` 粉砕）。 | — |
| 剤形区分コード | `DosageFormCategory` | VO | `nsips/value_objects.py` | 別表13: 剤形区分コード（`1`〜`6`・`9`）。 | — |
| 用法補足区分コード | `UsageSupplementCategory` | VO | `nsips/value_objects.py` | 別表14: 用法補足区分コード（`1`〜`9`）。 | — |
| 薬品コード種別 | `MedicineCodeType` | VO | `nsips/value_objects.py` | 別表15: 薬品コード種別（`1`・`2`・`4`・`6`・`7`）。 | — |
| 薬品補足区分コード | `MedicineSupplementCategory` | VO | `nsips/value_objects.py` | 別表16: 薬品補足区分コード（`1`〜`8`）。 | — |
| NSIPS患者情報 | `NsipsPatient` | VO | `nsips/value_objects.py` | 正規化済み患者・保険情報（氏名100字・住所255字・全角カナ・生年月日 `1900-01-01 <= d <= as_of`）。 | 未来日検証は `as_of` 引数で受ける |
| NSIPS麻薬施用情報 | `NsipsNarcoticInfo` | VO | `nsips/value_objects.py` | 麻薬処方箋時の免許番号・患者住所・電話番号。 | — |
| NSIPS処方箋備考 | `NsipsRemark` | VO | `nsips/value_objects.py` | 処方箋備考の連番・種別コード・テキスト。 | — |
| NSIPS用法補足 | `NsipsRpUsageSupplement` | VO | `nsips/value_objects.py` | RP剤ごとの用法補足（区分コード・補足テキスト・JAMI補足用法・部位コード）。 | — |
| NSIPS薬品補足 | `NsipsDrugSupplement` | VO | `nsips/value_objects.py` | 薬品明細ごとの補足情報（区分コード・補足テキスト・JAMI補足用法コード）。 | — |
| NSIPS薬品明細 | `NsipsDrug` | VO | `nsips/value_objects.py` | RP剤に属する薬品明細（`uneven_doses` 先頭5要素切り詰め・補足リスト）。 | — |
| NSIPS RP剤グループ | `NsipsRpGroup` | VO | `nsips/value_objects.py` | RP番号1〜999の剤単位情報（用法・用法補足・薬品明細リスト）。 | — |
| NSIPS処方調剤情報 | `NsipsPrescription` | VO | `nsips/value_objects.py` | 処方箋交付・調剤日・麻薬情報・備考・RP剤リストを束ねる構造化情報。 | — |
| NSIPS算定点数明細 | `NsipsBillingPoint` | VO | `nsips/value_objects.py` | 算定コード・項目名・点数・算定区分の明細。 | — |
| NSIPS算定点数情報 | `NsipsBilling` | VO | `nsips/value_objects.py` | 算定点数明細リストを保持する情報。 | — |

## 薬歴・服薬ケア（未実装）

[薬歴記載の仕様](medication-history.md)・[イベント・外部連携の仕様](care-event.md)・[服薬指導・交付の仕様](medication-counseling.md)・[フォローアップの仕様](follow-up.md)・[品質・インシデントの仕様](quality.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| SOAP記載 | `SoapNote` | Planned | `-` | S（訴え）・O（客観事実）・A（薬学的分析）・P（指導・次回確認事項）の構造化記載。 | 現行実装は CheckItem→文字列の自由項目。SOAPは法的必須形式ではなく表現として分ける。型名は推測。根拠: medication-history.md |
| 法定確認事項 | `StatutoryConfirmation` | Planned | `-` | 残薬・副作用／体調変化・併用薬確認・お薬手帳提示・相談要点等の法定確認の記録。 | 「残薬なし」「該当なし」も明記必須。法定確認事項の記録が不変条件になる。型名は推測。根拠: medication-history.md |
| 継続的留意点の引き継ぎ | `CarryOverPrecaution` | Planned | `-` | 前回薬歴の継続的留意点を次回確認計画として提示し、今回の確認結果（確認済み／継続観察／未確認理由）を今回記録に残す引き継ぎ。 | 次回確認計画として提示され、確認結果が今回記録に残る形とする。仕様に型名既出。根拠: medication-history.md |
| 加算別構造化算定根拠 | `FeeJustification` | Planned | `-` | 算定する加算コードごとの必須構造化フィールド（特定薬剤管理指導1〜3、吸入、乳幼児、重複防止、麻薬等）。 | 仕様に型名既出。07算定と境界確認が要る。根拠: medication-history.md |
| 代行入力 | `-` | Concept | `-` | 事務員等の代行入力と保険薬剤師承認の区別。未承認滞留を監視する。 | 実装は MedicationDraft.on_behalf_of_user_id。根拠: medication-history.md |
| 記載者・確定者 | `-` | Concept | `-` | 薬歴記載者と確定権限を持つ確定者を分離し、付け替えしない。 | 実装は author_id／confirmed_by。根拠: medication-history.md |
| 指導場所 | `CounselingLocation` | Planned | `-` | 対面窓口／オンライン／患家訪問／施設訪問の別。 | 独立した用語として追加し、服薬指導の指導形態とは統合しない。型名は推測。根拠: medication-history.md |
| 不足事項の注意喚起 | `-` | Concept | `-` | イベント種別ごとの記載事項に不足がある場合、確定時に注意を促す。 | 設定版固定は ResolvedCareSettings で既存。根拠: medication-history.md |
| 処方・調剤・照会参照 | `-` | Concept | `-` | 疑義照会ID・残薬調整IDの単一ソース参照による処方箋・調剤録・薬歴の3者一致。 | 04領域の型が正本。参照概念のみで、照会自体は疑義照会（`PrescriptionInquiry`）と区別する。根拠: medication-history.md |
| トレーシングレポート | `TracingReport` | Planned | `-` | 処方医・他職種へ提供した服薬情報等提供文書の写し・要点。 | 型名は推測。服薬情報等提供料と連動。根拠: medication-history.md |
| 過去紙薬歴の保管 | `PaperHistoryArchive` | Planned | `-` | 電子化以前・併用分の紙薬歴の保管場所と最終記入日＋3年（公費5年）廃棄ロック。 | 型名は推測。根拠: medication-history.md |
| NSIPS受信履歴 | `NsipsReceiptHistory` | Planned | `-` | 受信元・受信日時・受信順序と上書き前のデータを保持し差分比較できる受信履歴。 | 受信版・差分確認は既存。履歴本体が不足。型名は推測。根拠: care-event.md |
| イベント完了 | `-` | Concept | `-` | 薬歴確定をもってイベント完了とする。NSIPS変更時は方針により未完了へ戻す。 | NsipsChangePolicy は既存。根拠: care-event.md |
| 服薬指導実施 | `MedicationCounseling` | Planned | `-` | 指導形態・実施薬剤師・実施日時・対象者を持つ指導実施記録。 | 仕様に型名既出。根拠: medication-counseling.md |
| お薬手帳確認・記載 | `NotebookRecord` | Planned | `-` | 手帳提示有無（紙／電子）・3月以内判定材料・記載有無。 | 仕様に型名既出。根拠: medication-counseling.md |
| かかりつけ薬剤師同意 | `KakaritsukeAgreement` | Planned | `-` | 同意取得・同意書保管・24時間対応周知・有効／撤回／終了状態。同意種別で他の同意と区別する。 | 仕様に型名既出。`PatientConsent` は独立に作らず本型へ統合する（決定4）。根拠: medication-counseling.md |
| 特定指導実施記録 | `SpecializedGuidance` | Planned | `-` | 麻薬・特定薬剤管理指導・乳幼児・吸入等の指導種別と実施記録。 | 仕様に型名既出。FeeJustification と対。根拠: medication-counseling.md |
| 薬剤交付記録 | `MedicationDelivery` | Planned | `-` | 交付日時・方法（窓口／配送／訪問）・受取確認。 | 仕様に型名既出。根拠: medication-counseling.md |
| フォローアップ計画 | `FollowUpPlan` | Planned | `-` | 目的・確認事項・予定日時・担当・状態（予定／実施済／連絡不能／再予定）。 | 仕様に型名既出。根拠: follow-up.md |
| フォローアップ実施記録 | `FollowUpRecord` | Planned | `-` | 元の薬歴に関連づける独立した実施記録。実施店舗・薬剤師・日時・確認結果を持つ。 | ID（FollowUpRecordId）と引継ぎは既存、本体が不足。根拠: follow-up.md |
| インシデント報告 | `IncidentReport` | Planned | `-` | 起票店舗・発生店舗・管理主体・状態を持つ報告。 | 仕様に型名既出。根拠: quality.md |
| 原因調査 | `IncidentInvestigation` | Planned | `-` | 確認した事実・発生要因・根拠。 | 仕様に型名既出。根拠: quality.md |
| 是正措置 | `CorrectiveAction` | Planned | `-` | 緊急対応・再発防止策・担当・期限・実施結果。 | 仕様に型名既出。根拠: quality.md |
| 効果確認 | `EffectivenessReview` | Planned | `-` | 確認方法・結果・判断者・完了日時。 | 仕様に型名既出。根拠: quality.md |
| 下書きの生成経路と確定責任 | `-` | Concept | `-` | 薬歴下書きの生成経路（AI生成／チェック転記／手入力）と、確定責任を負う確定者の境界。AI生成の下書きをそのまま確定記録にしない。 | 会話→SOAP生成AIの標準化（各社調査、2025-26年）を受けた概念。生成経路によらず確定は確定者が行う |
| ハイリスク薬 | `HighRiskDrug` | Planned | `-` | 特に安全管理が必要な医薬品（ハイリスク薬）の分類と対象薬。 | 型名は推測。根拠: Xlibハイリスク薬DB（12カテゴリ）。規制・安全管理プロファイル（`DrugSafetyProfile`）と対にする |
| 薬剤情報提供書 | `DrugInformationSheet` | Planned | `-` | 患者へ交付する薬剤情報提供書の内容と交付記録。 | 型名は推測。根拠: Xlib患者向け薬の説明DB（薬剤情報提供書版） |
| 患者向け薬の説明 | `PatientDrugExplanation` | Planned | `-` | 患者向けに平易化した薬の説明文（医療用・OTC）。 | 型名は推測。根拠: Xlib患者向け薬の説明DB、OTC薬の説明DB |
| 服薬指導ガイダンス | `CounselingGuidance` | Planned | `-` | 薬剤別・ハイリスク薬・コンプライアンス等の服薬指導の着眼点と説明材料。 | 型名は推測。根拠: Xlib服薬指導ガイダンスDB群 |
| アドヒアランス | `Adherence` | Planned | `-` | 患者が治療方針を理解・納得して服薬を継続する状態とその評価。 | 型名は推測。指示への遵守を指すコンプライアンスと区別する |
| ポリファーマシー | `-` | Concept | `-` | 多剤併用により有害事象等のリスクが高まる状態。 | 根拠: Xlib老年症候群リスク薬DB、日本版抗コリン薬リスクスケールDB |
| 老年症候群 | `-` | Concept | `-` | 高齢者に特有の症候群（9症候）の総称で、リスク薬の照合相手になる。 | 根拠: Xlib老年症候群リスク薬DB |
| 抗コリン薬リスクスコア | `AnticholinergicRiskScore` | Planned | `-` | 抗コリン作用を持つ薬剤の負荷を数値化したスコアと総負荷。 | 型名は推測。根拠: Xlib日本版抗コリン薬リスクスケールDB |
| 持参薬鑑別 | `BroughtMedicationReview` | Planned | `-` | 患者が持参した薬剤の識別・鑑別とその結果の記録。 | 型名は推測。根拠: Xlib薬剤識別DB、医療用医薬品製剤写真DB |
| 自動車運転注意 | `DrivingCaution` | Planned | `-` | 自動車運転等に関する注意喚起（運転禁止／運転注意）の区分と対象薬。 | 型名は推測。根拠: Xlib自動車運転等注意喚起DB |
