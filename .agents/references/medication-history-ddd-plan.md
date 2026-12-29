# 薬歴コンテキスト DDD 是正方針（#837）

本書は Issue #837 の成果物として、薬歴コンテキスト（`medication_history`）の患者集約・Domain Primitive 導入・Application Service 分割・標準ファイル再配置の方針を正本として記録する。本書自体は方針決定のみであり、挙動を変更しない。実装は本書 §3 の後続 Issue 分割案 7 件で行う。

前提として、PR #848（#836：公開 ID を `identifiers.py` へ移設する作業）が並行オープン中である。本書の方針は PR #848 のマージ後を前提とする。着手順の詳細は §3 と §4 を参照する。

## 0. 実コード精査ベースライン

数値は本ブランチ（`origin/main` 起点）で実測したものである。PR #848 マージ後に行番号がずれる場合は、実装 Issue で再実測してから着手する。

| 対象 | 実測値 | 内容 |
| --- | --- | --- |
| `backend/app/domain/medication_history/identifiers.py` | 20 行 | `MedicationRevisionId`（9 行目）・`CareEventLinkId`（14 行目）・`FollowUpRecordId`（19 行目）の 3 件のみ。`CarePatientId` と `CareEventId` はまだ `model.py` 側にある（PR #848 で移設予定） |
| `backend/app/domain/medication_history/model.py` | 741 行 | `CarePatientId`（24 行目）・`CareEventId`（29 行目）、列挙型、`MedicationEntry`（100 行目）、`CheckItem`（173 行目）・`EventTypeName`（184 行目）、`CareSettings`（196 行目）・`ResolvedCareSettings`（220 行目）・`CustomEventType`（230 行目）、`ClinicalProfile`（293 行目）、検索クエリ VO、`MedicationDraft`（464 行目）、`ClinicalProfileSnapshot`（481 行目）、`CareEvent`（502 行目） |
| `backend/app/domain/medication_history/revisions.py` | 302 行 | `RevisionReason`（43 行目）・`NsipsReceiptVersion`（54 行目）、`MedicationRevision`（81 行目）、`NsipsDifferenceConfirmation`（163 行目）、`CareEventLink`（219 行目）、`FollowUpHandover`（245 行目） |
| `backend/app/domain/medication_history/text_search.py` | 132 行 | `TextSearchQuery`（92 行目）と全文検索の正規化・抽出補助関数 |
| `backend/app/application/medication_history/contracts.py` | 707 行 | DTO 47 クラスと `MedicationHistoryPort`（557 行目・公開 31 メソッド）。生型のみで Domain 型を import しない |
| `backend/app/application/medication_history/ports.py` | 229 行 | `MedicationHistoryRepository`（31 行目・41 メソッド）と `MedicationHistoryUnitOfWork`（223 行目） |
| `backend/app/application/medication_history/reception.py` | 92 行 | `ImportedReception`（11 行目）・`NsipsCsvReceipt`（48 行目）等の外部パーサー境界 DTO |
| `backend/app/application/medication_history/service.py` | 2,954 行 | モジュール私的関数 35 件（156 行目〜792 行目）と `MedicationHistoryService`（824 行目・公開 31 メソッド）。公開メソッド集合は `contracts.py` の Port と一致する |
| `backend/app/infrastructure/persistence/medication_history_repository.py` | 1,213 行 | `SqlAlchemyMedicationHistoryRepository`（302 行目） |
| `backend/app/infrastructure/persistence/auth_unit_of_work.py` | 320 行 | `SqlAlchemyMedicationHistoryUnitOfWork`（286 行目）。`AUTH_WRITE_LOCK_KEY`（29 行目・109 行目）と PostgreSQL の `STORE_WRITE_LOCK_KEY`（30 行目・301 行目） |

依存方向は `backend/pyproject.toml` の `import-linter` 6 契約（110 行目〜）で守られている。特に「Application public contracts must remain self-contained」（174 行目〜）により、`contracts.py` は `app.domain` を import できず生型維持が制約として固定されている。

## 1. AC-01: 患者集約の境界・不変条件・認可境界

### 1.1 現状の課題

- `ClinicalProfile`（`backend/app/domain/medication_history/model.py` 293 行目〜）は `tenant_id` と `patient_id` を持たず、凍結データクラスの値オブジェクトとして扱われている。Repository は外から `(tenant_id, patient_id)` を渡して読み書きする（`backend/app/application/medication_history/ports.py` 32 行目〜、`backend/app/infrastructure/persistence/medication_history_repository.py` 829 行目〜）。
- 版番号の加算が分散し、同じ旧版から Service と Repository がそれぞれ `+ 1` を重複算出している。`CareEvent` の状態遷移メソッド（`model.py` 616 行目・620 行目・646 行目・669 行目・675 行目・681 行目・705 行目・741 行目）に加え、`update_patient_profile` は構築時に版を据え置き（`service.py` 1907 行目）、監査の `after`（1930 行目）と返却時に `version + 1` で組み直す（1934 行目）。一方 Repository の `save_profile` は `WHERE version = profile.version` で照合し（`medication_history_repository.py` 829 行目〜842 行目、照合は 841 行目）、保存時に `columns["version"] = profile.version + 1` を書く（835 行目）。CSV 氏名同期 `_sync_csv_patient_name`（`service.py` 2338 行目〜2356 行目）も `replace(profile, ...)` で版を据え置いたまま同じ `save_profile` 経路を通るため、棚卸しには通常更新と CSV 氏名同期の両方を含める（§1.2-A）。
- `_validate_measure`（`model.py` 241 行目〜）が `int` を暗黙に `Decimal` へ変換し、`object.__setattr__` で凍結インスタンスを書き換えている。身長・体重の検証責務が集約メソッドではなく補助関数に散らばっている。
- 認可判定（店舗アクセスモード、有効な権限、保険薬剤師資格、患者可視性）が `service.py` のモジュール私的関数に散在し、閲覧・記載・確定の 3 段階の区別がメソッドごとに埋もれている。

### 1.2 決定: 2 独立集約＋追記専用履歴

1 つの巨大集約にはしない。患者頭書きの更新、イベントの記載・確定、追記履歴はライフサイクルと競合の粒度が異なるため、次の 3 層に分ける。

#### (A) `ClinicalProfile` 集約（患者頭書き・基本属性）

`ClinicalProfile` を集約ルートへ昇格させる。

- 識別子は `(tenant_id, patient_id)` とし、不変の `public_ref`（患者公開参照キー）を所有する。
- 所有データは氏名・カナ・生年月日・性別・アレルギー・有害事象・併用薬・継続的留意の要否・かかりつけ同意期間・特定管理指導期間・身長・体重・住所・電話番号・更新日時・版番号とする。
- `care_patient_external_ids` は集約の所有データに含めない。外部識別子は受付取込の都度つながる連携情報であり（`backend/app/infrastructure/persistence/database.py` 1768 行目〜、`ports.py` 159 行目〜)、患者頭書きそのものとは寿命が異なる。連携の探索と登録は Repository の独立した責務として残す。
- 集約メソッドは `register`（新規患者の登録）、`update_profile`（頭書き更新）、`sync_name_from_nsips`（NSIPS 由来の氏名同期）とする。現在の `_sync_csv_patient_name`（`service.py` 2338 行目〜2356 行目）は CSV 受付時の氏名上書きであり、集約メソッド化の際にこの名称へ改める。いずれも更新前の版を表す `AggregateVersion` を受け取り（または保持し）、新しい版を持つ集約を返却する。
- 値と期間の整合（同意期間・管理期間の開始日と終了日の順序、身長・体重の範囲）は集約の生成時・更新時に検証する。現在の `__post_init__`（`model.py` 319 行目〜）と `_validate_clinical_profile_detail`（260 行目〜）の検証を集約メソッドへ寄せる。
- 過去の確定スナップショットへは波及させない。確定時点の頭書きは現行の `ClinicalProfileSnapshot.from_profile`（`model.py` 481 行目・491 行目〜）で複写され、後続の頭書き更新は過去のイベントへ影響しない（`service.py` 1864 行目）。再配置後は `value_objects.py` の `ClinicalProfileSnapshot` を値（Primitive / VO）だけから生成する純粋な VO とし、頭書きからの抽出は `entities.py` の `ClinicalProfile.to_snapshot(captured_at=...)`（または Application 層マッパー）へ移すことで `entities -> value_objects` の一方向依存を守る（§3.4）。
- 版番号の加算は集約メソッドのみが所有する。通常更新（`update_profile`）でも CSV 氏名同期（`sync_name_from_nsips`）でも、集約メソッドが新しい版を持つ集約を返却し、Repository の `save_profile` は更新前の `expected_version`（`AggregateVersion`）を `WHERE version = expected_version` で照合したうえで、集約が返した新しい `profile.version` をそのまま保存する（`save_profile(..., expected_version=...)`）。現行の保存時の `+ 1`（`medication_history_repository.py` 835 行目・841 行目）と呼び出し側の組み直し（`service.py` 1930 行目・1934 行目）は廃止する。集約が加算済みの新しい版だけを返し、従来どおり `profile.version` で照合すれば `WHERE` 照合が必ず競合失敗するため、照合値と保存値を分離する契約を必須とする。

