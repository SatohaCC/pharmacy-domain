# ドキュメントと実装のギャップ確認・判断シート（法人・店舗・ユーザー）

- **確認日**: 2026-12-06
- **最終更新日**: 2026-12-07（[#332](https://github.com/SatohaCC/pharmacy-domain/issues/332) / サブ Issue `#333`〜`#343`・PR `#344`〜`#354` で解消済みの 51 項目を削除し、未解決の 21 項目のみを残置）
- **対象ドキュメント**: `docs/pharmacy/01-organization/` 配下（`README.md`, `organization.md`, `organization-contracts.md`, `cross-cutting-issues.md`, `corporate.md`, `store.md`, `staff.md`, `tenant-access.md`, `vendor-auth.md`, `diagram.html`）
- **対象実装**: `backend/app/`（ドメイン・アプリケーション・インフラ・プレゼンテーション）および `frontend/src/`（画面・APIクライアント・フォーム）
- **対象スコープ**: 法人（法人間関係含む）、店舗（物理拠点・屋号・営業日時・許認可・保険指定含む）、ユーザー（スタッフ・勤務・FTE・資格・管理薬剤師・法定ポスト・認証・RBAC／4層権限・画面導線）
- **完了済み親 Issue**: [#332](https://github.com/SatohaCC/pharmacy-domain/issues/332)（サブ Issue: `#333`〜`#343`、クローズ済み・全サブ Issue マージ完了）
- **Phase 1 親 Issue**: [#357](https://github.com/SatohaCC/pharmacy-domain/issues/357)（サブ Issue: `#358`〜`#370`、薬剤師 UX 優先で起票済み）

---

## 記入ガイド（レビュー・判断の進め方）

1. 各項目の末尾にある **`▶ 判断・修正方針（記入欄）`** に、方針のチェック（`[x]`）と具体的な修正メモを記入してください。
2. 修正指示がまとまりましたら、本ファイルをそのままチャットへ渡してください（指示内容に沿って実装修正・ドキュメント更新・Issue 化を進めます）。

### 凡例

- **区分**:
  - `矛盾`: ドキュメントと実装の仕様・挙動が直接食い違っているもの
  - `実装先行`: 実装に仕様・機能・制約が存在するが、ドキュメントに記載がないもの
  - `未実装`: ドキュメントに仕様があるが、実装（Backend / Frontend の全部または一部）が存在しないもの
  - `ドキュメント間不整合`: 複数のドキュメント間（または同一文書内）で記述が食い違っているもの
- **重要度**: `高`（業務・データ整合・セキュリティ影響大） / `中`（運用・UI整合・保守影響） / `低`（軽微・表現統一等）

---

## 全体サマリ（未解決 21 項目）

| 区分 | 高 | 中 | 低 | 合計 |
| --- | ---: | ---: | ---: | ---: |
| `矛盾` | 0 | 1 | 0 | 1 |
| `実装先行` | 1 | 0 | 0 | 1 |
| `未実装` | 7 | 8 | 4 | 19 |
| `ドキュメント間不整合` | 0 | 0 | 0 | 0 |
| **合計** | **8** | **9** | **4** | **21** |

### 一覧インデックス

| ID | 領域 | 区分 | 重要度 | 概要 |
| --- | --- | --- | --- | --- |
| [X-04](#x-04-報酬上の同一グループ判定groupassessment調剤実施日4点セット復元) | 横断 | `未実装` | 高 | 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元 |
| [X-05](#x-05-maデータ承継datasuccessionシステム移行日店舗id継続判断記録) | 横断 | `未実装` | 高 | M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断・合併連動 |
| [C-11](#c-11-法人の過去履歴訂正-ui-および法人間関係の記録時点recorded_as_of照会-ui) | 法人 | `未実装` | 中 | 法人の過去履歴訂正 UI および法人間関係の記録時点（`recorded_as_of`）照会 UI |
| [C-12](#c-12-ベンダー内ロールの書き込み権限分離および法人テナント側の自法人情報関係参照導線) | 法人 | `未実装` | 中 | ベンダー内ロールの書き込み権限分離および法人テナント側の自法人情報・関係参照導線 |
| [C-13](#c-13-13桁法人番号のチェックディジット国税庁検査用数字検証) | 法人 | `未実装` | 低 | 13桁法人番号のチェックディジット（国税庁検査用数字）検証 |
| [S-04](#s-04-frontend-物理拠点storelocationui-の属性訂正履歴表示の大幅欠落) | 店舗 | `未実装` | 高 | Frontend 物理拠点（`StoreLocation`）UI の属性・訂正・履歴表示の大幅欠落 |
| [S-05](#s-05-麻薬小売業免許の業務ブロック連携) | 店舗 | `未実装` | 高 | 麻薬小売業免許の業務ブロック連携（調剤・レセプト `TK` ブロック呼び出し元なし） |
| [S-08](#s-08-backend-実装済み店舗-api根拠メモevidence閉店閲覧オプション-ui-の-frontend-未接続) | 店舗 | `未実装` | 中 | Backend 実装済み店舗 API・根拠メモ（`evidence`）・閉店閲覧オプション UI の未接続 |
| [S-11](#s-11-物理拠点の医療機関からの構造的機能的経済的独立性確認の粒度) | 店舗 | `未実装` | 低 | 物理拠点の「医療機関からの構造的・機能的・経済的独立性確認」の粒度（単一 boolean） |
| [U-09](#u-09-店舗営業時間更新権限の個別付与取消機能staff_schedule_grants) | ユーザー | `実装先行` | 高 | 店舗営業時間更新権限の個別付与・取消機能（`staff_schedule_grants`） |
| [U-12](#u-12-勤務予定実績管理および常勤換算fteの-frontend-uiapi-クライアント) | ユーザー | `未実装` | 高 | 勤務予定・実績管理および常勤換算（FTE）の Frontend UI・API クライアント |
| [U-13](#u-13-所属関係契約区分の-frontend-ui-および所属配属の訂正終了切替時点照会-ui) | ユーザー | `未実装` | 高 | 所属関係（契約区分）の Frontend UI および所属・配属の訂正・終了・切替・時点照会 UI |
| [U-14](#u-14-管理薬剤師の訂正他法人兼務申告確認要件評価assessmentの-frontend-ui) | ユーザー | `未実装` | 中 | 管理薬剤師の訂正・他法人兼務申告/確認・要件評価（`/assessment`）の Frontend UI |
| [U-15](#u-15-資格選択肢の管理栄養士栄養士および資格訂正時点照会-ui) | ユーザー | `未実装` | 中 | 資格選択肢の「管理栄養士」「栄養士」および資格訂正・時点照会 UI |
| [U-16](#u-16-常勤換算fteの目的制度版に応じた職種資格フィルタリングおよび-staff_id-別根拠) | ユーザー | `未実装` | 中 | 常勤換算（FTE）の目的・制度版に応じた職種/資格フィルタリングおよび `staff_id` 別根拠 |
| [U-17](#u-17-勤務予定plannedの時間重複検出と実績確認専用操作) | ユーザー | `未実装` | 低 | 勤務予定（`planned`）の時間重複検出と、実績確認専用操作 |
| [A-05](#a-05-1店舗自動遷移先-tenantstoresstoreid-が薬歴画面-top-ではなく店舗設定画面) | 認証/アクセス | `矛盾` | 中 | 1店舗自動遷移先 `/tenant/stores/[storeId]` が「薬歴画面 TOP」ではなく店舗ステータス・設定画面 |
| [A-12](#a-12-医療情報安全管理ガイドライン第70版関連の包括監査運用統制) | 認証/アクセス | `未実装` | 高 | 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・不審アクセス検知・代行入力・保守等 |
| [A-13](#a-13-ベンダー社員アカウントのライフサイクル管理操作無効化pw再設定ロール変更valid_until-ui) | 認証/アクセス | `未実装` | 中 | ベンダー社員アカウントのライフサイクル管理操作（無効化・PW再設定・ロール変更・`valid_until` UI） |
| [A-14](#a-14-薬歴の拡張仕様確定後追記訂正nsips変更再完了関連引継ぎおよび薬歴業務-ui) | 認証/アクセス | `未実装` | 中 | 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 Frontend UI |
| [A-15](#a-15-法人ユーザー発行pw再設定-ui-の安全なパスワード自動生成ボタン) | 認証/アクセス | `未実装` | 低 | 法人ユーザー発行・パスワード再設定 UI の「安全なパスワードの自動生成ボタン」 |

---

## 1. 横断・共通基盤（`X-04`, `X-05`）

### X-04. 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L6,L35) / [organization.md](organization.md#L10,L21,L26) / [organization-contracts.md](organization-contracts.md#L15,L28,L43) / [cross-cutting-issues.md](cross-cutting-issues.md#L29-L38,L59): 法人間関係グラフから基準日ごとに報酬上の同一グループを導出・検証する `GroupAssessment`、および特定共同指導・レセプト電算（`CZ`/`KI`）向けの調剤実施日時点「開設者・管理薬剤師・保険薬局コード・届出施設基準」4点セット復元を規定。
- **実装側の事実**:
  - **Backend / Frontend**: `backend/app/domain/` 配下に `facility_compliance`・処方・調剤・請求コンテキストが存在せず、`GroupAssessment` および 4点セット復元は未実装。`StoreOperationalSnapshot`（`backend/app/application/store/contracts.py:708-719`）にも管理薬剤師・届出施設基準（および屋号）は含まれない。
- **論点 / 想定される選択肢**:
  - 対象範囲が「施設基準・調剤・請求」フェーズの後続開発項目であるため、別 Issue として計画・切り出しするか、現行フェーズのスコープ内で一部先行実装するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（施設基準・調剤・請求領域の実装時に別 Issue で対応）。

### X-05. M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断記録

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L26,L40) / [store.md](store.md#L48,L72,L78) / [organization.md](organization.md#L28-L29) / [organization-contracts.md](organization-contracts.md#L30,L44) / [cross-cutting-issues.md](cross-cutting-issues.md#L17,L21,L44-L59) / [tenant-access.md](tenant-access.md#L39,L74-L81): 吸収合併・事業譲渡・法人成り時の `DataSuccession`（データ承継・承認・部分承継・閲覧範囲）、システム移行日・店舗ID継続判断の記録、譲渡前実績の遡及修正禁止、合併時の関連領域連動を定義。
- **実装側の事実**:
  - **Backend / Frontend**: `DataSuccession` モデル・テーブル・API・UI は未存在。`stores` / `store_events` にもシステム移行日や店舗ID継続判断の記録項目はない。また `POST /api/corporations/{id}/merge`（`backend/app/application/corporate/commands.py:294-353`）は消滅法人の状態変更と `corporation_history` 追記のみで、`CorporateRelation` の終了や店舗所属法人の切替連動は行わない。
- **論点 / 想定される選択肢**:
  - M&A・データ承継を後続フェーズ（別 Issue）として切り出すか、少なくとも合併時の `CorporateRelation`／店舗チェックや警告等を先に実装するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（M&A・データ承継実装時に別 Issue で対応）。

---

## 2. 法人・法人間関係（`C-11` 〜 `C-13`）

### C-11. 法人の過去履歴訂正 UI および法人間関係の記録時点（`recorded_as_of`）照会 UI

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L48) / [organization-contracts.md](organization-contracts.md#L35) / [cross-cutting-issues.md](cross-cutting-issues.md#L27): 名称・所在地変更の訂正履歴・後日訂正、および有効期間と記録日時を分離したバイテンポラル追跡。
- **実装側の事実**:
  - **Backend**: `PATCH /api/corporations/{corporation_id}/history`（`routes/corporations.py:242-263`）および `GET /api/corporate-relations?recorded_as_of=...`（`routes/corporate_relations.py:75,96`）が実装済み。
  - **Frontend**: `features/corporations/api.ts:155-174` (`correctCorporationHistory`) と `useCorporations.ts:122-139` (`useCorrectCorporationHistory`) は定義済みだがどの UI からも未参照。法人間関係の `recorded_as_of` フィルタ・単体取得クライアントも未実装（`features/corporate-relations/schemas.ts:36-40`, `CorporateRelationsWorkspace.tsx:414-457`）。
- **論点 / 想定される選択肢**:
  - Frontend へ過去履歴訂正ダイアログ／フォームおよび `recorded_as_of` 照会 UI を実装するか、別 Issue 化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #370（ベンダー管理画面の過去履歴訂正・recorded_as_of 照会 UI 拡張）。

### C-12. ベンダー内ロールの書き込み権限分離および法人テナント側の自法人情報・関係参照導線

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L7): 管理者が確認して手動で登録・終了。
  - [organization-contracts.md](organization-contracts.md#L25): 法人・法人間関係の参照先として店舗・施設基準・テナント・アクセス管理を記載。
- **実装側の事実**:
  - **Backend**: `routes/corporations.py:56`, `routes/corporate_relations.py:41`, `dependencies.py:308` で全エンドポイントが `require_vendor_user`（`vendor_admin` + `vendor_member`）で保護されており、`vendor_member` も法人・関係の登録/更新/解散/合併/利用状態変更を実行可能。法人テナントユーザー（`tenant_admin` 等）が自法人情報・法人間関係を閲覧する API/UI は未実装。
- **論点 / 想定される選択肢**:
  - `vendor_member` を閲覧専用（または一部操作制限）にするか現状維持か、また法人管理者向けの自法人情報閲覧 API/UI が必要か。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #369（vendor_member 権限分離および法人側自法人参照導線）。

### C-13. 13桁法人番号のチェックディジット（国税庁検査用数字）検証

- **区分**: `未実装` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32,L56): 13桁の法人番号。
- **実装側の事実**:
  - **Backend / Frontend**: `backend/app/domain/corporate/primitives.py:13,94-104`（`[0-9]{13}`）および `frontend/src/features/corporations/CorporationFormPage.tsx:101`（`/^\d{13}$/`）ともに半角数字13桁の形式チェックのみで、国税庁法人番号のチェックディジット検証は未実装。
- **論点 / 想定される選択肢**:
  - チェックディジット検証を追加するか（テストデータのダミー番号が通らなくなる点に留意）、形式チェックのみで良いとするか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[x] 対応不要`
  - メモ: ユーザー合意により法人番号は任意維持・チェックディジット不要。Phase 1 対応: #358 で corporate.md へ明文化。

---

## 3. 店舗・拠点・営業日時・許認可・保険指定（`S-04`, `S-05`, `S-08`, `S-11`）

### S-04. Frontend 物理拠点（`StoreLocation`）UI の属性・訂正・履歴表示の大幅欠落

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L44,L50): 物理拠点に「住所、区画、緯度経度、利用期間、プライバシー配慮設備、敷地内禁煙体制、医療機関からの構造的・機能的・経済的独立性確認」を保持。また L50 では「所在地の登録・移転は当日として記録し」（UI 省略に合わせた記述）。
- **実装側の事実**:
  - **Backend**: `domain/store/history.py:232-273`, `value_objects.py:252-310`, `location_commands.py:105-300`, `routes/stores.py:293-399` に全属性および登録・移転・属性訂正（`PATCH /locations/{location_id}`）・過去日効力日・履歴取得 API を完備。
  - **Frontend**: `StoreForms.tsx:298-334` の入力・表示は `address` と `section` のみ。緯度経度・3つの設備/確認フラグはすべてデフォルト（`null` / `false`）・当日固定で送信され、訂正・履歴表示も未実装。時点照会タブ（`StoreComplianceForms.tsx:488-489`）も `address` のみ表示。
- **論点 / 想定される選択肢**:
  - Frontend フォーム・時点照会に緯度経度・設備/確認フラグ・効力日・訂正・履歴 UI を実装するか（`store.md:50` の「当日として記録」表現の見直し含む）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #366（物理拠点の緯度経度・設備/確認フラグ・効力日・訂正・履歴 UI 拡張、#358 で Docs 事前整理）。

### S-05. 麻薬小売業免許の業務ブロック連携

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L101) / [organization.md](organization.md#L13) / [cross-cutting-issues.md](cross-cutting-issues.md#L15): 麻薬小売業免許が期限切れ・未登録時は「麻薬の調剤およびレセプト摘要欄（`TK`）への免許番号記載をブロック」。
- **実装側の事実**:
  - **Backend**: `narcotics_retail_number`（`backend/app/domain/store/services.py:38-50`）は `facility_license_service.py:206` と `insurance_designation_service.py:325` の照会 API 内でのみ呼ばれており、業務操作をブロックする呼び出し元（調剤・レセプトコンテキスト）がまだ存在しない。
- **論点 / 想定される選択肢**:
  - 調剤・レセプト領域の実装 Issue に含めるか（現フェーズでは別 Issue 化）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（Phase 3: 調剤・レセプト TK 領域実装時に別 Issue 化。期限前リマインダー方針は #358 で store.md へ先行整理）。

### S-08. Backend 実装済み店舗 API・根拠メモ（`evidence`）・閉店閲覧オプション UI の Frontend 未接続

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [organization-contracts.md](organization-contracts.md#L48) / [store.md](store.md#L54,L77,L100): 根拠・変更履歴・所属法人履歴・過去履歴参照。
  - [tenant-access.md](tenant-access.md#L38,L59): 閉店・休止店舗閲覧オプション（有効/無効）。
- **実装側の事実**:
  - **Frontend**: 全店舗フォーム（`StoreForms.tsx`, `StoreOperationForms.tsx`, `StoreComplianceForms.tsx`）に `evidence` 入力・表示がない。
  - **Backend**: 一括更新 API `PATCH /api/stores/{id}/settings`（`dto/stores.py:42-49`）および `POST /api/stores/{id}/operations/basic`（`dto/store_operations.py:62-69`）は DTO 自体に `evidence` がない。
  - **Frontend 未使用 API**: `GET /history`, `GET /corporations`（所属法人履歴）, `GET /locations` 全件 & `GET /locations/{id}/history`, `PATCH /locations/{id}`, `GET /brands` 全件 & `GET /brands/{id}/history` & `POST /brands/{id}/end`, `PATCH /name`・`/business-status`・`/system-input-status`（任意効力日・根拠付き）, `PATCH .../certificate`・`POST .../activate`, `GET /opening-hours`・`/opening-hours/status`, `GET/PUT /api/stores/{id}/closed-view-option`。また `/vendor/stores`, `/vendor/stores/new` は `/vendor/corporations` へのリダイレクト。
- **論点 / 想定される選択肢**:
  - 特に業務影響の大きい `closed-view-option` 設定 UI・`evidence` 入力・履歴一覧タブ等を優先実装するか、別 Issue 化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #367（店舗任意 evidence 入力・履歴一覧・closed-view-option 設定 UI、#358 で Docs 事前整理）。

### S-11. 物理拠点の「医療機関からの構造的・機能的・経済的独立性確認」の粒度

- **区分**: `未実装` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [store.md](store.md#L44): 「医療機関からの構造的・機能的・経済的独立性確認」。
- **実装側の事実**:
  - **Backend**: `is_independent_from_medical_institution: bool` の単一フラグ（`domain/store/value_objects.py:283`, `database.py:626`）。3観点別の確認項目や確認根拠・確認日は保持しない。
- **論点 / 想定される選択肢**:
  - 単一フラグで割り切る（Docs に表現を合わせる）か、将来的に詳細確認項目へ拡張するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: ユーザー合意により単一独立性フラグ＋根拠メモ運用を正本化。Phase 1 対応: #358 で store.md へ明文化。

---

## 4. ユーザー・スタッフ・資格・管理薬剤師・勤務・法定ポスト（`U-09`, `U-12` 〜 `U-17`）

### U-09. 店舗営業時間更新権限の個別付与・取消機能（`staff_schedule_grants`）

- **区分**: `実装先行` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md) / [store.md](store.md) / [tenant-access.md](tenant-access.md): 記載なし。店舗設定や権限は 4層権限モデル（`TenantOperation`）で管理する設計。
- **実装側の事実**:
  - **Backend**: `staff_schedule_grants` / `staff_schedule_revocations` テーブル（`database.py:246-264`）、`StaffScheduleService`（`schedule_service.py:113-228`）、API `PUT/DELETE /api/tenant/staff/{staff_id}/store-schedule-access/{store_id}`・`GET/POST /api/tenant/stores/{store_id}/schedule`（`routes/staff_schedule.py:35-83`）が 4層権限モデルと独立して存在（Frontend 未実装）。
- **論点 / 想定される選択肢**:
  - 旧設計の残存であれば整理・廃止（`store_settings_manage` 等への統合）を検討するか、必要な機能であれば Docs（`tenant-access.md` / `store.md`）へ仕様を明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #360（staff_schedule_grants を廃止し 4 層権限モデルへ統合、#358 で Docs 事前整理）。

### U-12. 勤務予定・実績管理および常勤換算（FTE）の Frontend UI・API クライアント

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L28,L36,L40,L42,L52-L53): シフト・勤務実績の直接入力・確認、および店舗別・目的別の常勤換算。
- **実装側の事実**:
  - **Backend**: `routes/staff_attendance.py`（`/api/tenant/staff/{staff_id}/work-records`）および `routes/staff_fte.py`（`/api/tenant/stores/{store_id}/full-time-equivalents`）が実装済み。
  - **Frontend**: `features/staff/api.ts` および `app/tenant/**` に呼び出しコード・画面が一切存在しない（`schema.d.ts` のみ）。
- **論点 / 想定される選択肢**:
  - 勤務予定・実績および FTE の Frontend 画面を別 Issue で実装するか、現フェーズの優先対象とするか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #365（勤務予定/実績・FTE の Frontend 画面実装、先行 API #364）。

### U-13. 所属関係（契約区分）の Frontend UI および所属・配属の訂正・終了・切替・時点照会 UI

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L26,L56): 所属関係（雇用・派遣・業務委託・実習生等）と期間、訂正・切替・終了履歴。
  - [tenant-access.md](tenant-access.md#L113): ユーザー詳細上部サマリに「雇用区分」を表示。
- **実装側の事実**:
  - **Backend**: 契約登録（`kind="contract"`）、訂正（`PUT /{relation_id}`）、終了（`POST /{relation_id}/end`）、切替（`POST /{relation_id}/change`）、`recorded_as_of` 照会が実装済み（`routes/staff_relations.py:26-30,119-140`）。ただし `relations.py:12-18` の `STANDARD_EMPLOYMENT_CATEGORIES` は未使用で任意文字列を受理。
  - **Frontend**: `features/staff/api.ts:756-772` は `kind: "assignment"`（配属）新規登録のみで、所属契約の登録・表示・編集、および配属の訂正・終了・切替・時点照会 UI がすべて未実装。
- **論点 / 想定される選択肢**:
  - `STANDARD_EMPLOYMENT_CATEGORIES` を含めて所属契約・配属の編集／終了／切替 UI を実装するか、優先度を分けて Issue 化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #362（雇用区分プリセット＋自由入力・配属編集/終了/異動切替・履歴タブ時点照会 UI、#358 で Docs 事前整理）。

### U-14. 管理薬剤師の訂正・他法人兼務申告/確認・要件評価（`/assessment`）の Frontend UI

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L45-L47): 他法人での兼務申告・確認結果追記、届出状態に従った要件評価。
- **実装側の事実**:
  - **Backend**: `PUT /api/tenant/staff/{staff_id}/appointments/{appointment_id}`（`declaration: "unreported" | "declared" | "confirmed"`）、`GET .../assessment` が実装済み（`routes/staff_appointments.py:85-116`）。
  - **Frontend**: `features/staff/api.ts:307-314,723-731` は `POST`（新規）と `GET`（一覧）のみで、訂正・兼務申告/確認・要件評価の関数と UI が存在しない。
- **論点 / 想定される選択肢**:
  - 管理薬剤師の訂正・兼務申告 UI をユーザー詳細／店舗管理へ追加するか、別 Issue 化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #363（管理薬剤師訂正・終了・他法人兼務申告/確認・要件評価 UI）。

### U-15. 資格選択肢の「管理栄養士」「栄養士」および資格訂正・時点照会 UI

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L29): 資格種別として「薬剤師・保険薬剤師・管理栄養士・栄養士・登録販売者等」。
- **実装側の事実**:
  - **Frontend**: `UserDetailTwoPane.tsx:110-115` (`QUALIFICATION_KIND_OPTIONS`) が `薬剤師`, `保険薬剤師`, `登録販売者`, `その他` の4固定選択肢のみで、`管理栄養士`・`栄養士` や自由入力ができない。また法人向け資格訂正 API（`PUT /api/tenant/staff/{staff_id}/qualifications/{qualification_id}`）のクライアント（`features/staff/api.ts`）および訂正 UI（ベンダー側も未接続）、`recorded_as_of` 時点照会 UI が未実装。
- **論点 / 想定される選択肢**:
  - 選択肢追加・資格訂正 UI の実装方針を判断する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #361（資格選択肢拡張・資格訂正・履歴タブ時点照会 UI、#358 で Docs 事前整理）。

### U-16. 常勤換算（FTE）の目的・制度版に応じた職種/資格フィルタリングおよび `staff_id` 別根拠

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L52-L53): 「保健所の届出・登録（薬機法）および施設基準（診療報酬）等の目的・制度版・対象期間に応じて、各店舗で期間別の確認済み勤務実績時間から集計・算出する」。
- **実装側の事実**:
  - **Backend**: `fte_service.py:54-103`・`staff_attendance_repository.py:86-119` では `purpose` と `rule_version` が結果にそのまま返るラベルのみで、資格・職種フィルタリングを行わず店舗内全スタッフの実績を合算している。`StaffFteContribution`（`contracts.py:436-441`）にも `staff_id` が含まれない。
- **論点 / 想定される選択肢**:
  - 施設基準・届出領域の実装に合わせて対象資格フィルタと `staff_id` 内訳を追加するか（別 Issue 化）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #364（FTE 資格フィルタ・staff_id 別内訳対応）。

### U-17. 勤務予定（`planned`）の時間重複検出と、実績確認専用操作

- **区分**: `未実装` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [staff.md](staff.md#L40,L42): 「法人管理者が自法人の店舗の予定と実績を登録し、実績を確認する」「実績の訂正は理由とともに追記する」「時間帯が重複しない日別・時間帯別の店舗ごとのシフト・勤務実績を登録できる」。
- **実装側の事実**:
  - **Backend**: `attendance_service.py:158,181-187` で時間重複検出が `WorkKind.ACTUAL`（実績）のみ対象で、`PLANNED`（予定）の同時刻重複は許容される。また未確認実績を `confirmed=True` へ変更する専用確認操作がなく、`PUT /{work_id}` を使うため「訂正理由（`correction_reason`）」の入力が必須になる。
- **論点 / 想定される選択肢**:
  - 予定の重複検出および未確認実績の専用確認操作を追加するか、現状仕様として Docs を整理するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #364（勤務予定重複検出・訂正理由不要の確認専用操作追加、#358 で Docs 事前整理）。

---

## 5. 認証・ベンダー認証・テナントアクセス・画面導線（`A-05`, `A-12` 〜 `A-15`）

### A-05. 1店舗自動遷移先 `/tenant/stores/[storeId]` が「薬歴画面 TOP」ではなく店舗設定画面

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L55,L104): 「利用可能な店舗が 1 件のとき（店舗管理者・店舗一般者）: 対象店舗の薬歴画面 TOP へ自動遷移する」。
- **実装側の事実**:
  - **Backend / Frontend**: `TenantHomeContainer.tsx:70-72` は `/tenant/stores/{storeId}` へリダイレクトするが、`TenantStoreDetailContainer.tsx:115-161` には薬歴業務 UI（患者検索・イベント作成・記載/確定）が存在せず、店舗ステータス・有効権限一覧・`CareSettingsPanel`・`CarePersonalSettingsPanel` のみ表示。
- **論点 / 想定される選択肢**:
  - 薬歴業務 UI の開発に合わせて遷移先画面を薬歴 TOP へ拡張する（`A-14` と連動、別 Issue 化）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343（暫定画面注記）/ 本実装は後続フェーズ（A-14 薬歴業務 UI 実装時に薬歴 TOP へ統合）。

### A-12. 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・運用統制

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L40,L61-L69) / [vendor-auth.md](vendor-auth.md#L22) / [cross-cutting-issues.md](cross-cutting-issues.md#L70):
    1. 包括的 `AuditLog`（ログイン・閲覧・検索・作成・更新・確定・出力・保守操作、更新前後情報、DBレベル Append-only 改ざん/削除禁止保護）
    2. 保守要員専用 `AssumeRole` セッション
    3. 不審アクセス検知ビュー（営業時間外・退職者ID・未承認代行入力・大量閲覧・外部侵入痕跡）・緊急アラート・定期レビュー
    4. 事務員等の代行入力における代行記録（「誰の代行が・いつ・誰によって」）
    5. 年次システム監査報告・教育訓練実施記録・BYOD台帳・ID棚卸し・NTP同期検証・設定変更自動検知・法定保存ポリシー管理
- **実装側の事実**:
  - **Backend**: DB 監査ログは権限付与/取消専用の `tenant_permission_audit_logs`（`database.py:452-473`）のみで、DB トリガー等による改ざん/削除防止もない。`AccessLogMiddleware`（`middleware.py:55-92`）は HTTP メソッド・パス・ステータス・所要時間のみ出力（ユーザーID・対象患者等なし）。上記 1〜5 は未実装。
- **論点 / 想定される選択肢**:
  - ガイドライン対応・監査ログ基盤を独立したフェーズ／複数 Issue に分割して計画するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（Phase 4: 包括監査・不審アクセス検知・保守 AssumeRole 等へ分割。アプリ/インフラ責務分離は #358 で tenant-access.md へ先行整理）。

### A-13. ベンダー社員アカウントのライフサイクル管理操作（無効化・PW再設定・ロール変更・`valid_until` UI）

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L28,L34-L35): 共通 `User` モデルの状態（`active` / `disabled`）、利用終了日（`valid_until`）、管理者によるパスワード再設定。
- **実装側の事実**:
  - **Backend**: `routes/vendor_users.py:33-74` は `GET /api/vendor/users` と `POST /api/vendor/users` のみで、ベンダー社員の無効化・PW再設定・ロール変更・`valid_until` 更新 API が存在しない。
  - **Frontend**: `VendorUsersWorkspace.tsx:186-300`・`features/auth/api.ts:144-149` の発行フォームに `valid_until` の入力・送信フィールドがない（Backend DTO `CreateVendorUserV2Request.valid_until` は対応済み）。
- **論点 / 想定される選択肢**:
  - ベンダー社員の無効化・PW再設定・`valid_until` 入力 UI を実装するか、別 Issue 化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #368（ベンダー社員の無効化・PW再設定・ロール変更・valid_until UI）。

### A-14. 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 UI

- **区分**: `未実装` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L71-L72,L92-L93): 確定済み薬歴への追記・訂正、完了後 NSIPS 変更時の差分確認再完了、イベント間関連登録、フォローアップの店舗間引継ぎ。
- **実装側の事実**:
  - **Backend**: `CareEvent`（`domain/medication_history/model.py:138-178`, `application/medication_history/service.py:205-305`）は患者履歴参照・イベント作成・下書き・初回確定のみ（確定後追記/訂正は拒否）。NSIPS 連携・関連・引継ぎは未実装。
  - **Frontend**: 薬歴設定 UI のみ実装され、薬歴閲覧・記載・確定 UI は未実装。
- **論点 / 想定される選択肢**:
  - 臨床ケア領域（`05-pharmaceutical-care`）の実装フェーズとして別 Issue 化する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（薬歴業務 UI および追記/訂正・NSIPS再完了・関連・引継ぎ実装として別 Issue 化）。

### A-15. 法人ユーザー発行・PW再設定 UI の「安全なパスワードの自動生成ボタン」

- **区分**: `未実装` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L34): 「Web 発行時は管理者が初期パスワードを設定し、安全なパスワードの自動生成ボタンを補助として提供する。」
- **実装側の事実**:
  - **Frontend**: `generateSecurePassword`（`features/auth/passwordGenerator.ts:30`）が使われているのは `VendorUsersWorkspace.tsx:76,269-276`（ベンダー社員発行）のみで、`CorporationUserRegistration.tsx:144-153`、`StaffWorkspace.tsx:195-204,372-386`、`UserDetailTwoPane.tsx:1237-1250` には自動生成ボタンが存在しない。
- **論点 / 想定される選択肢**:
  - 既存の `generateSecurePassword` を法人ユーザー発行・PW再設定フォームへ共通組み込みするか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: Phase 1 対応: #359（法人ユーザー発行・スタッフ登録・PW再設定フォームへのパスワード自動生成ボタン追加）。
