# ドキュメントと実装のギャップ確認・判断シート（法人・店舗・ユーザー）

- **確認日**: 2026-12-06
- **最終更新日**: 2026-12-14（[#332](https://github.com/SatohaCC/pharmacy-domain/issues/332) で 51 項目を整理、[#357](https://github.com/SatohaCC/pharmacy-domain/issues/357) / サブ Issue `#358`〜`#370`・PR `#371`〜`#383` で Phase 1 の 15 項目を削除、[#480](https://github.com/SatohaCC/pharmacy-domain/issues/480) で X-04 を実装済みに更新、[#485](https://github.com/SatohaCC/pharmacy-domain/issues/485) で X-05 を実装済みに更新、[#474](https://github.com/SatohaCC/pharmacy-domain/issues/474) で A-14 を実装済みに更新、[#470](https://github.com/SatohaCC/pharmacy-domain/issues/470)・[#471](https://github.com/SatohaCC/pharmacy-domain/issues/471) で A-12 のアプリ側責務を実装済みに更新）
- **対象ドキュメント**: `docs/pharmacy/01-organization/` 配下（`README.md`, `organization.md`, `organization-contracts.md`, `cross-cutting-issues.md`, `corporate.md`, `store.md`, `staff.md`, `tenant-access.md`, `vendor-auth.md`, `diagram.html`）
- **対象実装**: `backend/app/`（ドメイン・アプリケーション・インフラ・プレゼンテーション）および `frontend/src/`（画面・APIクライアント・フォーム）
- **対象スコープ**: 法人（法人間関係含む）、店舗（物理拠点・屋号・営業日時・許認可・保険指定含む）、ユーザー（スタッフ・勤務・FTE・資格・管理薬剤師・法定ポスト・認証・RBAC／4層権限・画面導線）
- **完了済み親 Issue**:
  - [#332](https://github.com/SatohaCC/pharmacy-domain/issues/332)（サブ Issue: `#333`〜`#343`、クローズ済み・全サブ Issue マージ完了）
  - [#357](https://github.com/SatohaCC/pharmacy-domain/issues/357)（Phase 1 薬剤師 UX 優先、サブ Issue: `#358`〜`#370`、全サブ Issue マージ完了）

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

## 全体サマリ（アプリ側 4 項目実装済み／インフラ・運用規程残件は別管理）

| 区分 | 高 | 中 | 低 | 合計 |
| --- | ---: | ---: | ---: | ---: |
| `矛盾` | 0 | 0 | 0 | 0 |
| `実装先行` | 0 | 0 | 0 | 0 |
| `実装済み` | 3 | 1 | 0 | 4 |
| `未実装` | 0 | 0 | 0 | 0 |
| `ドキュメント間不整合` | 0 | 0 | 0 | 0 |
| **合計** | **3** | **1** | **0** | **4** |

### 対応順

1. ユーザー無効化・権限変更など管理操作の監査（A-12：アプリ側は #470・#471 で完了、インフラ・運用規程残件は別 Issue 管理）。
2. 薬歴の閲覧・下書き・初回確定と、その操作の監査を整備する。確定後の追記・訂正・NSIPS再完了・関連・引継ぎは #474 で完了（A-14 は解消済み）。
3. M&A・店舗譲渡では、店舗の継続判断・移行日・承継範囲・承認の記録から始め、その記録に基づくデータ移行・閲覧権限の切替へ進む（X-05：#485 で完了、調剤・請求領域の遡及修正禁止ガード統合は後続領域で接続）。
4. 調剤実施日時点の同一グループ判定を、調剤・請求への接続に合わせて実装する（X-04：#480 で完了）。

### 一覧インデックス

| ID | 領域 | 区分 | 重要度 | 概要 |
| --- | --- | --- | --- | --- |
| [X-04](#x-04-報酬上の同一グループ判定groupassessment調剤実施日4点セット復元) | 横断 | `実装済み` | 高 | 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元 |
| [X-05](#x-05-maデータ承継datasuccessionシステム移行日店舗id継続判断記録) | 横断 | `実装済み` | 高 | M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断・合併連動 |
| [A-05](#a-05-ログイン後の最終利用店舗への復帰) | 認証/アクセス | `実装済み` | 中 | ユーザーごとの最終利用店舗の記録と、次回ログイン時の復帰 |
| [A-12](#a-12-医療情報安全管理ガイドライン第70版関連の包括監査運用統制) | 認証/アクセス | `実装済み` | 高 | 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・不審アクセス検知・代行入力・保守等（アプリ側完了、インフラ・運用規程は別管理） |
| [A-14](#a-14-薬歴の拡張仕様追記訂正nsips再完了関連引継ぎおよび薬歴業務-ui) | 認証/アクセス | `実装済み` | 中 | 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 Frontend UI |

---

## 1. 横断・共通基盤（`X-04`, `X-05`）

### X-04. 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元

- **区分**: `実装済み` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L6,L35) / [organization.md](organization.md#L10,L21,L26) / [organization-contracts.md](organization-contracts.md#L15,L28,L43) / [cross-cutting-issues.md](cross-cutting-issues.md#L29-L38,L59): 法人間関係グラフから基準日ごとに報酬上の同一グループを導出・検証する `GroupAssessment`、および特定共同指導・レセプト電算（`CZ`/`KI`）向けの調剤実施日時点「開設者・管理薬剤師・保険薬局コード・届出施設基準」4点セット復元を規定。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/facility_compliance/` に `GroupAssessment` 集約（版・基準日・対象法人・根拠スナップショット・結果メンバー・確定者/日時・状態）と `CorporateRelation` グラフ走査を実装。確定後は不変とし、再評価は別レコード追記（`group_assessments` 系 4 テーブル、`0043_group_assessments`、`APPEND_ONLY_TABLES` 登録）。調剤実施日時点の 4 点セット復元（開設者・管理薬剤師・保険薬局コード・確認済み施設基準）を `as_of` + `recorded_as_of` で提供。`StoreOperationalSnapshot` に管理薬剤師・確認済み施設基準参照を拡張。確定 POST・履歴 GET・4 点セット GET（法人管理者・ベンダースタッフ向け、テナント境界・包括監査ログ・保守代行セッション対応）を実装。
  - **Frontend**: 確定・履歴・4 点セット確認 UI（`frontend/src/features/group-assessments/`、vendor / tenant ページ）と Playwright E2E（`frontend/e2e/group-assessments.spec.ts`）を実装。
- **論点 / 想定される選択肢**:
  - 対象範囲が「施設基準・調剤・請求」フェーズの後続開発項目であるため、別 Issue として計画・切り出しするか、現行フェーズのスコープ内で一部先行実装するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: #480 で実装済み。`confirm-reimbursement-group.md` は `status: stable` に昇格。

### X-05. M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断記録

- **区分**: `実装済み` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L26,L40) / [store.md](store.md#L48,L72,L78) / [organization.md](organization.md#L28-L29) / [organization-contracts.md](organization-contracts.md#L30,L44) / [cross-cutting-issues.md](cross-cutting-issues.md#L17,L21,L44-L59) / [tenant-access.md](tenant-access.md#L39,L74-L81): 吸収合併・事業譲渡・法人成り時の `DataSuccession`（データ承継・承認・部分承継・閲覧範囲）、システム移行日・店舗ID継続判断の記録、譲渡前実績の遡及修正禁止、合併時の関連領域連動を定義。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/corporate/succession.py` に `DataSuccession` 集約（下書き・承認・実行、冪等キー再試行・部分失敗再開・重複コピー禁止、遡及修正ガード）を実装。`backend/app/application/corporate/succession_service.py` が認可境界（ベンダー管理者・当事者法人管理者）と包括監査ログ（#470）を担う。`0047_data_successions`（`data_successions`・`succession_store_scopes`・`succession_idempotency`・`succession_store_copies`・`data_succession_revisions`）と vendor/tenant API（`/api/vendor/data-successions`・`/api/tenant/data-successions`）を実装。`POST /api/corporations/{id}/merge` は消滅法人の状態変更に加え、`CorporateRelation` 終了・店舗所属法人切替・連動トリガ監査（#480 再評価要否含む）を実行する。消滅法人レコードは削除しない。
  - **Frontend**: 対象・件数確認→承認→実行→照合の画面（`frontend/src/features/data-successions/`、vendor / tenant ページ）と Vitest 単体テスト、Playwright E2E（`frontend/e2e/data-successions.spec.ts`、AC-01/AC-02）を実装。
- **論点 / 想定される選択肢**:
  - M&A・データ承継を後続フェーズ（別 Issue）として切り出すか、少なくとも合併時の `CorporateRelation`／店舗チェックや警告等を先に実装するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: #485 で実装済み。`execute-data-succession.md` は `status: stable` に昇格。`guard_no_retroactive_modification`（`backend/app/domain/corporate/succession.py`）は後続の調剤・請求実績領域（`04-dispensing` / `07-reimbursement-billing`）実装時の更新フローへ接続する。

---

## 2. 店舗（`S-05`）

### S-05. 麻薬小売業免許の扱い（対応不要）

[店舗仕様](store.md#モデル上のルール)に従い、麻薬小売業免許は店舗の登録情報として入力・参照・履歴管理する。登録有無・確認状態・有効期限は調剤・請求の操作可否に影響させない。業務ブロックの追加は実装課題から除外した。

---

## 3. 認証・ベンダー認証・テナントアクセス・画面導線（`A-05`, `A-12`, `A-14`）

### A-05. ログイン後の最終利用店舗への復帰

- **区分**: `実装済み` ｜ **重要度**: 中
- **Docs**: [テナントアクセス](tenant-access.md#認可モデルと店舗境界)で、アカウントごとに店舗を記録し、次回ログイン時に現在の利用条件を確認して復帰する仕様を定義。
- **検証**: 店舗アクセス API の統合テストと店舗画面テストで、複数候補からの復帰、記録のアカウント分離、権限外と休止時の扱いを検証する。

### A-12. 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・運用統制

- **区分**: `実装済み`（アプリ側責務完了・インフラ/運用規程は別管理） ｜ **重要度**: 高
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L40,L61-L69) / [vendor-auth.md](vendor-auth.md#L22) / [cross-cutting-issues.md](cross-cutting-issues.md#L70):
    1. 包括的 `AuditLog`（ログイン・閲覧・検索・作成・更新・確定・出力・保守操作、更新前後情報、DBレベル Append-only 改ざん/削除禁止保護）
    2. 保守要員専用 `AssumeRole` セッション
    3. 不審アクセス検知ビュー（営業時間外・退職者ID・未承認代行入力・大量閲覧・外部侵入痕跡）・緊急アラート・定期レビュー
    4. 事務員等の代行入力における代行記録（「誰の代行が・いつ・誰によって」）
    5. 年次システム監査報告・教育訓練実施記録・BYOD台帳・ID棚卸し・NTP同期検証・設定変更自動検知・法定保存ポリシー管理
- **実装側の事実**:
  - **Backend / Frontend**: `#470` で包括的 `AuditLog`（`tenant_audit_logs`、SQLite/PostgreSQL 両対応の DB トリガーによる Append-only 更新・削除防止）、不審アクセス検知ビュー（営業時間外・無効/期限切れアカウント・未確定代行入力・大量患者閲覧・連続拒否）、定期レビュー記録（`tenant_audit_review_records`）、薬歴下書きの代行入力記録（`draft_on_behalf_of_user_id`）、および法人管理画面 `/tenant/audit` を実装済み。`#471` で保守要員専用 `AssumeRole` セッション（`DelegatedSupportSession`：発行要求・承認・開始・終了・取消、対象範囲と期限の検証、包括的監査ログ連携、`/tenant/audit` の保守代行セッション一覧・監査履歴）を実装済み。
  - **残件**: インフラ・運用規程責務（年次システム監査報告・教育訓練・BYOD台帳・NTP同期等）。
- **論点 / 想定される選択肢**:
  - ガイドライン対応・監査ログ基盤を独立したフェーズ／複数 Issue に分割して計画するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（Phase 4: 包括監査・不審アクセス検知・保守 AssumeRole 等へ分割。アプリ/インフラ責務分離は #358 で tenant-access.md へ先行整理）。

### A-14. 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 UI

- **区分**: `実装済み` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L71-L72,L92-L93): 確定済み薬歴への追記・訂正、完了後 NSIPS 変更時の差分確認再完了、イベント間関連登録、フォローアップの店舗間引継ぎ。
- **実装側の事実**:
  - **Backend**: `domain/medication_history/entities.py` と `value_objects.py` に追記・訂正（本人確定・記録元店舗限定・保険薬剤師要件・版競合）・NSIPS 差分確認再完了・イベント間関連・店舗間引継ぎ（権限昇格なし・閉店除外）を実装。`application/medication_history/service.py` が認可境界（記録元店舗の操作権限・保険薬剤師資格）と包括監査ログ（#470）を担い、`0049_medication_history_extensions`（追記訂正・差分確認・関連・引継ぎテーブルと `care_events` の NSIPS 状態列）で永続化する。公開 API（`/api/tenant/medication-history`）に追記・訂正の作成・確定・一覧、NSIPS 変更反映・差分再完了、関連登録・一覧、引継ぎ作成を追加。統合テスト（`test_medication_history_extensions_api.py`、AC-01/AC-02/AC-03）で検証する。
  - **Frontend**: 薬歴閲覧・記載・確定・確定後追記訂正履歴（抹消相当表示）・NSIPS 差分確認再完了・イベント関連・店舗間引継ぎの画面（`frontend/src/features/medication-history/`、`/tenant/medication-history`）と Vitest 単体テスト、Playwright E2E（`frontend/e2e/medication-history.spec.ts`、AC-01/AC-02）を実装。
- **論点 / 想定される選択肢**:
  - 臨床ケア領域（`05-pharmaceutical-care`）の実装フェーズとして別 Issue 化する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: #474 で実装済み。新規ドメイン型は組織・基盤の用語集の `## 薬歴` に登録し、`check-glossary-sync.py` と同期する。