#### (B) `CareEvent` 集約（受付・記載・確定・NSIPS 状態遷移）

既存の `CareEvent`（`model.py` 502 行目〜）を集約ルートとして維持し、その不変条件を本書で正本化する。

- 設定版の固定: 作成時点で解決済み設定 `ResolvedCareSettings`（220 行目〜）を保持し、後から法人・店舗設定が変わっても当該イベントの適用値は変わらない。
- 予定単独と実績の排他: 未実施予定イベントは下書きと確定状態を持てない（530 行目〜533 行目）。予定単独への下書き登録は実施日時を記録して実績イベントへ遷移する（599 行目〜617 行目）。
- 未来日時禁止（INV-E3）: `_reject_if_future`（572 行目〜）により未来日時の予定・実績イベントへの下書き登録と確定を拒否する。境界値テストで固定する。
- 下書きと代行入力: `MedicationDraft`（464 行目〜）は入力者と代行対象者を保持し、本人を代行対象にすることを拒否する（476 行目〜477 行目）。確定済みイベントへの下書き・再確定は版ガードで拒否する（579 行目〜581 行目）。
- 確定とスナップショット不変性: 確定時は必須チェック項目の確認（635 行目〜641 行目）を行う。頭書きが存在する場合は確定時点スナップショット（629 行目〜648 行目）を作成するが、頭書きが存在しない場合は `profile_snapshot=None` を許容する。これは現行確定処理（`service.py` 2458 行目〜2463 行目）が頭書きなしでも確定できる契約であり、`CareEvent.confirm` の引数 `clinical_profile_snapshot: ClinicalProfileSnapshot | None`（`model.py` 629 行目）でも許容されている。確定後の記載は物理上書きしない。
- NSIPS 再受信・CSV 上書き・差分確認再完了: `apply_nsips_change`（650 行目〜）は受信版の単調増加を検証し、設定方針（`REOPEN` / `KEEP_COMPLETED`）に従って状態を遷移させる。`apply_csv_overwrite`（684 行目〜）は未確定イベントの内容置換と確定済みイベントの再完了待ち遷移を切り替える。`reconfirm_nsips_difference`（708 行目〜）は記載内容を変更せず差分確認だけで再完了する。再配置後の対象照合とガード保持の責務は §3.4 の循環依存解消ルール 1 で定める。

#### 追記専用履歴（`entities.py` / `value_objects.py`）

原記録を上書きせず追記で残すレコード群は履歴として分離する。

- `MedicationRevision`（`revisions.py` 81 行目〜）: 確定済み薬歴への追記・訂正。確定は実施薬剤師本人・記録元店舗・有効な保険薬剤師登録を満たす場合のみ（144 行目〜158 行目）。
- `CareEventLink`（219 行目〜）: 同一テナント・同一患者のイベント間関連。関連先の所属店舗や権限は変えない。
- `FollowUpHandover`（245 行目〜）: 店舗間引継ぎの実施記録。元店舗の薬歴への追記・訂正権限を付与しない（276 行目〜278 行目）。
- `NsipsDifferenceConfirmation`（163 行目〜）も差分確認の追記レコードとして同じ履歴ファイルへ置く。

#### 周辺設定モデルの分離

次のモデルは集約ではなく設定値として切り分ける。

- `CareSettings`（`model.py` 196 行目〜）と `ResolvedCareSettings`（220 行目〜）
- `CustomEventType`（230 行目〜）
- `HistoryOrder`（40 行目〜）

#### 巨大集約にしない理由と結合方針

- 同時更新競合: 頭書き更新とイベント確定は異なる操作者が同時に行う。1 集約にすると版競合の範囲が患者全体へ広がり、無駄な競合拒否が増える。
- 履歴整合性: イベントは確定後に追記履歴が積み上がる。頭書きと同居させると履歴の適用範囲が曖昧になる。
- データ量とライフサイクルの差: 頭書きは患者あたり 1 件だが、イベントと履歴は際限なく増える。
- 結合は `CarePatientId` 参照のみとする。`CareEvent.patient_id`（507 行目）が境界であり、`ClinicalProfile` はイベントを持たない。集約間の整合は確定時のスナップショット複写でのみ行う。

### 1.3 認可境界（Application 層 `policies.py` へ閉じ込める）

認可はドメイン集約には入れず、Application 層の新規モジュール `policies.py` へ閉じ込める。現在の散在箇所は `_require_store`（`service.py` 205 行目〜）、`_require_permission`（227 行目〜）、`_require_insurance_pharmacist`（239 行目〜）、`_require_settings_access`（705 行目〜）、`_require_patient_visible`（745 行目〜）などである。

- 店舗アクセスモードは `StoreAccessMode` の `FULL` / `READ_ONLY` / `DENIED`（`backend/app/domain/tenant_access/value_objects.py` 106 行目〜111 行目）で判定し、`is_allowed_in_store_mode`（151 行目〜）で操作ごとの可否を決める。
- 閲覧・記載・確定の 3 段階を分離し、確定系は操作ごとに権限・資格を区別する（NB1）。閲覧は `MEDICATION_HISTORY_READ`、記載は `MEDICATION_HISTORY_WRITE` を基本とする。`confirm`（`service.py` 2453 行目）と `confirm_revision`（2549 行目）は `MEDICATION_HISTORY_CONFIRM` に、保険薬剤師資格（`_require_insurance_pharmacist`、`service.py` 2454 行目・2550 行目）を加え、記録元店舗の確認（`confirm` は店舗付きでイベントを取得する `_require_event` 717 行目〜720 行目、`confirm_revision` は `revisions.py` 144 行目〜148 行目の記録元店舗検証）と本人確認（`confirm_revision` は `revisions.py` 154 行目〜158 行目）を満たす場合にのみ許可する。一方 `reconfirm_nsips_difference`（`service.py` 2647 行目〜）は確定系の再完了操作でありながら、現行は `MEDICATION_HISTORY_WRITE`（2658 行目）＋保険薬剤師資格（2659 行目）で実行される。この区別を `policies.py` の操作別ポリシーとして保持し、権限へ一律に寄せない。資格と権限の実照会は Application 層が担い、Domain には判定済みの事実だけを渡す（`revisions.py` 6 行目〜7 行目）。
- 店舗設定の認可は #824 決定 5・AC-01 に従う。設定系ルート（`backend/app/presentation/routes/medication_history.py` 671 行目〜718 行目・`service.py` 2852 行目〜2928 行目）は次の 3 区分に分ける。
  - 法人単位マスタ管理（#824 の店舗設定認可切替の対象外・既存の法人権限を維持）: `GET /settings/corporation`（`service.py` 2855 行目〜2856 行目。法人管理者に加え法人閲覧者 `ctx.is_corp_viewer` の閲覧権限も維持）、`PUT /settings/corporation`、`POST /settings/event-types`、`POST /settings/event-types/{event_type_id}/stop`（更新・追加・停止 3 ルートは法人管理者権限を維持）。あわせて個人設定 `GET/PUT /settings/personal`（`routes` 720 行目〜729 行目）と閲覧用 `GET /stores/{store_id}/event-types`（709 行目〜717 行目）も維持し、切替対象に含めない。
  - #824 で先に適用する店舗設定の認可（後続 #2 完了後、#6 より前に着手する場合）: #824 の新・店舗設定画面が呼び出す店舗設定参照・変更 API（新設ルート、または既存 `GET /settings/stores/{store_id}`・`PUT /settings/stores/{store_id}` を共用する場合は #824 自身のスコープ内で先行して `policies.py` に店舗設定権限ポリシーを実装・適用）では、法人管理者単独および設定変更権限なし職員を拒否し、警告のみ表示して設定内容を見せない（反証テスト必須、INV-A1）。#824 の新画面から呼ぶ認可契約は旧分岐を根拠にせず、`policies.py` が権限と管理店舗の両方を確認し、法人管理者単独では内容を返さない。
  - 後続 #6 で切り替える旧ルート: 既存店舗設定ルート `GET /settings/stores/{store_id}`・`PUT /settings/stores/{store_id}` に残る旧分岐（`_require_store` の `STORE_SETTINGS_MANAGE` 法人管理者単独分岐、`service.py` 219 行目〜224 行目、および `get_settings` における `ctx.is_corp_viewer` 分岐、`service.py` 2858 行目〜2866 行目）を `policies.py` の店舗権限ポリシーへ一本化する（#824 で先に切替済みの経路は重複変更しない）。法人設定 4 ルートは切替対象に含めない。既存設定 API を保全する範囲は DTO・導線の互換に限る（`contracts.py` の生型 DTO と既存画面の呼び出し形を移行期間中維持する。§3.5・§4.2 論点 1）。
- 存在を隠蔽する 404（INV-X1）を維持する。他法人・権限外の患者やイベントは「見つからない」として扱い、自法人内で権限が不足する場合との使い分けをポリシーに集約する。
- 監査ログの患者識別子は操作区分ごとに次表のとおり扱う。「患者を特定する操作は一律に患者 ID を記録する」規約は採らない。現在の `_audit`（`service.py` 792 行目〜821 行目）は `patient_id` を引数として持つ。

