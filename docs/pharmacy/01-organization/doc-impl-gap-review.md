# ドキュメントと実装のギャップ確認・判断シート（法人・店舗・ユーザー）

- **確認日**: 2026-12-06
- **最終更新日**: 2026-12-08（[#332](https://github.com/SatohaCC/pharmacy-domain/issues/332) で 51 項目、[#357](https://github.com/SatohaCC/pharmacy-domain/issues/357) / サブ Issue `#358`〜`#370`・PR `#371`〜`#383` で Phase 1 の 15 項目を削除し、未解決の 6 項目のみを残置）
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

## 全体サマリ（未解決 6 項目）

| 区分 | 高 | 中 | 低 | 合計 |
| --- | ---: | ---: | ---: | ---: |
| `矛盾` | 0 | 1 | 0 | 1 |
| `実装先行` | 0 | 0 | 0 | 0 |
| `未実装` | 4 | 1 | 0 | 5 |
| `ドキュメント間不整合` | 0 | 0 | 0 | 0 |
| **合計** | **4** | **2** | **0** | **6** |

### 一覧インデックス

| ID | 領域 | 区分 | 重要度 | 概要 |
| --- | --- | --- | --- | --- |
| [X-04](#x-04-報酬上の同一グループ判定groupassessment調剤実施日4点セット復元) | 横断 | `未実装` | 高 | 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元 |
| [X-05](#x-05-maデータ承継datasuccessionシステム移行日店舗id継続判断記録) | 横断 | `未実装` | 高 | M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断・合併連動 |
| [S-05](#s-05-麻薬小売業免許の業務ブロック連携) | 店舗 | `未実装` | 高 | 麻薬小売業免許の業務ブロック連携（調剤・レセプト `TK` ブロック呼び出し元なし） |
| [A-05](#a-05-1店舗自動遷移先-tenantstoresstoreid-が薬歴画面-top-ではなく店舗設定画面) | 認証/アクセス | `矛盾` | 中 | 1店舗自動遷移先 `/tenant/stores/[storeId]` が「薬歴画面 TOP」ではなく店舗ステータス・設定画面 |
| [A-12](#a-12-医療情報安全管理ガイドライン第70版関連の包括監査運用統制) | 認証/アクセス | `未実装` | 高 | 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・不審アクセス検知・代行入力・保守等 |
| [A-14](#a-14-薬歴の拡張仕様追記訂正nsips再完了関連引継ぎおよび薬歴業務-ui) | 認証/アクセス | `未実装` | 中 | 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 Frontend UI |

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

## 2. 店舗（`S-05`）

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

---

## 3. 認証・ベンダー認証・テナントアクセス・画面導線（`A-05`, `A-12`, `A-14`）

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
