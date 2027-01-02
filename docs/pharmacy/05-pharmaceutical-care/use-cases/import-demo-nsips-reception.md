---
type: UseCase
title: 架空NSIPSから受付を取り込む
description: 薬歴の閲覧権限と記載権限を持つ職員が、内部患者IDを使わずに選択した店舗と患者へ検証用の受付を追加する。
status: stable
sources:
  - resource: ../medication-history.md
    title: 薬歴記載
  - resource: ../care-event.md
    title: 受付・相談・フォローアップのイベント
  - resource: ../../03-patient-coverage/patient.md
    title: 患者
---

# 架空NSIPSから受付を取り込む

## 事前条件・認可境界

- 画面通しで本ユースケースを行う主アクターは、選択店舗で **薬歴の閲覧権限と記載権限の両方** を持つ職員とする（患者選択UI・受付確認・履歴参照には **薬歴の閲覧権限** が必要であり、受付取込操作およびAPI単体の検証には **薬歴の記載権限** が必要。確定には別途 **確定権限** と有効な保険薬剤師登録が必要）。
- 閲覧・記載・確定は分離された権限であり、記載権限のみ（閲覧権限なし）では患者選択UI・受付確認・履歴参照は行えず、閲覧権限のみ（記載権限なし）では受付取込は行えない。
- 認証済みであり、選択店舗が自法人の操作可能範囲に含まれ、対象患者が自法人内の登録済み患者であること。
- 閲覧専用の店舗では受付取込を行えない。
- 店舗管理者ロール単独では閲覧・記載・確定・受付取込は許可されない。

## 基本フロー

1. 職員が薬歴業務画面で閲覧権限と記載権限を持つ店舗を選び、患者選択UI（本日の患者一覧または患者検索）から対象患者を選択する。画面には共通識別項目（氏名［漢字・カナ］・生年月日・年齢・性別・最終来局日）を表示し、内部患者IDおよびレセコン患者番号は表示・入力・検索させない。
2. 構造化 NSIPS 受付 JSON（`file_name`・`patient`・`prescription`・`billing` を含み未知キーは不可）を入力し、受付を取り込む。
3. 保険記号・番号 `(insurance_symbol, insurance_number)` で法人スコープ内の患者を突合（未登録なら作成）し、ファイル名先頭文字（`A`/`U`/`B`/`D`）に従って処方箋受付イベントを作成・全量置換訂正・論理取消する。台帳記録できた場合は適用成否によらず HTTP 201 と `NsipsIngestResponse` を返す。同一 `(tenant_id, store_id, file_id, operation)` かつ同一内容で適用済みの再送は `already_applied=true` で無変更応答し、確定済み受付の訂正時は店舗設定の `NsipsChangePolicy`（`REOPEN` / `KEEP_COMPLETED`）に従って遷移する。
4. 選択された処方箋受付を確認し、薬歴の記載に進む。

## 例外・拒否フロー

- 画面上に内部患者IDおよびレセコン患者番号の表示欄・手入力欄・検索入力欄（一覧・確認表示を含む）を設けない。
- 記載権限のみ（閲覧権限なし）の職員は患者選択UI・受付確認・履歴参照を行えない。閲覧権限のみ（記載権限なし）・権限なし・店舗管理者ロールのみの職員、閲覧専用店舗、権限外店舗、または別法人の患者に対する取込は拒否する。
- ファイル名不正は `NSIPS_INVALID_FILENAME`（HTTP 400）、旧 `pharmacy-demo-nsips/v1` や未知キー等の JSON スキーマ違反は HTTP 422 で拒否する。
- `create` / `update` での `patient` または `prescription` 欠落、先着 `update` / `delete`（対象 `file_id` の適用済み登録なし）、未来の調剤年月日等は台帳に `status="failed"` と安全なエラー理由を記録し、HTTP 201 と `NsipsIngestResponse(status="failed", error_text=...)` を返す。

## 受入条件

- 閲覧権限と記載権限を持つ職員が新構造 JSON（`file_name`, `patient`, `prescription`, `billing`）を取り込む → 対象の処方箋受付が作成され、HTTP 201（`status="applied"`）が返り、薬歴業務画面で選択される。
- 同一 `(tenant_id, store_id, file_id, operation)` かつ同一内容で適用済みの JSON を再送する → `already_applied=true` で無変更応答される。
- `create` より先に届いた `update` / `delete` や `patient` / `prescription` 欠落を送信する → 台帳に `status="failed"` が記録され、HTTP 201 と `error_text` が返る。
- 確定済み受付への `update` で処方内容を置換する → 店舗設定の `NsipsChangePolicy`（`REOPEN` / `KEEP_COMPLETED`）に従って遷移する。
- 患者選択UI・一覧・操作欄・確認表示を確認する → 共通識別項目（氏名［漢字・カナ］・生年月日・年齢・性別・最終来局日）が表示され、内部患者IDおよびレセコン患者番号の表示欄・手入力欄・検索入力欄が存在しない。
- 記載権限のみ（閲覧権限なし）の職員が画面操作する → 患者選択UI・受付確認・履歴参照を行えない。閲覧権限のみ（記載権限なし）・権限なし・店舗管理者ロールのみ・閲覧専用店舗・権限外店舗で取り込む → 取込を拒否し、受付を作成しない。
- ファイル名不正（400）や旧 `pharmacy-demo-nsips/v1` 形式・未知キー等のスキーマ違反（422）で取り込む → 取込を拒否し、受付を作成しない。