| 操作区分 | 監査ログの `patient_id` | 根拠・現行箇所 |
| --- | --- | --- |
| 一覧・検索系（`list_daily_events` / `list_patients` / `search_*` / `filter_patients_by_status`） | `None` | #823 INV-E6。現行は `list_daily_events` 954 行目など一覧・検索系で `None` を記録 |
| 記載・確定系（`record_draft` / `confirm` 等） | `None` を維持する（内部患者 ID を記録しない） | #823 AC-02（画面・URL・監査ログとも内部患者 ID 非露出）・INV-E6（記載・確定の監査ログに患者識別情報を含めない）。現行 `record_draft`（`service.py` 2416 行目〜2425 行目）と `confirm`（2469 行目〜2478 行目）は既に `patient_id=None` であり、これを変更しない |
| 旧記載・確定・履歴操作（`create_revision` `service.py` 2524 行目・`confirm_revision` 2565 行目・`list_revisions` 2589 行目、および旧 `import_reception` 2008 行目・`_create_event` 既定 2120 行目・`import_csv_reception` 2197 行目／2237 行目・`record_nsips_change` 2621 行目・`reconfirm_nsips_difference` 2680 行目・`register_event_link` 2738 行目・`handover_follow_up` 2827 行目） | 現行は内部患者 ID を記録 → 後続 #6 で `patient_id=None` へ統一する（`resource_id` は `revision.id` / `event.id` / `link.id` / `handover.record_id` 等の対象 ID） | 現行はいずれも `_audit` の `patient_id` 引数へ内部患者 ID（`event.patient_id.value` 等）を渡している。`_create_event` は既定（`hide_patient_in_audit=False` 2060 行目）で内部患者 ID を記録し、`create_patient_event` 経由（1967 行目で非表示）のみ `None` である。旧 `register_patient`（1067 行目）は現行すでに `patient_id=None` のため維持対象とし、#6 の統一範囲に含めて `None` 契約を固定する。反証テスト（INV-E6）必須 |
| 患者詳細・閲覧系（`get_patient_detail`） | `None`（公開参照キー `resource_id` のみ） | 現行仕様を維持する。`get_patient_detail` の監査（`service.py` 1808 行目〜1817 行目）は `resource_id=profile.public_ref` とし `patient_id=None` とすることで、公開参照キーによる大量閲覧検知を可能にしつつ内部患者 ID を露出しない |
| 患者詳細・閲覧系（旧 API の `read_patient`） | 現行は内部患者 ID を記録 → 後続 #6 で `patient_id=None` にするとともに `resource_id` の `patient.value` フォールバックを廃止し、必ず `PatientPublicRef`（公開参照キー）のみを記録する | 現行は `patient_id=patient.value`（`service.py` 1707 行目）に加え `resource_id=profile.public_ref or patient.value`（1705 行目、監査は 1698 行目〜1716 行目）としており、`public_ref` が空の場合に `resource_id` にも内部患者 ID が入る。未発行行は事前のバックフィルまたは発行を前提とする。反証テスト（内部患者 ID が `patient_id`・`resource_id` のいずれにも入らないこと）必須 |
| 維持対象（すでに非露出済み） | 現行のまま維持する | `list_daily_events`・`list_patients`・`search_*`・`filter_patients_by_status`・`get_patient_detail`・`update_patient_profile`（`service.py` 1920 行目）・`create_patient_event`（`hide_patient_in_audit=True` 1967 行目）・`record_draft`・`confirm` はいずれも `patient_id=None` であり、これを変更しない |

上記 2 件の抜けの移行後契約の担当は後続 #6 とし、反証テストを必須とする（§3.5 #6・§4.2 論点 2）。#5 は監査挙動を変更しない。

## 2. AC-02: Domain Primitive 導入対象と優先順位

### 2.1 境界原則

- `contracts.py` は生型を維持する。`backend/pyproject.toml` の import-linter 契約「Application public contracts must remain self-contained」（174 行目〜）により `contracts.py` は Domain 型を import できないため、DTO は `str`・`int`・`Decimal` 等のまま Presentation 層と交換し、Domain Primitive への変換は Application 層の入口（Service・Mapper）で行う。
- `reception.py` は外部パーサー境界の DTO として生型のまま保持する。`ImportedReception`（11 行目〜）・`NsipsCsvReceipt`（48 行目〜）は外部形式の写しであり、Primitive 化は取込時の変換境界で行い、パーサー側の契約は変えない。

### 2.2 既存 Primitive と未 Primitive 化フィールドの棚卸し

既存 Primitive は次の 4 件である。基底クラスは `backend/app/domain/foundation/primitives.py`（`DomainPrimitive` 13 行目・`StringPrimitive` 35 行目・`NonEmptyString` 53 行目・`IntPrimitive` 83 行目・`AwareDatetime` 114 行目）。

| 既存 Primitive | 定義場所 | 備考 |
| --- | --- | --- |
| `CheckItem` | `model.py` 173 行目〜 | 80 文字以内の表示可能文字 |
| `EventTypeName` | `model.py` 184 行目〜 | 60 文字以内の表示可能文字。`CustomEventType.name` のみ使用 |
| `RevisionReason` | `revisions.py` 43 行目〜 | 500 文字以内の表示可能文字 |
| `NsipsReceiptVersion` | `revisions.py` 54 行目〜 | 1 以上の整数。ただし `CareEvent.nsips_receipt_version` は生 `int` で、検証もインライン（`model.py` 658 行目〜663 行目） |

未 Primitive 化の生型フィールドは次のとおりである（実測）。

| 対象 | フィールド | 現在の型と課題 |
| --- | --- | --- |
| `ClinicalProfile` | `public_ref`（`model.py` 312 行目） | `str`。形式検証が `_validate_clinical_profile_detail` に散在（262 行目〜265 行目） |
| `ClinicalProfile` | `height_cm`・`weight_kg`（313 行目〜314 行目） | `Decimal \| None`。`_validate_measure` の暗黙変換と上限引数（241 行目〜） |
| `ClinicalProfile` | `full_name`・`full_name_kana`（298 行目〜299 行目） | `str`。長さ・形式の制約なし |
| `ClinicalProfile` | `address`・`phone`（315 行目〜316 行目） | `str`。200 文字・30 文字の検証が補助関数に散在（280 行目〜283 行目） |
| `ClinicalProfile` | `allergies`・`adverse_reactions`（296 行目〜297 行目） | `tuple[str, ...]` の素の文字列要素。空除去は呼び出し側（`service.py` 1878 行目〜） |
| `ClinicalProfile` | `version`（317 行目） | `int`。1 以上検証が補助関数に散在（284 行目〜289 行目） |
| `CareEvent` | `event_type_id`・`event_type_name`（509 行目〜510 行目） | `str`。`EventTypeName` と対応せず、種別 ID の型がない |
| `CareEvent` | `public_ref`（526 行目） | `str`。採番は `service.py` 2362 行目（`cev_` + 16 進 12 文字）だが Domain 側の検証なし |
| `CareEvent` | `source_content_hash`（527 行目） | `str \| None`。`service.py` 564 行目の SHA-256 16 進文字列だが型なし |
| `CareEvent` | `nsips_receipt_version`（519 行目） | `int \| None`。既存の `NsipsReceiptVersion` を使っていない |
| `CareSettings` / `ResolvedCareSettings` | `version` 系（199 行目・223 行目〜224 行目） | `str \| None`。設定版の型がない |
| `CustomEventType` | `id`（233 行目） | `str`。種別 ID の型がない |
| `MedicationRevision` / `NsipsDifferenceConfirmation` | `base_event_version`（`revisions.py` 100 行目・177 行目） | `int`。検証は `_validate_base_version`（63 行目〜） |
| `FollowUpHandover` | `receiving_event_id`（`revisions.py` 259 行目） | `str`。非空・表示可能のみで `CareEventId` を使っていない（269 行目〜273 行目） |
| `ClinicalProfile` | かかりつけ同意期間・特定管理指導期間（307 行目〜311 行目） | `date \| None` のペア。順序検証が `__post_init__`（322 行目〜333 行目）に直書き |

### 2.3 P1: 識別子・版番号・外部連携キー（型不整合の解消を優先）

| 対象 | 導入する型 | 根拠 |
| --- | --- | --- |
| `ClinicalProfile.public_ref` | `PatientPublicRef` | 既存の正規表現 `^pat_[0-9a-f]{12}$`（`model.py` 238 行目）を型へ閉じ込める。発行前の一時的な空文字の扱いは §4 の確認論点 3 に従う |
| `CareEvent.public_ref` | `CareEventPublicRef` | 採番形式 `cev_` + 16 進 12 文字（`service.py` 2362 行目）を型へ閉じ込める |
| `FollowUpHandover.receiving_event_id` | 既存の `CareEventId` へ変更 | 新規 Primitive ではなく識別子の型統一 |
| `CareEvent.nsips_receipt_version` | 既存の `NsipsReceiptVersion \| None` へ変更 | インライン検証（`model.py` 658 行目〜663 行目）を型へ寄せる |
| `ClinicalProfile.version`・`CareEvent.version`・`base_event_version` 一式 | `AggregateVersion` | 1 以上の整数。`_validate_base_version`（`revisions.py` 63 行目〜）と頭書きの版検証（`model.py` 284 行目〜289 行目）を置き換える |
| `CareEvent.source_content_hash` | `ContentSha256Hash` | SHA-256 16 進 64 文字（`service.py` 564 行目）を検証する |
| 保険記号・保険者番号 | `InsuranceSymbol`・`InsuranceNumber` | 受付境界 DTO の項目（`reception.py` 58 行目〜59 行目）を Domain 側の外部識別子として型付ける。DTO 自体は生型維持 |
| レセコン患者番号 | `RececonPatientNumber` | `reception.py` 53 行目の `rececon_patient_id` に対応する Domain 側の型 |
| 外部患者キー | `ExternalPatientKey`（VO、`value_objects.py`） | `care_patient_external_ids` の種別（`insurance` / `rececon`）と値を束ねるため、Primitive ではなく VO として分類する。集約の所有データにはしない（§1.2-A） |
| 受付ソース ID | `SourceReceiptId` | `ImportedReception.receipt_id`（`reception.py` 12 行目）と `add_event` の `source_receipt_id`（`ports.py` 152 行目）に対応する |
| 種別 ID | `EventTypeId` | `CareEvent.event_type_id`・`CustomEventType.id`・`CareSettings.resolve` の引数（`model.py` 210 行目）を統一する |
| 設定版 | `CareSettingsVersion` | `CareSettings.version` と `ResolvedCareSettings` の版フィールド（223 行目〜224 行目）を統一する |

### 2.4 P2: 患者属性の値検証（集約昇格と同時に導入）

| 対象 | 導入する型 | 検証内容 |
| --- | --- | --- |
| 身長・体重 | `BodyHeightCm`・`BodyWeightKg` | Finite な `Decimal`、小数 1 桁まで、身長は 0 超〜300.0 以下、体重は 0 超〜500.0 以下（現行上限は `model.py` 268 行目・275 行目）。暗黙の `int`→`Decimal` 変換は入口の変換で明示する |
| 氏名 | `PatientFullName`・`PatientFullNameKana` | 患者氏名・カナ氏名の文字列制約。未設定表現は §4 の確認論点 3 |
| 住所・電話 | `PatientAddress`・`PatientPhoneNumber` | 現行の 200 文字以内・30 文字以内（`model.py` 280 行目〜283 行目）を型へ寄せる |
| アレルギー・有害事象 | `AllergyItem`・`AdverseReactionItem` | `tuple[str, ...]` の要素型。空要素の除去を生成時に行い、呼び出し側（`service.py` 1878 行目〜）の加工を不要にする |
| 同意期間・管理期間 | `OptionalDateRange` | 両端が任意の期間ペアの順序検証（現行は `model.py` 322 行目〜333 行目）。半開区間の `EffectiveDateRange`（`backend/app/domain/foundation/value_objects.py` 45 行目〜）とは意味が異なるため、薬歴専用の両端任意期間として定義し、使い分けを実装時に確定する |

### 2.5 P3: 対象外（Primitive 化しない線引き）

- 既存の検索クエリ VO の内部表現: `PatientNameQuery`（`model.py` 410 行目〜）・`DrugNameQuery`（436 行目〜）・`TextSearchQuery`（`text_search.py` 92 行目〜）は既に生成時に検証する値オブジェクトであり、内部の生文字列を外部へ広げない。再配置先は §3.4 のとおり `PatientNameQuery`・`DrugNameQuery`・正規化関数を `value_objects.py`、`TextSearchQuery` と全文検索補助関数を `services.py` とする。
- 自由記載本文: `MedicationDraft.entries` の値や追記本文は長さ上限のみを守る自由文であり、業務的な型を与えない。
- 処方明細の書式揺れ項目: `MedicationEntry` の用法・日数・数量等の文字列項目（`model.py` 106 行目〜111 行目）と `NsipsCsvDrugRow`（`reception.py` 35 行目〜）は外部書式の写しであり、Domain で型付けしない。
- 未永続化の CSV 参考項目とエラー DTO: `CsvRowError`（`reception.py` 26 行目〜）・`NsipsCsvValidationError`（77 行目〜）は境界 DTO に留める。
- `contracts.py` の全クラス: import-linter 制約により生型を維持する（§2.1）。

## 3. AC-03: Service 分割・QueryPort 投影化・私的関数 import 解消・標準ファイル再配置・後続 Issue 分割

### 3.1 `service.py` 分割構造

現行 `service.py`（2,954 行・公開 31 メソッド）は関心別モジュールへ分割し、`service.py` 自体は薄い Facade（公開 Port の委譲のみ）とする。コンストラクタの依存（UnitOfWork ファクトリ・時計・ID 生成器・受付パーサー・CSV パーサー、`service.py` 827 行目〜839 行目）は Facade が保持し、各コマンド・クエリへ渡す。

| モジュール | 責務 | 移行対象（現行行番号は `service.py`） |
| --- | --- | --- |
| `contracts.py` | 公開 DTO と Inbound Port（現行どおり・生型維持） | 変更なし |
| `ports.py` | Outbound Port と UnitOfWork 配線 | 現行 `MedicationHistoryRepository`（`ports.py` 31 行目〜・41 メソッド）を下記の 3 系統へ仕分けし、Application 層には照会 QueryPort・設定・個人表示順 Port と `MedicationHistoryUnitOfWork`（223 行目〜）を残す。集約・履歴の保存・復元 22 メソッドの置き場は Domain `repositories.py` とする（§3.4） |
| `reception.py` | 外部パーサー境界 DTO（現行どおり） | 変更なし |
| `policies.py` | 認可境界（§1.3） | `_require_store`（205 行目）・`_require_permission`（227 行目）・`_require_insurance_pharmacist`（239 行目）・`_require_settings_access`（705 行目）・`_require_tenant_store`（726 行目）・`_require_patient_visible`（745 行目）・`_require_visible_event`（758 行目）・`_readable_store_names`（294 行目）。後続 Issue #2 では現行補助の暫定切り出しのみを行い、認可仕様の本集約は #6 とする（§3.5） |
| `mappers.py` | Domain から DTO への変換 | `_patient_identity_view`（322 行目）・`_detail_profile_view`（342 行目）・`_patient_list_items`（371 行目）・`_patient_list_item`（423 行目）・`_format_measure`（337 行目）・`_medication_entry_view`（567 行目）・`_event_view`（581 行目）・`_revision_view`（648 行目）・`_link_view`（665 行目）・`_settings_input`（676 行目）・`_settings_view`（694 行目） |
| `queries.py` | 患者・イベントの検索と詳細取得 | `list_daily_events`（854 行目）・`list_patients`（981 行目）・`search_patients`（1081 行目）・`search_by_drug`（1180 行目）・`filter_patients_by_status`（1416 行目）・`search_by_text`（1552 行目）・`read_patient`（1666 行目）・`get_patient_detail`（1737 行目）・`list_revisions`（2581 行目）・`list_event_links`（2757 行目） |
| `patient_commands.py` | 患者頭書きの変更 | `register_patient`（1039 行目）・`update_patient_profile`（1856 行目）。氏名同期 `_sync_csv_patient_name`（2338 行目）は受付コマンドから集約メソッド経由で呼ぶ |
| `event_commands.py` | イベントの作成・記載・確定・履歴 | `create_patient_event`（1937 行目）・`create_event`（1973 行目）・`record_draft`（2374 行目）・`confirm`（2442 行目）・`create_revision`（2491 行目）・`confirm_revision`（2543 行目）・`record_nsips_change`（2604 行目）・`reconfirm_nsips_difference`（2647 行目）・`register_event_link`（2705 行目）・`handover_follow_up`（2768 行目） |
| `reception_commands.py` | 受付・CSV 取込 | `import_reception`（1985 行目）・`import_csv_reception`（2125 行目）と補助メソッド `_require_registered_patient`（2044 行目）・`_create_event`（2050 行目）・`_import_csv_receipt`（2153 行目）・`_resolve_csv_patient`（2259 行目）・`_receipt_content_hash`（534 行目）・公開参照キーの採番 `_new_public_ref`（2358 行目）・`_new_patient_public_ref`（2366 行目） |
| `settings_commands.py` | 設定と表示順 | `get_settings`（2852 行目）・`set_settings`（2870 行目）・`add_event_type`（2901 行目）・`stop_event_type`（2912 行目）・`list_store_event_types`（2929 行目）・`get_personal`（2938 行目）・`set_personal`（2945 行目） |
| `service.py` | 薄い Facade | `_operation`（842 行目〜852 行目）の文脈生成を保持し、公開 31 メソッドを各担当モジュールへ委譲する |

現行 `MedicationHistoryRepository` の 41 メソッド（`ports.py` 31 行目〜）は、そのまま Domain `repositories.py` へ移さず、次の 3 系統へ仕分ける（22 + 12 + 7 = 41、過不足なし）。

- Domain `repositories.py`（集約・追記履歴の保存・復元と外部患者キー連携、22 メソッド）: `add_profile` / `get_profile` / `get_profile_by_public_ref` / `save_profile` / `find_patient_by_external_id` / `link_external_id` / `add_event` / `get_event` / `get_event_any_store` / `get_event_by_receipt` / `get_event_by_public_ref` / `update_event` / `update_event_csv_state` / `update_event_nsips_state` / `add_revision` / `confirm_revision` / `get_revision` / `list_revisions` / `add_nsips_confirmation` / `add_event_link` / `list_event_links` / `add_follow_up_handover`。`save_profile` は §1.2-A の `expected_version` 契約で受ける。
- Application `ports.py` — 照会 QueryPort（現行 12 メソッドを SQL 投影へ置換し廃止する）: `get_profiles` / `list_profiles_for_search` / `list_latest_actual_events_for_patients` / `list_events_in_period` / `list_events_for_text_search` / `list_events_for_status_filter` / `list_confirmed_revisions_for_events` / `list_daily_events_page` / `list_events_for_patients` / `list_events` / `list_events_page` / `count_all_events_for_patient`。検索・ページ投影・個人表示順まで集約 Repository に混在させず、§3.2 の専用 QueryPort 投影へ寄せる。
- Application `ports.py` — 設定・個人表示順 Port（7 メソッド）: `get_settings` / `add_settings` / `list_custom_event_types` / `add_custom_event_type` / `stop_custom_event_type` / `get_personal_order` / `set_personal_order`。
- Application `ports.py` — `MedicationHistoryUnitOfWork`: 上記ポートの束ねとトランザクション境界（223 行目〜）。

移行・廃止順は、#3 / #4 で集約・履歴 Repository を Domain `repositories.py` へ分離しつつ暫定互換を維持し、#5 で QueryPort 投影へ切り替えて旧全件取得メソッドを廃止し、#7 で `MedicationHistoryUnitOfWork` の継承を縮小する（§3.5）。

監査記録の補助 `_audit`（792 行目〜）は、各担当モジュールから共有される基盤として Facade 側に残すか、§3.3 の公開記録 Port へ寄せる。インラインで `AuditLog` を直接構築している箇所（946 行目・1149 行目・1380 行目・1631 行目・1699 行目・2416 行目・2469 行目）も同じ扱いに統一する。統一時に監査ログへ記録する識別子は §1.3 の操作区分表に従う。

### 3.2 全件読み込み 7 箇所のテーブルと QueryPort 投影化方針

| # | メソッド（`service.py`） | 現行の読み込み | 課題 | QueryPort 投影化方針 |
| --- | --- | --- | --- | --- |
| 1 | `list_patients`（981 行目） | `_patient_list_items` 内で `list_profiles_for_search`（379 行目）を全件取得し、Python で絞り込み・並べ替え・ページ切り分け | 患者数が増えると全頭書きをメモリへ載せる | 一覧行（氏名・生年月日・最終来局日・代表イベント等）を SQL で投影し、店舗可視性フィルタ・並べ替え・ページ切り分けを SQL 側で行う |
| 2 | `search_patients`（1081 行目） | `list_profiles_for_search`（1101 行目）の候補全件を Python で氏名一致判定 | 検索語に一致しない候補まで全件読む | 正規化済み検索語での一致判定を投影クエリへ押し込み、一致した患者の一覧行だけを返す |
| 3 | `search_by_drug`（1180 行目） | `list_profiles_for_search`（1290 行目）と関連イベントを全取得し、Python で薬品一致を判定 | 併用薬・調剤薬・記載テキストの横断判定を全件走査 | 薬品名の一致区分ごとに投影を作り、一致した患者・イベントだけを SQL 側で選ぶ。区分の内訳は行として返す |
| 4 | `filter_patients_by_status`（1416 行目） | `list_profiles_for_search`（1452 行目）と `list_events_for_status_filter`（1468 行目）を全取得し、`_collect_event_statuses`（254 行目〜）で Python 判定 | 区分判定の再利用範囲が広く、全件走査と確定改訂の再読込が重なる | 区分ごとの選定基準日判定を投影クエリへ寄せ、代表イベント ID を行に含めて返す |
| 5 | `search_by_text`（1552 行目） | `list_events_for_text_search`（1576 行目）で期間内の全イベントと有効本文を Python で走査（`_matching_text_events` 177 行目〜・`TextSearchQuery.matches`） | 期間内の本文を全件メモリへ載せ、抜粋生成も Python 側 | キーワード一致の選定を投影側へ寄せ、抜粋は一致イベント分だけ生成する。全文検索の SQL 差異は §4 のリスクで検証する |
| 6 | `list_daily_events`（854 行目） | 当日ページ自体は `list_daily_events_page`（884 行目）で投影済みだが、`get_profiles`（907 行目）と `list_events_for_patients`（908 行目）で当該患者の履歴を全件再読込し、店舗名も権限なしに全店舗から引く（896 行目〜905 行目） | ページ表示に必要な最終来局日等のために履歴全件を読む。店舗名の可視性が他クエリと不統一（§4 論点 2） | 最終来局日・店舗名を一覧行の投影へ含め、履歴全件の再読込をなくす（現行の店舗可視性・店舗名取得範囲を維持したまま投影化し、可視範囲の統一は #6 で行う） |
| 7 | `read_patient`（1666 行目） | `list_events`（1689 行目）で患者の全イベントを無制限に取得し、氏名・店舗名も権限なしに全店舗から引く（1677 行目〜1686 行目） | 履歴が増えるほど応答が重くなる。店舗名の可視性が他クエリと不統一（§4 論点 2） | 現行 API はページ引数を持たず全イベントを返す（1687 行目〜1692 行目）ため、#5 では内部の取得方式を QueryPort 投影（必要列の投影・SQL 側ソート・改訂一括取得等）へ切り替えても、応答の全件性・並び順（個人表示順 `HistoryOrder`）・監査の `event_count`（1709 行目）および現行の店舗可視性・店舗名取得範囲を維持する。店舗名・可視範囲の `_readable_store_names` 統一および旧 API への上限・ページング導入（契約変更）は #5 では行わず、#6（または旧 API 廃止・ページング契約 Issue）で受入条件と反証テストを定めて行う |

QueryPort 切替の呼び出し元網羅（#5）: 廃止する照会 12 メソッドの呼び出し元は上表の全件読み込み 7 箇所に限らない。`get_patient_detail`（`list_events_page` 1761 行目・1771 行目）・`update_patient_profile`（`list_events_page` 1910 行目）・`_require_patient_visible`（`count_all_events_for_patient` 752 行目・753 行目、患者詳細・頭書き更新の隠蔽 404 判定）も含める。全呼び出し元を QueryPort へ切り替えた後に旧メソッドを廃止する順序を揃え、残存呼び出しが 0 件であることを #5 の受入条件とする。#5 は挙動不変とし、現行の可視店舗範囲・店舗名・監査挙動を維持したまま SQL 投影化とロック分離のみ実施する。可視範囲の統一・監査非露出の統一・旧店舗設定ルートの認可統一と INV-A1 / INV-X1 / INV-E6 の反証テストは #6 が唯一の担当とする。

店舗書き込みロックの分離と監査トランザクション境界の区別: 現在の `SqlAlchemyMedicationHistoryUnitOfWork`（`auth_unit_of_work.py` 286 行目）は `SqlAlchemyStaffUnitOfWork`（195 行目）→ `SqlAlchemyAuthUnitOfWork.__enter__`（106 行目）を継承しているため、現在の全操作は `_operation`（842 行目〜852 行目）経由で書き込み用 UnitOfWork を開き、PostgreSQL では `STORE_WRITE_LOCK_KEY` のアドバイザリロック（`auth_unit_of_work.py` 301 行目）だけでなく、継承元の `AUTH_WRITE_LOCK_KEY`（109 行目、`begin_write_transaction`）および SQLite の書き込みトランザクションロックも取得している。閲覧クエリまで両ロックを取るため、読み取りが書き込みと直列化する。ここで「店舗書き込みロック（`STORE_WRITE_LOCK_KEY`）を外すこと」と「DB トランザクションの読み取り専用化」は別問題である。`list_daily_events`（`service.py` 945 行目〜）・`search_by_text`・`read_patient`（1698 行目〜）・`get_patient_detail`（`_audit` 経由 1808 行目〜）等の照会は、照会時に監査ログを `INSERT` してコミットする（監査の実書き込みは `tenant_access_repository.py` 936 行目〜957 行目の `add_comprehensive_audit_log`）。照会全体を読み取り専用トランザクションへ移すと監査書き込みが成立しない。そのため後続 Issue #5 では、(a) 照会経路を `SqlAlchemyAuthUnitOfWork` の書き込みロック継承から切り離し、`AUTH_WRITE_LOCK_KEY` と `STORE_WRITE_LOCK_KEY` の両方（SQLite の書き込み即時ロックを含む）を取得しない非ロック照会経路へ分離したうえで、照会と監査 `INSERT` を成立させるトランザクション境界（照会と監査を同一の書き込み可能なトランザクションに含めるか、境界をどう分けるか）を定め、(b) 監査失敗時の応答仕様（照会結果を返さないのか、エラーとして扱うのか）を定め、(c) 応答前に監査が永続化されることを保証する方式を定める。書き込みロックを取るのは書き込み系コマンドだけとし、照会系は両ロックを外すが、読み取り専用トランザクション化を前提にしない。

### 3.3 他コンテキスト私的関数 import の解消

薬歴 Service は他コンテキストの私的関数を直接 import している（`backend/app/application/medication_history/service.py` 89 行目〜94 行目）。

| シンボル | 現行の import 元 | 解消方針 |
| --- | --- | --- |
| `_ActorContext` | `backend/app/application/tenant_access/service.py` | 公開名 `ActorContext` として公開契約へ移す |
| `_require_corp_admin` | 同上 | 公開名 `require_corp_admin` として公開契約へ移す |
| `_resolve_actor` | 同上 | 公開名 `resolve_actor` として公開契約へ移す |
| `_store_access_mode` | 同上 | 公開名 `store_access_mode` として公開契約へ移す |

公開契約の置き場は `backend/app/application/tenant_access/access_policy.py` とする。現時点では同ファイルは存在せず、同コンテキストの Application 層は `contracts.py`・`ports.py`・`service.py` のみである（実測）。移行中は `service.py` 側に薄いラッパー（旧私的名の再公開）を置いて段階的に切り替え、完了後に私的 import を除去する。

互換ラッパー廃止条件（#7）: `backend/app/application/staff/statutory_post_service.py` 21 行目が `tenant_access/service.py` の `_resolve_actor` を直接 import しているため、#7 で無条件に互換ラッパーを削除すると `staff` コンテキストの import が壊れる。そのため互換ラッパーは、`statutory_post_service.py` 21 行目をはじめとする他コンテキスト側の公開契約（`access_policy.py`）への切替を #7 の前提（または #7 内での横断切替作業）として完了し、リポジトリ全体で `git grep` により旧私的名の参照が 0 件になったことを確認したシンボルのみ廃止する（参照が残る旧名はゼロ化まで残置する）。

参考として、同類の私的 import は他にもある。`backend/app/application/staff/appointment_service.py` 26 行目〜32 行目は `staff/service.py` の `_require_admin` 等と `tenant_access/service.py` の `_require_full_store_mode` を import し、`backend/app/application/staff/statutory_post_service.py` 20 行目〜21 行目は `staff/service.py` の私的関数と `tenant_access/service.py` の `_resolve_actor` を import している。これらは薬歴コンテキストの範囲外だが、公開契約化の際は同じ置き場へ寄せるかどうかの判断材料とする。

あわせて次の 3 件を後続 Issue で扱う。

- `StaffQualificationsUnitOfWork` 継承の縮小: `MedicationHistoryUnitOfWork` は `StaffQualificationsUnitOfWork` を継承する（`ports.py` 223 行目）。薬歴が必要なのは薬歴リポジトリ、テナントアクセス、スタッフ参照（`service.py` 242 行目）、資格の最新取得（246 行目）であり、継承で広がる面を必要な読み書きだけのプロトコルへ縮める。実施は後続 Issue #7 に一本化する（§3.5）。
- `JAPAN_TIME` の `foundation` 昇格: 現在は `backend/app/domain/store/value_objects.py` 380 行目にあり、薬歴 Service が店舗コンテキストから直接借りている（`service.py` 144 行目）。業務非依存の定数として `backend/app/domain/foundation/value_objects.py` へ昇格し、店舗側は互換再公開で保つ。昇格と互換再公開は後続 Issue #7 に一本化し、#1 では `store/value_objects.py` を触らない（§3.5）。
- `AuditLog` の公開記録 Port 化: 薬歴 Service は `backend/app/domain/tenant_access/entities.py` の `AuditLog` を直接構築している（`service.py` 145 行目〜153 行目・806 行目〜821 行目ほか）。基盤の監査メタデータの扱い（`.agents/skills/ddd-onion-bestpractices/references/backend-architecture.md` §3）に合わせ、記録は公開 Port 経由へ寄せる。実施は後続 Issue #7 とする。

### 3.4 標準ファイル再配置マッピング

配置の正本は [Backend 設計ルール §5](../skills/ddd-onion-bestpractices/references/backend-architecture.md#5-ドメイン層の標準ファイル構成正本)。#887 で `model.py`・`revisions.py`・`text_search.py` を廃止し、用語集の分類に対応する標準ファイルに移設した。以下の旧ファイル名と行番号は #837 の調査時点を示す。

| 再配置先 | 内容 | 移行元 |
| --- | --- | --- |
| `identifiers.py` | 公開 ID 一式。PR #848 前提で `CarePatientId`・`CareEventId` を含む | 現行 `identifiers.py`（3 件）＋ `model.py` 24 行目・29 行目 |
| `exceptions.py` | 作成しない | 薬歴固有の例外はなく、基盤例外（`DomainValidationError` 等）で足りる。空ファイル作成禁止のため対象外 |
| `primitives.py` | `CheckItem`・`EventTypeName`・`RevisionReason`・`NsipsReceiptVersion` と P1・P2 の新規 Primitive | `model.py` 173 行目・184 行目、`revisions.py` 43 行目・54 行目 |
| `value_objects.py` | 列挙型一式（`NsipsChangePolicy`・`HistoryOrder`・`PatientSex`・`DailyProgressStatus`・`CareStatusFilter`・`DrugMatchCategory`・`PatientListSortOrder`）、`MedicationEntry`、`CareSettings`・`ResolvedCareSettings`・`CustomEventType`、`ClinicalProfileSnapshot`（値だけから生成する純粋な VO）、`MedicationDraft`、期間 VO（`OptionalDateRange`）、`ExternalPatientKey`（VO）、`RevisionKind`（`revisions.py` 36 行目）・`CareEventRelationType`（`revisions.py` 211 行目）、`PatientNameQuery`・`DrugNameQuery` と正規化関数 `normalize_patient_name_for_search`（`model.py` 378 行目） | `model.py` の該当クラス、`revisions.py` の列挙型 2 件 |
| `entities.py` | 集約ルート `ClinicalProfile` と `CareEvent`。`ClinicalProfile.to_snapshot(captured_at=...)` による頭書きからのスナップショット抽出もここに置く | `model.py` 293 行目・502 行目 |
| `entities.py` / `value_objects.py` / `services.py` | `MedicationRevision`・`CareEventLink`・`FollowUpHandover` は Entity、`NsipsDifferenceConfirmation` は VO、有効本文の解決 `resolve_effective_entries` はドメインサービス | `revisions.py` の該当クラスと関数（281 行目〜） |
| `repositories.py` | Domain Repository 抽象の正本（集約・追記履歴の保存・復元 22 メソッドと外部患者キー連携。§3.1 の仕分けに従う） | `ports.py` 31 行目〜の `MedicationHistoryRepository` のうち Domain 系 22 メソッド。Application 層 `ports.py` には照会 QueryPort・設定・個人表示順 Port と UnitOfWork の配線を残す |
| `services.py` | 単一集約に属さないドメイン関数・ドメインサービス。`matches_patient_list_query`（`ClinicalProfile` から値を取り出して判定）、`TextSearchQuery`・全文検索補助関数、記載区分判定、NSIPS 差分再完了のドメインサービス（循環依存解消ルール 1） | `model.py` 150 行目〜158 行目・393 行目〜406 行目、`text_search.py` 一式（正規化関数そのものは `value_objects.py`、§3.4 ルール 2） |

循環依存の解消ルールは次のとおりとする。

1. `CareEvent` → `NsipsDifferenceConfirmation`（対象照合・ガード保持）: 現在は `model.py` 19 行目〜20 行目の `TYPE_CHECKING` import で型注釈のみに逃がし、`revisions.py` 28 行目が `model.py` を import する一方向にしている。現在は `entities.py` の `CareEvent` が `value_objects.py` の `NsipsDifferenceConfirmation` を参照する。受信版・基準版・判定済み事実だけでは、現行の対象イベント ID・テナント ID 照合（`model.py` 721 行目〜725 行目）と記録元店舗チェック（`revisions.py` 182 行目〜208 行目の `require_applicable`、特に記録元店舗検証 194 行目〜198 行目）の所在が曖昧になるため、`services.py` のドメインサービスが `CareEvent` と `NsipsDifferenceConfirmation` を受け取り、記録元店舗検証を含む `require_applicable` の適用条件（`NSIPS_RECOMPLETE_OTHER_STORE` / `NSIPS_RECOMPLETE_VERSION_MISMATCH` / `NSIPS_RECOMPLETE_CONFLICT`）を検証したうえで、`CareEvent` 集約メソッドへ対象イベント ID・テナント ID・受信版・基準版・操作時の期待版を渡す。集約メソッド側では現行の状態ガードと拒否コード（`NSIPS_RECOMPLETE_NOT_PENDING` 716 行目〜720 行目、`NSIPS_RECOMPLETE_EVENT_MISMATCH` 721 行目〜725 行目、`NSIPS_RECOMPLETE_VERSION_MISMATCH` 726 行目〜733 行目、版不整合 734 行目〜735 行目、`NSIPS_RECOMPLETE_CONFLICT` 736 行目〜740 行目）をすべて保持する。
2. 検索値 VO と正規化関数の配置（逆依存ゼロ）: `value_objects.py` に `normalize_patient_name_for_search`（純粋な正規化関数、`model.py` 378 行目〜390 行目）、`PatientNameQuery`（氏名・カナ文字列の値だけを受け取る一致判定 `matches(full_name, full_name_kana)` へ変更し、`ClinicalProfile` 依存を除去する。現行の `matches(profile)` は `model.py` 428 行目〜432 行目）、`DrugNameQuery`（`MedicationEntry` とテキストに対する一致判定 `matches_entry` / `matches_text`、`model.py` 454 行目〜460 行目）を配置する。`services.py` に `matches_patient_list_query`（`ClinicalProfile` から氏名・カナ・生年月日の値を取り出して `PatientNameQuery` 等で判定する、現行 `model.py` 393 行目〜406 行目）を配置する。`TextSearchQuery` と全文検索補助関数は #887 で `value_objects.py` に移設済み。これにより `value_objects -> entities` / `value_objects -> services` の逆依存はゼロであり、正規化関数は `value_objects.py` に置くため `value_objects -> services` の循環も生じない（正規化関数だけを `services.py` に置く案は採らない）。
3. `ClinicalProfileSnapshot` の逆依存回避: `ClinicalProfileSnapshot`（`model.py` 481 行目）をそのまま `value_objects.py` へ移すと、`from_profile(profile: ClinicalProfile)`（491 行目〜）が `entities.py` へ逆依存し、`entities.py`（`CareEvent`）↔ `value_objects.py`（`ClinicalProfileSnapshot`）の循環が生じる。そのため `value_objects.py` の `ClinicalProfileSnapshot` は allergies・adverse_reactions・concomitant_medications・`has_ongoing_precaution`・`captured_at` の値（Primitive / VO）だけから生成する純粋な VO とし、頭書きからの抽出は `entities.py` の `ClinicalProfile.to_snapshot(captured_at=...)`（または Application 層マッパー）へ移す。`entities -> value_objects` の一方向依存を守る。

#837 の調査時点の内部依存順は `identifiers` / `exceptions` → `primitives` → `value_objects` → `entities` → `history` → `repositories` / `services`。現行の内部依存順は [Backend 設計ルール §5](../skills/ddd-onion-bestpractices/references/backend-architecture.md#5-ドメイン層の標準ファイル構成正本) を参照。

### 3.5 後続実装 Issue 分割案（7 件）

| # | 内容 | 対象範囲 | 難易度ラベル | 順序・前提 |
| --- | --- | --- | --- | --- |
| 1 | 基盤 Primitive と公開参照キー型の導入 | 型定義と単体テストの確立のみ: `primitives.py`（既存 4 件の移行準備＋P1・P2 全 Primitive 定義）と新規 VO（`ExternalPatientKey`・`OptionalDateRange`）の型定義。既存集約への適用は持たない。`backend/app/domain/store/value_objects.py` は触らない | `complexity:high` | 最優先で先行する。PR #848 マージ後に着手し、#3・#4 の前提とする。適用は #3・#4 へ分離する |
| 2 | 薬歴 Service 分割（Facade 化） | `backend/app/application/medication_history/service.py` の挙動不変モジュール分割のみ: `mappers.py`・`queries.py`・`patient_commands.py`・`event_commands.py`・`reception_commands.py`・`settings_commands.py`・薄い Facade `service.py` と、現行認可補助の暫定 `policies.py` 切り出し。認可仕様の変更と `tenant_access` 私的 import の解消は持たない（#6 へ分離） | `complexity:mid` | #1 の完了を前提とする。完了時点で #824 の並行着手が可能になる |
| 3 | 患者集約の昇格と頭書き系の適用 | 型定義の適用とファイル新設: `ClinicalProfile` の `entities.py` 移設・集約ルート昇格（版加算の一元化＋`save_profile(expected_version, ...)` 契約、§1.2-A）、頭書き系 P1（`PatientPublicRef`・`AggregateVersion`・`ExternalPatientKey`・`InsuranceSymbol`・`InsuranceNumber`・`RececonPatientNumber`）・P2（身長体重・氏名・住所・電話・アレルギー・`OptionalDateRange`）の適用、`value_objects.py`（列挙型・設定 VO・`ClinicalProfileSnapshot`・`PatientNameQuery`・`DrugNameQuery`・正規化関数）と `repositories.py`（患者・外部キー Repository 抽象）の新設。旧ファイル・旧経路の削除は持たない | `complexity:high` | #1 の後に置く。Domain 層の変更を含むため高難度とする |
| 4 | イベント側の型統一・履歴再配置・循環依存解消と旧ファイル廃止 | `CareEvent` の `entities.py` 移設とイベント・設定系 P1 残り（`CareEventPublicRef`・`CareEventId` 統一・`NsipsReceiptVersion`・`AggregateVersion`・`ContentSha256Hash`・`SourceReceiptId`・`EventTypeId`・`CareSettingsVersion`）の適用、NSIPS 差分再完了サービスの分離と `matches_patient_list_query` の `services.py` への移設（履歴・全文検索型の配置は #887 で対応済み）、イベント・履歴 Repository 抽象の `repositories.py` 移設。呼び出し方向と検証責務は §3.4 を参照 | `complexity:high` | #3 の後に置く。Domain 層と履歴整合性を含むため高難度とする |
| 5 | 専用 QueryPort 投影化と照会トランザクション境界の確立 | 全件読み込み 7 箇所に加え `get_patient_detail`・`update_patient_profile`・`_require_patient_visible` を含む全呼び出し元を専用 QueryPort 投影へ切り替えた後に旧全件取得メソッドを廃止（§3.1 の QueryPort 系 12 メソッド・§3.2 の呼び出し元網羅のとおり）。照会経路を `SqlAlchemyAuthUnitOfWork` の書き込みロック継承から切り離し、`AUTH_WRITE_LOCK_KEY` と `STORE_WRITE_LOCK_KEY` の両方（SQLite の書き込み即時ロックを含む）を取得しない非ロック照会経路へ分離したうえで、照会＋監査 `INSERT` のトランザクション境界・監査失敗時の応答仕様・応答前永続化保証の確立（§3.2 の (a)〜(c)。SQLite / PostgreSQL 両方言で検証）。#5 は挙動不変（現行の可視店舗範囲・店舗名・監査挙動、およびページ引数を持たない `read_patient` の応答全件性・個人表示順による並び順・監査 `event_count` を維持し、投影化とロック分離のみ実施する） | `complexity:high` | #2 の後に置く。DB 照会とロック分離を含むため高難度とする |
| 6 | 認可ポリシーの本集約と公開契約化 | `backend/app/application/tenant_access/access_policy.py` 新設による私的 import 4 件解消（移行中は旧私的再公開で互換維持）、`policies.py` での認可本集約。#824 決定 5 / AC-01 準拠の店舗設定認可統一は、§1.3 の 3 区分に従い「後続 #6 で切り替える旧ルート」（既存 `GET/PUT /settings/stores/{store_id}` に残る旧分岐 `service.py` 219 行目〜224 行目・2858 行目〜2866 行目を店舗権限ポリシーへ一本化。#824 で先に切替済みの経路は重複変更しない。法人単位マスタ管理 4 ルートは切替対象に含めない）を担当する。旧参照 API の可視店舗統一（`_readable_store_names` へ統一）と監査非露出統一（旧記載・確定・履歴操作の `patient_id=None` 化、`read_patient` の `resource_id` の `patient.value` フォールバック廃止と `PatientPublicRef` のみ記録。§1.3 監査表）も #6 が唯一の担当とし、INV-A1 / INV-X1 / INV-E6 の反証テストを必須とする | `complexity:high` | #2 完了直後に最優先で並行着手する（既存の可視範囲・監査 `patient_id` 不統一の露出期間を最短化するため #3〜#5 を待たない）。認可境界の変更を含むため高難度とする |
| 7 | UnitOfWork 縮小・`JAPAN_TIME` 昇格・監査記録 Port 化と互換ラッパー最終廃止 | `StaffQualificationsUnitOfWork` 継承縮小、`JAPAN_TIME` の `domain/foundation/value_objects.py` 昇格と `domain/store/value_objects.py` 互換再公開、`AuditLog` の公開記録 Port 化、移行用互換ラッパーの最終廃止（廃止条件は §3.3 のとおり。`staff/statutory_post_service.py` 21 行目をはじめとする他コンテキスト側の公開契約への切替を前提とし、`git grep` で旧私的名の参照が 0 件になったシンボルのみ廃止し、参照が残る旧名はゼロ化まで残置する） | `complexity:high` | #3〜#6 の後に置く。基盤と認可・監査の横断を含むため高難度とする |

着手順は #824 の着手へ影響しない順序かつ既存露出期間の最短化を両立する順序とする。#1 を最優先で先行し、#2 の完了時点で #824 に加え #6（可視範囲統一・監査の内部患者 ID 非露出統一・店舗設定認可統一）を #3〜#5 の完了を待たず最優先で並行着手する（#6 の着手が遅れるほど既存の可視範囲・監査 `patient_id` 不統一の露出期間が延びるため。必要に応じて可視範囲・監査非露出の是正だけを #6 から先行切り出ししてよい）。#3 以降は #824 と並行しても薬歴側の積み増しを避けるための是正であり、#824 の前提を覆すものではない（§4）。

## 4. 後続実装着手前の確認論点と技術リスク

### 4.1 #823 / #824 の前提を覆す論点

なし。本方針は #823 および #824（店舗設定）の受入条件と矛盾しない。店舗設定認可は #824 決定 5・AC-01（法人管理者単独の拒否）に従い（§1.3・§4.2 論点 1）、監査ログの患者識別子は #823 AC-02・INV-E6 に従う（§1.3・§4.2 論点 2）。#824 は §3.5 の #2 完了時点で並行着手でき、薬歴 Service への店舗設定の積み増しは本方針の分割構造（`settings_commands.py` と `policies.py`）へ寄せる前提となる。細部確認論点 3 件は各後続 Issue の着手前に確定し、本書の前提を覆す場合は本書を先に改訂する。

### 4.2 細部確認論点（推奨案つき）

1. 店舗設定認可 `STORE_SETTINGS_MANAGE` における法人管理者単独の扱い（`service.py` 219 行目〜224 行目と #824 決定 5・AC-01 の整合）
   - 現行は、店舗設定管理の操作では法人管理者が店舗一致チェックを通過すると権限チェックへ進まず直ちに許可され（219 行目〜221 行目）、店舗管理者は管理店舗の一致を確認したうえで権限チェックへ進む（222 行目〜224 行目）。この法人管理者単独を許可する現行分岐は、#824 の設定参照・変更では採用しない。
   - 決定: #824 決定 5・AC-01 に従い、設定変更権限のない職員・法人管理者単独では許可せず、警告のみ表示して設定内容を見せない（反証テスト必須、INV-A1）。境界は §1.3 の 3 区分のとおりである。法人単位マスタ管理（`GET/PUT /settings/corporation`・`POST /settings/event-types`・`POST /settings/event-types/{event_type_id}/stop`）は #824 の店舗設定認可切替の対象外とし、既存の法人権限を維持する（`GET /settings/corporation` は `service.py` 2855 行目〜2856 行目のとおり法人管理者・法人閲覧者 `ctx.is_corp_viewer` の閲覧権限を維持し、更新・種別管理 3 ルートは法人管理者権限を維持。個人設定 `GET/PUT /settings/personal`・閲覧用 `GET /stores/{store_id}/event-types` も維持）。#824 の新・店舗設定画面が呼ぶ API は、後続 #2 完了後・#6 より前に着手する場合は #824 自身のスコープ内で先行して `policies.py` の店舗設定権限ポリシーを実装・適用し、新設ルートであっても既存 `GET/PUT /settings/stores/{store_id}` の共用であっても法人管理者単独では設定内容を返さない。既存店舗設定ルートに残る旧分岐（219 行目〜224 行目・`get_settings` の `ctx.is_corp_viewer` 分岐 2858 行目〜2866 行目）の `policies.py` への一本化は後続 #6 で行い（#824 で先に切替済みの経路は重複変更しない）、移行時の INV-A1 反証テストを必須とする。既存設定 API の保全は DTO・導線の互換に限る。
2. 既存参照 API（`list_daily_events` / `read_patient`）の可視店舗の扱いと旧 API 群の監査ログ `patient_id` の統一
   - 可視店舗の現行扱いは、次の 3 点に分けて理解する。(1) 入口では指定店舗の閲覧権限を確認している。`list_daily_events` は `MEDICATION_HISTORY_READ` で `_require_store` を呼び（`service.py` 868 行目）、`read_patient` も同じく `_require_store` で閲覧権限を確認する（1671 行目）。(2) `store_names` 辞書は法人内全店舗である。両メソッドとも `list_tenant_stores` の全件から店舗名辞書を作る（`list_daily_events` 896 行目〜900 行目、`read_patient` 1677 行目〜1681 行目）。(3) 履歴範囲の `visible_stores` は「`DENIED` 以外」である。両メソッドとも店舗アクセスモードが `DENIED` でない店舗を可視範囲とする（901 行目〜905 行目・1682 行目〜1686 行目）。このため入口で指定店舗の閲覧権限を確認していても、表示される店舗名と患者履歴の範囲は有効な閲覧権限で絞られていない。
   - 他の一覧・検索・詳細は `_readable_store_names`（294 行目〜310 行目）で有効な閲覧権限と店舗アクセスモードの両方で絞る（985 行目・1098 行目・1229 行目・1448 行目・1573 行目・1757 行目）。特に #823 AC-05 の患者詳細経路である `get_patient_detail` では、この可読店舗制約（1757 行目〜1760 行目）を維持する。
   - 監査も不統一である（全監査箇所の分類は §1.3 の表）。`list_daily_events` は `patient_id=None`（954 行目）であり、直接 `AuditLog` を構築する旧 API 群の記載・確定操作（2416 行目〜2425 行目・2469 行目〜2478 行目）も `patient_id=None` である。一方、旧記載・確定・履歴操作（`create_revision` 2524 行目・`confirm_revision` 2565 行目・`list_revisions` 2589 行目、`import_reception` 2008 行目・`_create_event` 既定 2120 行目・`import_csv_reception` 2197 行目／2237 行目・`record_nsips_change` 2621 行目・`reconfirm_nsips_difference` 2680 行目・`register_event_link` 2738 行目・`handover_follow_up` 2827 行目）は現行 `patient_id` に内部患者 ID を渡している（旧 `register_patient` 1067 行目はすでに `None` で維持対象）。旧 `read_patient` は `patient_id=patient.value`（1707 行目）に加え `resource_id=profile.public_ref or patient.value`（1705 行目）であり、`public_ref` が空の場合に `resource_id` にも内部患者 ID が入る。`get_patient_detail` は公開参照キー `resource_id` による大量閲覧検知を維持する。
   - 決定: #5 は挙動不変とし、現行の可視店舗範囲・店舗名・監査挙動を維持したまま SQL 投影化とロック分離のみ実施する。#6 が挙動変更の唯一の担当であり、店舗名・可視店舗の取得を `_readable_store_names` へ統一し、監査非露出を §1.3 の操作区分表へ統一する（旧操作群の `patient_id=None` 化、`read_patient` の `patient_id=None` 化と `resource_id` の `patient.value` フォールバック廃止・`PatientPublicRef` のみ記録）。統一により表示範囲が狭まる可能性があるため、INV-A1 / INV-X1 / INV-E6 の反証テストを必須とする。なお、#6 の着手が遅れるほど既存の可視範囲・監査 `patient_id` 不統一の露出期間が延びるため、#6 は #3〜#5 を待たず #2 完了直後に最優先で着手する（必要に応じ可視範囲・監査非露出の是正だけを #6 から先行切り出ししてよい）。
3. P2 Primitive 導入時の未設定表現（Domain は `None`、DB・DTO は `""`）
   - 現行の `ClinicalProfile` は氏名・住所・電話を空文字で持ち（`model.py` 298 行目〜299 行目・315 行目〜316 行目）、身長・体重を `None` で持つ（313 行目〜314 行目）。Primitive は空文字を保持できないため、未設定の表現を決める必要がある。
   - 推奨案: Domain の正本は `None` とし、Repository は DB の空文字との相互変換を Mapper で吸収し、`contracts.py` の DTO は現行の空文字のまま維持する。`PatientPublicRef` の発行前の空文字（§2.3）も同じ変換で扱う。

### 4.3 技術リスク

- PR #848（#836）とのコンフリクト回避: PR #848 は `identifiers.py` への公開 ID 移設を行うため、`model.py` の import 部分と `identifiers.py` は後続 Issue #1・#3 の着手前にマージ済みであることを条件とする。並行作業で同ファイルを触る場合は、マージ後の行番号で再実測してから差分を作る。
- SQLite / PostgreSQL で SQL が異なる: QueryPort の投影化（正規化検索・全文検索・ページ切り分け）と書き込みロック分離（PostgreSQL の `AUTH_WRITE_LOCK_KEY`（`auth_unit_of_work.py` 109 行目）・`STORE_WRITE_LOCK_KEY`（301 行目）のアドバイザリロックに対し、SQLite は書き込みトランザクション）で方言差が出る。後続 Issue #5 では、両ロック（SQLite の書き込み即時ロックを含む）を取得しない非ロック照会経路への分離と、照会と監査 `INSERT` のトランザクション境界（§3.2 の (a)〜(c)）を両方言で検証し、全文検索は期間と上限を条件に含めて結果件数の差異を検証する。
