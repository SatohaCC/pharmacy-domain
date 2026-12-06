# ドキュメントと実装のギャップ確認・判断シート（法人・店舗・ユーザー）

- **確認日**: 2026-12-06
- **対象ドキュメント**: `docs/pharmacy/01-organization/` 配下（`README.md`, `organization.md`, `organization-contracts.md`, `cross-cutting-issues.md`, `corporate.md`, `store.md`, `staff.md`, `tenant-access.md`, `vendor-auth.md`, `diagram.html`）
- **対象実装**: `backend/app/`（ドメイン・アプリケーション・インフラ・プレゼンテーション）および `frontend/src/`（画面・APIクライアント・フォーム）
- **対象スコープ**: 法人（法人間関係含む）、店舗（物理拠点・屋号・営業日時・許認可・保険指定含む）、ユーザー（スタッフ・勤務・FTE・資格・管理薬剤師・法定ポスト・認証・RBAC／4層権限・画面導線）
- **親 Issue**: [#332](https://github.com/SatohaCC/pharmacy-domain/issues/332)（サブ Issue: `#333`〜`#343`）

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

## 全体サマリ（全 72 項目）

| 区分 | 高 | 中 | 低 | 合計 |
| --- | ---: | ---: | ---: | ---: |
| `矛盾` | 10 | 11 | 5 | 26 |
| `実装先行` | 3 | 8 | 3 | 14 |
| `未実装` | 7 | 10 | 5 | 22 |
| `ドキュメント間不整合` | 0 | 5 | 5 | 10 |
| **合計** | **20** | **34** | **18** | **72** |

### 一覧インデックス

| ID | 領域 | 区分 | 重要度 | 概要 |
| --- | --- | --- | --- | --- |
| [X-01](#x-01-有効期間の半開区間-valid_from-valid_to-統一違反) | 横断 | `矛盾` | 高 | 有効期間の半開区間 `[valid_from, valid_to)` 統一違反（直接操作権限・法定ポスト・店舗運用） |
| [X-02](#x-02-法人-usage_status利用状態の認証認可未検証変更履歴recorded_by-欠落正本境界ズレ) | 横断 | `矛盾` | 高 | 法人 `usage_status` の認証・認可未検証、変更履歴・`recorded_by` 欠落、正本境界ズレ |
| [X-03](#x-03-店舗-system_input_statusシステム入力状態の-storemd-属性表欠落とテナント認可未接続) | 横断 | `矛盾` | 高 | 店舗 `system_input_status` の `store.md` 属性表欠落とテナント認可未接続 |
| [X-04](#x-04-報酬上の同一グループ判定groupassessment調剤実施日4点セット復元) | 横断 | `未実装` | 高 | 報酬上の同一グループ判定（`GroupAssessment`）・調剤実施日4点セット復元 |
| [X-05](#x-05-maデータ承継datasuccessionシステム移行日店舗id継続判断記録) | 横断 | `未実装` | 高 | M&A・データ承継（`DataSuccession`）・システム移行日・店舗ID継続判断・合併連動 |
| [X-06](#x-06-未来日効力日の禁止ルールにおける領域間の非対称性) | 横断 | `実装先行` | 中 | 未来日効力日の禁止ルールにおける領域間の非対称性 |
| [C-01](#c-01-patch-apicorporationsidstatus-経由で存続法人根拠なしに-merged_out-へ遷移可能) | 法人 | `矛盾` | 高 | `PATCH /api/corporations/{id}/status` 経由で存続法人・根拠なしに `merged_out` へ遷移可能 |
| [C-02](#c-02-法人間関係の終了操作で根拠メモを受け付けず直前改訂の根拠を複製保存) | 法人 | `矛盾` | 高 | 法人間関係の「終了」操作で根拠メモを受け付けず直前改訂の根拠を複製保存 |
| [C-03](#c-03-過去履歴訂正correct_historyにおける13桁法人番号の重複チェック漏れ) | 法人 | `矛盾` | 中 | 過去履歴訂正（`correct_history`）における13桁法人番号の重複チェック漏れ |
| [C-04](#c-04-法人keycorporation_keyの対象範囲必須性自動採番の三者不一致) | 法人 | `矛盾` | 中 | 法人Key（`corporation_key`）の対象範囲・必須性・自動採番の三者不一致 |
| [C-05](#c-05-内部法人idcorporationid--corporaterelationidに-uuid-形式制約がない) | 法人 | `矛盾` | 中 | 内部法人ID（`CorporationId` / `CorporateRelationId`）に UUID 形式制約がない |
| [C-06](#c-06-法人間関係の変更は期間根拠の訂正のみで相手法人関係種別は変更不可) | 法人 | `矛盾` | 中 | 法人間関係の「変更」は期間・根拠の訂正のみで相手法人・関係種別は変更不可 |
| [C-07](#c-07-法人登録基本情報変更解散における確認根拠evidenceが任意) | 法人 | `矛盾` | 低 | 法人登録・基本情報変更・解散における確認根拠（`evidence`）が任意 |
| [C-08](#c-08-corporationusagestatus3値と終端存続状態との連動) | 法人 | `実装先行` | 中 | `CorporationUsageStatus`（3値）と終端存続状態との連動（自動停止・更新禁止） |
| [C-09](#c-09-法人間関係の詳細制約逆方向重複禁止異種別重複許容消滅法人登録許容) | 法人 | `実装先行` | 中 | 法人間関係の詳細制約（逆方向重複禁止・異種別重複許容・消滅法人登録許容） |
| [C-10](#c-10-法人履歴の-legacy-種別代表者名必須化文字数制限検索ツリーui別tx初期化) | 法人 | `実装先行` | 低 | 法人履歴の `legacy` 種別・代表者名必須化・文字数制限・検索/ツリーUI・別Tx初期化 |
| [C-11](#c-11-法人の過去履歴訂正-ui-および法人間関係の記録時点recorded_as_of照会-ui) | 法人 | `未実装` | 中 | 法人の過去履歴訂正 UI および法人間関係の記録時点（`recorded_as_of`）照会 UI |
| [C-12](#c-12-ベンダー内ロールの書き込み権限分離および法人テナント側の自法人情報関係参照導線) | 法人 | `未実装` | 中 | ベンダー内ロールの書き込み権限分離および法人テナント側の自法人情報・関係参照導線 |
| [C-13](#c-13-13桁法人番号のチェックディジット国税庁検査用数字検証) | 法人 | `未実装` | 低 | 13桁法人番号のチェックディジット（国税庁検査用数字）検証 |
| [S-01](#s-01-屋号および店舗マスタ管理の操作主体法人が管理-vs-ベンダー専用) | 店舗 | `矛盾` | 高 | 屋号および店舗マスタ管理の操作主体（Docs: 法人が管理 vs 実装: ベンダー専用） |
| [S-02](#s-02-基準日スナップショットstoreoperationalsnapshotおよび一覧テナント画面での屋号薬局名欠落) | 店舗 | `矛盾` | 高 | 基準日スナップショットおよび一覧・テナント画面での屋号・薬局名（「屋号＋店舗名」）欠落 |
| [S-03](#s-03-保険薬局指定の電子証明書インストール確認--適用切替2段階ワークフロー) | 店舗 | `実装先行` | 高 | 保険薬局指定の「電子証明書インストール確認 → 適用切替」2段階ワークフロー |
| [S-04](#s-04-frontend-物理拠点storelocationui-の属性訂正履歴表示の大幅欠落) | 店舗 | `未実装` | 高 | Frontend 物理拠点（`StoreLocation`）UI の属性・訂正・履歴表示の大幅欠落 |
| [S-05](#s-05-麻薬小売業免許の業務ブロック連携) | 店舗 | `未実装` | 高 | 麻薬小売業免許の業務ブロック連携（調剤・レセプト `TK` ブロック呼び出し元なし） |
| [S-06](#s-06-行政許可facilitylicenseの詳細ルールother重複管理predecessor_idconfirmed期限変換) | 店舗 | `実装先行` | 中 | 行政許可（`FacilityLicense`）の詳細ルール（`other`・`predecessor_id`・`confirmed`・期限変換） |
| [S-07](#s-07-店舗屋号の詳細更新制約準備中止改称禁止レガシー自由入力等) | 店舗 | `実装先行` | 中 | 店舗・屋号の詳細更新制約（準備中止改称禁止・同日再切替禁止・レガシー自由入力等） |
| [S-08](#s-08-backend-実装済み店舗-api根拠メモevidence閉店閲覧オプション-ui-の-frontend-未接続) | 店舗 | `未実装` | 中 | Backend 実装済み店舗 API・根拠メモ（`evidence`）・閉店閲覧オプション UI の未接続 |
| [S-09](#s-09-統一履歴更新-apipost-apistoresidhistoryupdatesと旧個別-api-の並存) | 店舗 | `実装先行` | 低 | 統一履歴更新 API（`POST /api/stores/{id}/history/updates`）と旧個別 API の並存 |
| [S-10](#s-10-営業日時優先判定ロジック詳細と電話番号fax-バリデーションの-befe-差異) | 店舗 | `実装先行` | 低 | 営業日時優先判定ロジック詳細と電話番号/FAX バリデーションの BE/FE 差異 |
| [S-11](#s-11-物理拠点の医療機関からの構造的機能的経済的独立性確認の粒度) | 店舗 | `未実装` | 低 | 物理拠点の「医療機関からの構造的・機能的・経済的独立性確認」の粒度（単一 boolean） |
| [U-01](#u-01-管理薬剤師の1店舗1名専任制約が未検証) | ユーザー | `矛盾` | 高 | 管理薬剤師の「1店舗1名専任」制約が未検証（同一店舗への複数人・重複就任が通る） |
| [U-02](#u-02-法定責任者ポストの汎用構造と管理薬剤師の完全分断) | ユーザー | `矛盾` | 高 | 法定・責任者ポストの汎用構造と管理薬剤師の完全分断 |
| [U-03](#u-03-店舗配属の禁止区分主所属が-frontend-ui-に表示されている) | ユーザー | `矛盾` | 高 | 店舗配属の禁止区分「主所属」が Frontend UI に表示されている |
| [U-04](#u-04-店舗配属の担当役割店長副店長等の社内役職名属性) | ユーザー | `未実装` | 高 | 店舗配属の「担当役割（店長・副店長等の社内役職名）」属性 |
| [U-05](#u-05-管理薬剤師任命時の-tenure_from-固定送信と届出状態無視の常時警告評価) | ユーザー | `矛盾` | 中 | 管理薬剤師任命時の `tenure_from` 固定送信と、届出状態を参照しない常時警告評価 |
| [U-06](#u-06-ユーザー詳細-ui-の資格ガード案内が薬剤師と保険薬剤師を混同) | ユーザー | `矛盾` | 中 | ユーザー詳細 UI の資格ガード案内が「薬剤師」と「保険薬剤師」を混同 |
| [U-07](#u-07-スタッフ基本情報staffテーブルにバイテンポラル変更履歴がない) | ユーザー | `矛盾` | 中 | スタッフ基本情報（`Staff`）テーブルにバイテンポラル・変更履歴がない |
| [U-08](#u-08-常勤換算fteapi-のみ法人一般者tenant_viewerに許可されていない) | ユーザー | `矛盾` | 低 | 常勤換算（FTE）API のみ法人一般者（`tenant_viewer`）に許可されていない |
| [U-09](#u-09-店舗営業時間更新権限の個別付与取消機能staff_schedule_grants) | ユーザー | `実装先行` | 高 | 店舗営業時間更新権限の個別付与・取消機能（`staff_schedule_grants`） |
| [U-10](#u-10-ベンダーによる法人スタッフ資格情報セキュリティ責任者法人職種の広範な管理-apiui) | ユーザー | `実装先行` | 高 | ベンダーによる法人スタッフ・資格・情報セキュリティ責任者・法人職種の広範な管理 |
| [U-11](#u-11-スタッフ登録時権限一括付与valid_until仮pw再設定利用停止時連動配属区分4値等) | ユーザー | `実装先行` | 中 | スタッフ登録時権限一括付与・`valid_until`・仮PW再設定・停止時セキュリティ責任者終了等 |
| [U-12](#u-12-勤務予定実績管理および常勤換算fteの-frontend-uiapi-クライアント) | ユーザー | `未実装` | 高 | 勤務予定・実績管理および常勤換算（FTE）の Frontend UI・API クライアント |
| [U-13](#u-13-所属関係契約区分の-frontend-ui-および所属配属の訂正終了切替時点照会-ui) | ユーザー | `未実装` | 高 | 所属関係（契約区分）の Frontend UI および所属・配属の訂正・終了・切替・時点照会 UI |
| [U-14](#u-14-管理薬剤師の訂正他法人兼務申告確認要件評価assessmentの-frontend-ui) | ユーザー | `未実装` | 中 | 管理薬剤師の訂正・他法人兼務申告/確認・要件評価（`/assessment`）の Frontend UI |
| [U-15](#u-15-資格選択肢の管理栄養士栄養士および資格訂正時点照会-ui) | ユーザー | `未実装` | 中 | 資格選択肢の「管理栄養士」「栄養士」および資格訂正・時点照会 UI |
| [U-16](#u-16-常勤換算fteの目的制度版に応じた職種資格フィルタリングおよび-staff_id-別根拠) | ユーザー | `未実装` | 中 | 常勤換算（FTE）の目的・制度版に応じた職種/資格フィルタリングおよび `staff_id` 別根拠 |
| [U-17](#u-17-勤務予定plannedの時間重複検出と実績確認専用操作) | ユーザー | `未実装` | 低 | 勤務予定（`planned`）の時間重複検出と、実績確認専用操作 |
| [A-01](#a-01-ベンダー管理コンソールのユーザー導線3ルートのうち2ルートが消滅除外) | 認証/アクセス | `矛盾` | 高 | ベンダー管理コンソールのユーザー導線3ルートのうち2ルートが消滅／除外 |
| [A-02](#a-02-roleassignment-の1ユーザー1所属不変条件が-db-制約で強制されていない) | 認証/アクセス | `矛盾` | 高 | `RoleAssignment` の「1ユーザー1所属」不変条件が DB 制約で強制されていない |
| [A-03](#a-03-ベンダーによる一般法人ユーザー発行時に職種個人操作権限を設定不可明示拒否) | 認証/アクセス | `矛盾` | 中 | ベンダーによる一般法人ユーザー発行時に「職種・個人操作権限」を設定不可（明示拒否） |
| [A-04](#a-04-ユーザー詳細-2ペイン画面の項目欠落null-ハードコード) | 認証/アクセス | `矛盾` | 中 | ユーザー詳細 2ペイン画面の項目欠落・`null` ハードコード（雇用区分/メール/期限/法人権限） |
| [A-05](#a-05-1店舗自動遷移先-tenantstoresstoreid-が薬歴画面-top-ではなく店舗設定画面) | 認証/アクセス | `矛盾` | 中 | 1店舗自動遷移先 `/tenant/stores/[storeId]` が「薬歴画面 TOP」ではなく店舗ステータス・設定画面 |
| [A-06](#a-06-法人一般者閲覧専用に対して薬歴設定閲覧不可業務画面切替リンク常時表示) | 認証/アクセス | `矛盾` | 低 | 法人一般者に対して Frontend で薬歴設定閲覧不可・業務画面切替リンク常時表示 |
| [A-07](#a-07-業務シェルヘッダーに個人設定導線がなくページ下部-details-に配置) | 認証/アクセス | `矛盾` | 低 | 業務シェルヘッダーに「個人設定」導線がなく、ページ下部 `<details>` に配置 |
| [A-08](#a-08-cli-初期ベンダー管理者発行では-must_change_password--false) | 認証/アクセス | `矛盾` | 低 | CLI 初期ベンダー管理者発行では `must_change_password = False` |
| [A-09](#a-09-ベンダー管理のグローバルデフォルト職種既定権限テンプレート-crud) | 認証/アクセス | `実装先行` | 中 | ベンダー管理のグローバル「デフォルト職種・既定権限テンプレート」CRUD |
| [A-10](#a-10-token_versionによる即時失効と自己保護連動失効ルール) | 認証/アクセス | `実装先行` | 中 | `token_version` によるアクセストークン即時失効、自己保護・上位権限変更時の連動失効 |
| [A-11](#a-11-具体的な識別子api画面パス体系環境変数マルチタブ協調リフレッシュ等) | 認証/アクセス | `実装先行` | 中 | 具体的な識別子・API/画面パス体系・`tenant_id` ログイン・環境変数・マルチタブ協調リフレッシュ |
| [A-12](#a-12-医療情報安全管理ガイドライン第70版関連の包括監査運用統制) | 認証/アクセス | `未実装` | 高 | 医療情報安全管理ガイドライン（第7.0版）関連の包括監査・不審アクセス検知・代行入力・保守等 |
| [A-13](#a-13-ベンダー社員アカウントのライフサイクル管理操作無効化pw再設定ロール変更valid_until-ui) | 認証/アクセス | `未実装` | 中 | ベンダー社員アカウントのライフサイクル管理操作（無効化・PW再設定・ロール変更・`valid_until` UI） |
| [A-14](#a-14-薬歴の拡張仕様確定後追記訂正nsips変更再完了関連引継ぎおよび薬歴業務-ui) | 認証/アクセス | `未実装` | 中 | 薬歴の拡張仕様（追記/訂正・NSIPS再完了・関連・引継ぎ）および薬歴業務 Frontend UI |
| [A-15](#a-15-法人ユーザー発行pw再設定-ui-の安全なパスワード自動生成ボタン) | 認証/アクセス | `未実装` | 低 | 法人ユーザー発行・パスワード再設定 UI の「安全なパスワードの自動生成ボタン」 |
| [D-01](#d-01-01-organizationreadmemd-に-vendor-authmd-が未掲載) | Docs間 | `ドキュメント間不整合` | 中 | `01-organization/README.md` に `vendor-auth.md` が未掲載 |
| [D-02](#d-02-diagramhtmlreadmemdorganization-contractsmd-に旧モデル記述が残存) | Docs間 | `ドキュメント間不整合` | 中 | `diagram.html`・`README.md`・`organization-contracts.md` に旧モデル記述残存（2FA原則実装等） |
| [D-03](#d-03-管理薬剤師の1店舗1名制約が-tenant-accessmd-にはあるが正本-staffmd-に未記載) | Docs間 | `ドキュメント間不整合` | 中 | 管理薬剤師の「1店舗1名」制約が `tenant-access.md` にはあるが正本 `staff.md` に未記載 |
| [D-04](#d-04-ベンダー画面のスタッフ管理導線の食い違いstaffmd-vs-tenant-accessmd) | Docs間 | `ドキュメント間不整合` | 中 | ベンダー画面のスタッフ管理導線の食い違い（`staff.md` vs `tenant-access.md`） |
| [D-05](#d-05-法定掲示項目の選定療養が-facility-compliancemd-と実装にはあるが-storemd-に欠落) | Docs間 | `ドキュメント間不整合` | 中 | 法定掲示項目の「選定療養」が `facility-compliance.md` と実装にはあるが `store.md` に欠落 |
| [D-06](#d-06-企画管理者の指す対象のブレstaffmdtenant-accessmd) | Docs間 | `ドキュメント間不整合` | 低 | 「企画管理者」の指す対象のブレ（情報セキュリティ責任者 vs 管理薬剤師） |
| [D-07](#d-07-corporatemd-内の-corporation_key-対象範囲ゆれ) | Docs間 | `ドキュメント間不整合` | 低 | `corporate.md` 内の `corporation_key` 対象範囲ゆれ |
| [D-08](#d-08-tenant-accessmd-内の初期職種テンプレート内訳記載漏れ) | Docs間 | `ドキュメント間不整合` | 低 | `tenant-access.md` 内の初期職種テンプレート内訳記載漏れ |
| [D-09](#d-09-organization-contractsmd-のスタッフ正本一覧に法定ポストが欠落) | Docs間 | `ドキュメント間不整合` | 低 | `organization-contracts.md` のスタッフ正本一覧に「情報セキュリティ責任者等の法定ポスト」欠落 |
| [D-10](#d-10-屋号モデルおよび開設者関係旧表現の不統一) | Docs間 | `ドキュメント間不整合` | 低 | 屋号モデル（`store.md` vs `cross-cutting-issues.md`）および「開設者関係」旧表現の不統一 |

---

## 1. 横断・共通基盤（`X-01` 〜 `X-06`）

### X-01. 有効期間の「半開区間 `[valid_from, valid_to)` 統一」違反

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [organization.md](organization.md#L20): 店舗の所属法人・拠点・許認可・指定・スタッフ配属・就任期間はすべて半開区間 `[valid_from, valid_to)` で扱う。
  - [organization-contracts.md](organization-contracts.md#L34-L35) / [cross-cutting-issues.md](cross-cutting-issues.md#L25): 業務上の有効期間はすべて `[valid_from, valid_to)` に統一し、切替日 `D` では旧関係の終了と新関係の開始をともに `D` とする。また有効期間と記録日時を分離（バイテンポラル管理）。
- **実装側の事実**:
  - **Backend (`OperationPermission`)**: `backend/app/domain/tenant_access/entities.py:162-206` および `backend/app/infrastructure/persistence/database.py:429` が `valid_from <= valid_to` を許容し、`is_effective_on()` は `valid_from <= day <= valid_to`（**両端含む閉区間**）で評価。
  - **Backend (`StatutoryPostAssignment`)**: `backend/app/domain/staff/statutory_posts.py:68-88` および `backend/app/infrastructure/persistence/database.py:516` が `valid_from <= valid_to` を許容（`end()` で同日交代・解除時に `valid_from == valid_to`）。さらに `backend/app/infrastructure/persistence/statutory_post_repository.py:71,93,136-151` は追記ではなく既存レコードを `UPDATE` 上書きし、有効判定も `ended_at IS NULL` のみ（`as_of` / `recorded_as_of` 照会なし）。
  - **Backend (`StoreOperationRevision`)**: `backend/app/domain/store/history.py:216-222` および `backend/app/infrastructure/persistence/database.py:715-729` は `valid_from` のみで `valid_to` を持たず、`store_operation_repository.py:133-152` が `(valid_from DESC, recorded_at DESC)` で最新1件を選択する暗黙終了方式（履歴一覧APIもなし）。
- **論点 / 想定される選択肢**:
  - Docs どおりすべて半開区間 `[valid_from, valid_to)`・追記型バイテンポラルへ統一するか、UI/業務上「終了日を含む」扱い（直接操作権限など）を例外として Docs に明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。応援・一時操作権限や valid_until の当日含む閉区間、店舗運用の発効日ベース、法定ポストの交代終了履歴は実務上自然なため、半開区間原則の例外として Docs に明文化する。

### X-02. 法人 `usage_status`（利用状態）の認証・認可未検証、変更履歴・`recorded_by` 欠落、正本境界ズレ

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L24,L52): 関係図への法人登録とシステム利用の開始・存続状態と利用状態の区別を記載するが、L32 の `Corporation` 保持情報表には利用状態が未記載。
  - [organization-contracts.md](organization-contracts.md#L25,L30): 正本表で「法人・法人間関係」は `corporate`、「法人の利用設定」は `tenant_access` と分離。
  - [tenant-access.md](tenant-access.md#L33): 管理概念として「法人の利用設定（システム利用状態）」を定義。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/corporate/entities.py:48` および `backend/app/infrastructure/persistence/database.py:50,55` で `corporate` 領域が `corporations.usage_status`（`not_started` / `active` / `suspended`）を所有。
  - **Backend (履歴・記録者欠落)**: `backend/app/application/corporate/commands.py:355-380` (`change_usage_status`) は `revision=None` で保存するため `corporation_history` に履歴を追記せず、DTO/route から渡された `recorded_by`（`principal.user_id`）も破棄している。
  - **Backend (認証・認可未検証)**: `backend/app/infrastructure/persistence/auth_user_query.py:99-115`、`backend/app/application/auth/commands.py:167-290,338-440,642-673`、`backend/app/application/tenant_access/service.py` のいずれもログイン・リフレッシュ・API 実行時に `corporations.usage_status` や `corporations.status` を検証していない（`not_started` / `suspended` / `dissolved` 法人のユーザーでもログイン・API 操作が可能）。
- **論点 / 想定される選択肢**:
  - `usage_status != 'active'`（または `status != 'active'`）時のログイン／API 遮断仕様、履歴記録、正本境界（`corporate` に置くか `tenant_access` に置くか）を確定する必要がある。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #336 / #338。利用停止・未開始・解散済み法人の認証/認可遮断と変更履歴・recorded_by 記録を実装修正し、正本は corporate 領域として Docs を統一する。

### X-03. 店舗 `system_input_status`（システム入力状態）の `store.md` 属性表欠落とテナント認可未接続

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L41): 店舗 (`PharmacyStore`) の保持情報に「店舗ID、所属法人ID、店舗名、営業状態」のみ記載（`system_input_status` の記載なし）。
  - [store.md](store.md#L96): 「実世界の営業状態とシステムの入力可否は分離する。閉店後も返戻処理・訂正・法定保存目的の参照を可能とする。」
- **実装側の事実**:
  - **Backend (`store`)**: `backend/app/domain/store/entities.py:35`, `value_objects.py:127-131`, `database.py:567,573,589,598` で `StoreSystemInputStatus`（`enabled` / `read_only`）を実装し、イベント履歴も保持。
  - **Frontend**: `frontend/src/features/stores/StoreForms.tsx:257-267`, `StoreList.tsx:71,85-87` でベンダー画面から設定・表示可能。
  - **Backend (`tenant_access`)**: `backend/app/infrastructure/persistence/tenant_access_repository.py:189-227` は `stores.system_input_status` を取得すらしておらず、`backend/app/application/tenant_access/service.py:410-414,2070-2197` の `_store_access_mode()` は `business_status` と `closed_store_view_enabled` のみで `full` / `read_only` / `denied` を決定している（`system_input_status` は `store` コンテキスト外で参照ゼロ）。
- **論点 / 想定される選択肢**:
  - `system_input_status = 'read_only'` のときにテナント側の書き込み操作（薬歴記載・確定・設定変更など）を実際に読み取り専用へ制限する接続を行うか、あるいは `business_status` + `closed_store_view_enabled` に一本化して廃止するか。Docs への属性追記も要判断。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #340 / #338。system_input_status=read_only の店舗で薬歴記載・確定・設定変更を遮断するよう認可連動し、store.md 属性表へ追記する。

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

### X-06. 未来日効力日の禁止ルールにおける領域間の非対称性

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md) / [store.md](store.md) / [staff.md](staff.md) / [organization-contracts.md](organization-contracts.md): 将来の効力日を禁止する記載はなく、むしろ切替日 `D` による事前設定や予約的な変更と整合する表現が多い。
- **実装側の事実**:
  - **Backend (未来日禁止)**: 法人登録・更新・訂正・状態変更（`backend/app/application/corporate/commands.py:56-63`）、店舗登録・改称・状態変更・入力状態変更・所属法人切替・拠点登録/移転・屋号登録/切替（`backend/app/application/store/commands.py:43-51`, `mappers.py:103-114`, `location_commands.py:113,150`, `brand_commands.py:120,154`）、法定ポスト任命・解除（`backend/app/application/staff/statutory_post_service.py:163-167`）は JST 当日超の `effective_date` / `valid_from` を禁止。
  - **Backend (未来日許容)**: 法人間関係（`relation_commands.py:61`、FE に「開始予定」表示あり）、法人の `valid_to`（`dto/corporations.py:19,32`）、屋号終了（`brand_commands.py:205-236`）、店舗運用情報（`operation_commands.py:68`）、行政許可（`facility_license_service.py:112`）、保険薬局指定（`insurance_designation_service.py:134`）、直接操作権限（`tenant_access/entities.py:157-158`）は未来日を許容。
- **論点 / 想定される選択肢**:
  - どの操作で未来日（予定登録）を許容／禁止するかの設計方針を統一するか、現状の使い分けを仕様として Docs に明文化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。未来日効力日の禁止・許容ルール（法人/店舗/拠点/屋号登録・法定ポストは未来日禁止、法人間関係/運用/許可/保険指定/操作権限は許容）を Docs に明文化する。

---

## 2. 法人・法人間関係（`C-01` 〜 `C-13`）

### C-01. `PATCH /api/corporations/{id}/status` 経由で存続法人・根拠なしに `merged_out` へ遷移可能

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L40,L50): 吸収合併では消滅法人と存続法人を区別し、消滅・存続法人、効力日、変更根拠を法人の履歴として記録する。
- **実装側の事実**:
  - **Backend**: 合併専用 API `POST /api/corporations/{corporation_id}/merge`（`backend/app/presentation/routes/corporations.py:266-287`, `dto/corporations.py:65-72`）は `surviving_corporation_id`・`effective_date`・`evidence` を必須とする。
  - 一方、`PATCH /api/corporations/{id}/status`（`dto/corporations.py:36-41` `CorporationStatusChangeRequest`）も `status: Literal["active", "dissolved", "merged_out"]` を受理し、`presentation/mappers/corporations.py:68-79` は `surviving_corporation_id=None` を渡す。`commands.py:327-331` の根拠チェックが `if surviving_id is not None and audit.evidence is None:` のため、汎用エンドポイントから `surviving_corporation_id=None`・`evidence=None` で `merged_out` へ遷移可能（なお `active` はドメイン側で拒否されるため DTO に不要に含まれている）。
- **論点 / 想定される選択肢**:
  - `CorporationStatusChangeRequest` から `merged_out`（および遷移不可の `active`）を除外し、合併は `/merge` のみに限定すべき。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #337。汎用ステータスAPIの status を dissolved のみに制限し、合併は POST /merge（存続法人・根拠必須）に一本化する。

### C-02. 法人間関係の「終了」操作で根拠メモを受け付けず直前改訂の根拠を複製保存

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L49): 法人間関係の登録・変更・終了では「相手法人、関係種別、効力日、根拠メモ」を記録し、過去の関係履歴を保持する。
  - [organization-contracts.md](organization-contracts.md#L48): 変更前後・有効期間・変更者・記録日時・根拠を履歴として保持する。
- **実装側の事実**:
  - **Backend**: `backend/app/presentation/dto/corporate_relations.py:36-41` (`CorporateRelationEndRequest`) は `valid_to: date` のみ定義（`extra="forbid"`）。`backend/app/application/corporate/relation_commands.py:127-141` (`end_relation`) は `evidence` 引数を持たず、直前改訂の `previous_audit.evidence` を複製して保存。
  - **Frontend**: `frontend/src/features/corporate-relations/CorporateRelationActionPanels.tsx:114-142` の終了フォームは「終了日」のみで根拠入力欄なし。
- **論点 / 想定される選択肢**:
  - 終了 DTO・コマンド・UI に `evidence`（任意または必須）を追加し、終了時の根拠を正しく記録できるようにするか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #342。法人間関係の終了 API・UI に必須の evidence（終了根拠メモ）を追加し、直前根拠の複製を廃止する。

### C-03. 過去履歴訂正（`correct_history`）における13桁法人番号の重複チェック漏れ

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L56): 「13桁の法人番号を持つ法人区分は番号による重複を確認する。」
- **実装側の事実**:
  - **Backend**: `register_corporation()`（`backend/app/application/corporate/commands.py:129-132`）は `exists_by_corporate_number()` で重複確認するが、`_record_profile_change()`（`commands.py:196-292`）はチェックを行わない。DB 一意制約 `uq_corporations_corporate_number`（`database.py:65-71`）も現在投影テーブル `corporations` にしか存在しないため、`correct_history()` で現在投影が変わらない過去期間に他法人の法人番号を設定しても重複エラーにならない。
- **論点 / 想定される選択肢**:
  - `correct_history` でも他法人の法人番号との重複（少なくとも同一期間重複または全履歴重複）を禁止するか、過去訂正時の許容範囲を定めるか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #337。過去履歴訂正（correct_history）でも他法人の13桁法人番号との重複を検証し 409 で拒否する。

### C-04. 法人Key（`corporation_key`）の対象範囲・必須性・自動採番の三者不一致

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32,L58): L32 の保持情報表では全法人の属性として記載しつつ、L58 では「システム利用対象となる法人には、ベンダー任意指定の法人Keyを設定する」と記載。
- **実装側の事実**:
  - **Backend (DB / API)**: `database.py:43,60-64` で `corporations.corporation_key` は参照専用法人を含め全件 `NOT NULL` かつ全体ユニーク。API 上（`entities.py:77,83-85`, `primitives.py:171-180`, `commands.py:119-145`）は `corporation_key: str | None = None` で省略可能であり、省略時は SHA-256 から6文字を自動導出する。
  - **Frontend**: `frontend/src/features/corporations/CorporationFormPage.tsx:306-312,478-502` では `usage_status` に関わらず新規登録時に必須入力（空欄ブロック）。なお `frontend/src/features/corporations/useCorporations.ts:47-57` の `useCreateCorporation` の入力型定義には `corporation_key` が欠落している。
- **論点 / 想定される選択肢**:
  - 参照専用法人を含め全法人で必須（または省略時は自動採番）とするか、UI の必須/自動採番と Docs の記述を揃える。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #337 / #338。useCreateCorporation 型定義に corporation_key を補完し、Docs を「全法人必須（API省略時自動導出・UI必須）」に統一する。

### C-05. 内部法人ID（`CorporationId` / `CorporateRelationId`）に UUID 形式制約がない

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32,L58): 「内部不変法人ID（UUID）」「内部PKはUUIDを維持」。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/foundation/identifiers.py:10,30` および `backend/app/domain/corporate/identifiers.py:8-34` は `_DEFAULT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")`（最大128文字）のみ検証し、UUID 形式チェックがない。自動採番 `Uuid4Generator.new_id()`（`backend/app/infrastructure/clock.py:15-20`）もハイフンなし32桁 hex 文字列を返す。
- **論点 / 想定される選択肢**:
  - 既存テスト用ID（`corp-1` 等）との互換性のため現状の文字列IDを許容し Docs 表現を調整するか、UUID 形式を厳格化するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。既存テスト互換を保ち、内部IDは英数字・ハイフン・アンダースコア（自動採番はUUIDv4 hex）として Docs 表現を合わせる。

### C-06. 法人間関係の「変更」は期間・根拠の訂正のみで相手法人・関係種別は変更不可

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L49): 「法人間関係の登録・変更・終了：相手法人、関係種別、効力日、根拠メモ」。
- **実装側の事実**:
  - **Backend**: `backend/app/presentation/dto/corporate_relations.py:26-34` (`CorporateRelationCorrectionRequest`) および `relation_commands.py:84-125` (`correct_relation`) で変更できるのは `valid_from` / `valid_to` / `evidence` のみで、`source_corporation_id` / `target_corporation_id` / `relation_type` は不変。なお `routes/corporate_relations.py:109` の docstring に「関係の期間・根拠・**確認状態**を訂正する。」とあるが、確認状態フィールドは未存在。
- **論点 / 想定される選択肢**:
  - 相手法人・関係種別を変える場合は「終了＋新規登録」とする業務運用を Docs に明記する（あわせて docstring の「確認状態」誤記を修正する）か、変更 API を拡張するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #342 / #338。相手法人・関係種別の変更は「終了＋新規登録」とする運用を Docs に明記し、route docstring の「確認状態」誤記を削除する。

### C-07. 法人登録・基本情報変更・解散における確認根拠（`evidence`）が任意

- **区分**: `矛盾` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L47,L50) / [organization-contracts.md](organization-contracts.md#L48): 法人登録の確認根拠、各変更の根拠を履歴として保持する。
- **実装側の事実**:
  - **Backend**: `backend/app/application/corporate/commands.py:127,229,311,327-331` で `normalize_evidence(..., required=True)` が強制されるのは `correct_history` と存続法人指定の合併のみで、法人登録・基本情報更新・解散では `evidence=None` を許容している。
- **論点 / 想定される選択肢**:
  - 登録・更新・解散でも根拠必須にするか、任意入力（訂正・合併のみ必須）として Docs を揃えるか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。登録・通常更新・解散では任意、訂正・合併では根拠必須とする現行仕様を Docs に合わせる。

### C-08. `CorporationUsageStatus`（3値）と終端存続状態との連動

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L24,L52): 「関係図への法人登録とシステム利用の開始を区別する」「法人の存続状態とシステムの利用状態を区別する」とのみ記載。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/corporate/value_objects.py:50-76,99-105` で `CorporationUsageStatus`（`not_started` / `active` / `suspended`）と `CorporationStatusRule` を定義。`entities.py:159-165,331-333,367-393` で `dissolved` / `merged_out` 遷移時に `usage_status` を自動で `suspended` に変更し、終端状態からの `usage_status="active"` 変更および通常プロフィール更新（`update_profile`）を禁止している（`correct_history` のみ許可）。
- **論点 / 想定される選択肢**:
  - 実装済みの状態連動・編集制限仕様を `corporate.md` へ追記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。CorporationUsageStatus 3値と終端存続状態（解散/合併時の自動利用停止・更新禁止）の仕様を corporate.md に追記する。

### C-09. 法人間関係の詳細制約（逆方向重複禁止・異種別重複許容・消滅法人登録許容）

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L6-L7) / [cross-cutting-issues.md](cross-cutting-issues.md#L10,L35-L36): `親子（支配）` の単一親・循環検出と、`関連会社`・`FC・VC契約` の複数相手許容・方向明示のみ記載。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/corporate/services.py:27-43,78-97` で `affiliate` / `fc_vc` に `reject_reverse_duplicate=True` を適用し逆方向の重複期間を拒否。一方、`relation_type` が異なれば同一ペア間に同時重複登録を許容（例：`parent_child` と `affiliate`）。また `relation_commands.py:74-75` は両端法人の存在確認のみで解散・合併消滅済み法人への関係登録を制限していない。
- **論点 / 想定される選択肢**:
  - 逆方向重複禁止や異種別重複・消滅法人への登録可否（過去の親子・資本関係登録のため許容するか等）を整理して Docs へ明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。affiliate/fc_vc の逆方向重複禁止・異種別重複許容・消滅法人への過去関係登録許容を corporate.md に追記する。

### C-10. 法人履歴の `legacy` 種別・代表者名必須化・文字数制限・検索/ツリーUI・別Tx初期化

- **区分**: `実装先行` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32,L58): 属性一覧と初期職種テンプレート自動適用のみ記載。
- **実装側の事実**:
  - **Backend**: `CorporationChangeKind`（`value_objects.py:120-126`）に `legacy` を含む6種別。法人名・代表者名最大200文字、所在地最大500文字（空文字許容）、根拠メモ最大1000文字、制御文字禁止（`primitives.py:11-16,28-169`, `audit.py:41-78`）。代表者名はドメイン上 `None` 可だが API/UI では必須・`null` 不可（`dto/corporations.py:15`, `commands.py:152,216-225`, `CorporationFormPage.tsx:297-305,532`）。初期職種テンプレート適用は `commands.py:163-170` で法人作成コミット後の別トランザクション実行。
  - **Frontend**: `CorporationsWorkspace.tsx:175-237` の5項目横断検索・複合フィルタ、`CorporateRelationTreeView.tsx` の階層ツリー表示。
- **論点 / 想定される選択肢**:
  - 細部仕様として Docs へ反映するか（代表者名の必須性・初期職種適用に失敗した際のロールバック要否含む）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。legacy 履歴種別・代表者名必須・文字数制限・5項目検索/ツリーUI・別Tx初期化の仕様を Docs に補足する。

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
  - メモ: 後続フェーズ（ベンダー管理画面の過去履歴訂正・recorded_as_of 照会 UI 拡張として別 Issue 化）。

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
  - メモ: 後続フェーズ（vendor_member 権限分離および法人側自法人参照導線として別 Issue 化）。

### C-13. 13桁法人番号のチェックディジット（国税庁検査用数字）検証

- **区分**: `未実装` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32,L56): 13桁の法人番号。
- **実装側の事実**:
  - **Backend / Frontend**: `backend/app/domain/corporate/primitives.py:13,94-104`（`[0-9]{13}`）および `frontend/src/features/corporations/CorporationFormPage.tsx:101`（`/^\d{13}$/`）ともに半角数字13桁の形式チェックのみで、国税庁法人番号のチェックディジット検証は未実装。
- **論点 / 想定される選択肢**:
  - チェックディジット検証を追加するか（テストデータのダミー番号が通らなくなる点に留意）、形式チェックのみで良いとするか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[x] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 後続フェーズ（チェックディジット検証導入時にテストデータ整備と合わせて別 Issue 化）。

---

## 3. 店舗・物理拠点・屋号・営業日時・許認可・保険指定（`S-01` 〜 `S-11`）

### S-01. 屋号および店舗マスタ管理の操作主体（法人が管理 vs ベンダー専用）

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L23,L29): 屋号は「法人が登録・管理し、店舗に割り当てる名称」「1. 法人が自ら管理する屋号を登録する。法人は複数の屋号を持てる。」
  - [store.md](store.md#L50,L54): 管理画面では連絡先・営業時間を「基本情報」でまとめ保存し、所在地・屋号の割り当て・許可・保険指定を店舗入口で更新する（操作主体の限定なし）。
- **実装側の事実**:
  - **Backend**: 屋号・店舗・運用・許可・保険指定の全ルーターが `Depends(require_vendor_user)` 専用（`routes/corporations.py:56,71-91`, `routes/stores.py:76`, `routes/store_operations.py:36`, `routes/facility_licenses.py:54`, `routes/insurance_designations.py:178`）。テナント側 API は `GET /api/tenant/stores*`（閲覧のみ：`routes/tenant_access.py:386-405`）のみ。
  - **Frontend**: テナント店舗管理詳細（`TenantManageStoreDetailContainer.tsx:161-227`）で編集可能なのは薬歴設定のみで、屋号・店舗基本情報・所在地・営業時間・許可・保険指定はベンダー画面（`features/stores/*`, `CorporationStoreBrands.tsx`）にしか存在しない。
- **論点 / 想定される選択肢**:
  - 屋号や店舗営業時間・連絡先等を法人管理者／店舗管理者にも開放するか、または店舗マスタ／屋号管理はベンダー代行運用とし Docs の主語を修正するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。屋号・店舗基本マスタの管理主体がベンダー代行である現行設計を store.md に反映する（テナント側は薬歴設定のみ）。

### S-02. 基準日スナップショット（`StoreOperationalSnapshot`）および一覧・テナント画面での屋号・薬局名欠落

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L17,L35,L108): 「**薬局名 ＝ 屋号 ＋ 店舗名**」「基準日時点の薬局名は、その日に適用される屋号と店舗名を組み合わせて求める」「基準日時点の薬局名（屋号と店舗名）…のスナップショットを提供する」。
- **実装側の事実**:
  - **Backend**: `StoreOperationalSnapshot`（`backend/app/application/store/contracts.py:708-719`）は `store: StoreItem`（店舗名 `name` のみ）を含み、屋号・薬局名フィールドを持たない。`insurance_designation_repository.py:143-179` (`get_snapshot`) も `store_brand_assignments` を読み込んでいない。
  - **Frontend**: 時点照会タブ（`StoreComplianceForms.tsx:480-481`）・店舗一覧（`StoreList.tsx:82`）・テナント画面（`TenantStoreCards.tsx:15`, `TenantManageStoresContainer.tsx:132`, `TenantStoreDetailContainer.tsx:81`）いずれも店舗名のみ表示（薬局名合成は `StoreForms.tsx:237` のみ）。
- **論点 / 想定される選択肢**:
  - `StoreOperationalSnapshot` および店舗照会 DTO・UI に基準日時点の屋号と合成済み「薬局名」を追加すべきか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #334。店舗スナップショット・店舗一覧・テナント画面で基準日時点の「薬局名＝屋号＋店舗名」を返却・表示する。

### S-03. 保険薬局指定の「電子証明書インストール確認 → 適用切替（旧指定自動終了）」2段階ワークフロー

- **区分**: `実装先行` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [store.md](store.md#L46,L102-L103) / [organization.md](organization.md#L14) / [cross-cutting-issues.md](cross-cutting-issues.md#L16): 保険指定の属性としてコード・指定日・適用期間・`predecessor_id` のみ記載。電子証明書や保留/適用状態は未記載（`docs/pharmacy/discussion-log.md:715` にのみ「M&A・移転時の電子証明書インストール前の旧薬局コード変更禁止ガード」が記録されている）。
- **実装側の事実**:
  - **Backend**: `InsuranceDesignation`（`backend/app/domain/store/history.py:391-428`, `database.py:771-772,776`）に `electronic_certificate_installed_at` と `activated_at` を持ち、電子証明書未確認での適用を禁止。`switch_insurance_designation()`（`domain/store/services.py:53-78`）は適用時に同一店舗の重複する適用済み先行指定（1件かつ `previous.valid_from < target.valid_from`）を自動で `valid_to = target.valid_from` に終了する。API は個別3本＋統一履歴更新2種（`routes/insurance_designations.py:91-104,256-343`）。
  - **Frontend**: `StoreComplianceForms.tsx:352-395` で電子証明書インストール日時入力＋一括切替 UI を実装。
- **論点 / 想定される選択肢**:
  - `discussion-log.md` に決定済みの仕様であるため、`store.md` 等へ2段階ワークフローと自動終了条件を明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。discussion-log.md:715 で決定済みの電子証明書確認→適用切替2段階ワークフローを store.md に反映する。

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
  - メモ: 後続フェーズ（物理拠点の緯度経度・設備/確認フラグ・訂正・履歴 UI 拡張として別 Issue 化）。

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
  - メモ: 後続フェーズ（調剤・レセプト TK 領域の実装時に別 Issue 化）。

### S-06. 行政許可（`FacilityLicense`）の詳細ルール（`other` 重複管理・`predecessor_id`・`confirmed`・期限変換）

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [store.md](store.md#L46,L101,L104): 許可種別・名義人・発行者・番号・有効期間/期限、および「営業状態と許認可確認状態の分離」のみ記載。`confirmed`、`predecessor_id`、`narcotics_retail` の必須期限日や確認済みガードは未記載。
- **実装側の事実**:
  - **Backend**: `FacilityLicenseKind`（`value_objects.py:323-329`: `pharmacy_opening`, `narcotics_retail`, `store_sales`, `other`）。`other` のみ許可番号一致時のみ重複禁止（`services.py:23-35`）。`confirmed: bool` と `predecessor_id` を保持し、`narcotics_retail` は `expires_on` 必須＆閉区間（`expires_on + 1日`）へ変換（`history.py:308-376`, `database.py:752`）。`predecessor_id` 指定時は先行許可を自動終了（複数後継禁止：`facility_license_service.py:135-145`）。`narcotics_retail_number()` は `confirmed == True` かつ一意のときのみ番号を返す（`services.py:38-50`）。
- **論点 / 想定される選択肢**:
  - 実装先行で確定している細部仕様を `store.md` へ追記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。行政許可の詳細ルール（other 重複管理・predecessor_id・confirmed 必須・expires_on 閉区間変換）を store.md に反映する。

### S-07. 店舗・屋号の詳細更新制約（準備中止改称禁止・レガシー自由入力等）

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [store.md](store.md#L29-L33,L74-L105): 屋号は法人管理の屋号から選択（単独終了の記載なし）。営業状態遷移と所属法人切替を記載。
- **実装側の事実**:
  - **Backend**:
    - 準備中止（`preparation_cancelled`）時の改称禁止（`domain/store/entities.py:59-63`, `StoreForms.tsx:246`）。
    - 開設準備（`preparing`）登録時は所属法人が `active` 必須（`open` / `closed` 取込は解散・合併法人でも可：`store/commands.py:135-139`）。
    - 営業状態の遡及変更禁止（直近変更日より前を禁止：`entities.py:80-84`）。
    - 所属法人切替先法人は `active` 必須、同日再切替禁止（`effective_date <= latest_transfer_date` 禁止：`entities.py:112-116`）。
    - 屋号のレガシー自由入力経路残存：`POST /api/stores` は `brand_id` 必須だが、`POST /brands` および `/brands/switch` は `brand_id` 未指定時に自由文字列 `brand_name` を許容（`dto/stores.py:194-215`, `brand_commands.py:55-63`）。
    - 屋号単独終了操作 `end_brand`（`routes/stores.py:467-489`）が存在（FE 未使用）。法人屋号マスター `corporation_store_brands` は登録・一覧のみで変更・削除 API なし（`routes/corporations.py:71-91`）。
- **論点 / 想定される選択肢**:
  - 各種制約を Docs へ追記するか、また屋号のレガシー自由入力経路の廃止・法人屋号マスターの変更/削除 API 要否を判断する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。準備中止時の改称禁止・同日再切替禁止・屋号単独終了・法人屋号カタログ登録限定等を store.md に反映する。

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
  - メモ: 後続フェーズ（店舗 evidence 入力・履歴一覧・closed-view-option 設定 UI として別 Issue 化）。

### S-09. 統一履歴更新 API（`POST /api/stores/{id}/history/updates`）と旧個別 API の並存

- **区分**: `実装先行` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [store.md](store.md#L52-L54): 「店舗を入口として更新する」「更新方式の切替前に記録された履歴も参照できる」と概念のみ記載。
- **実装側の事実**:
  - **Backend**: `backend/app/presentation/routes/insurance_designations.py:91-268` に `kind` 10種を受理する統一更新 API が実装され、旧個別エンドポイントと並存（業務キー特定・重複時 409 Conflict）。
- **論点 / 想定される選択肢**:
  - API 設計方針（統一更新 API と旧 API の整理・廃止予定等）を Docs に補足するか現状維持か。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。統一履歴更新 API と旧個別 API の並存方針を store.md に補足する。

### S-10. 営業日時優先判定ロジック詳細と電話番号/FAX バリデーションの BE/FE 差異

- **区分**: `実装先行` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [store.md](store.md#L45,L96): 曜日別通常営業時間、日別例外、休日輪番を保持することを記載（判定優先順や番号形式の記載なし）。
- **実装側の事実**:
  - **Backend**: `OpeningInterval`（`[start, end)`・`24:00` 許容・重複禁止）、`DailyOpeningHours.classify()` の判定順（`holiday_rotation` → `temporary_closure` → `within_business_hours` → `outside_hours`：`domain/store/value_objects.py:389-503`）。
  - **Backend vs Frontend（電話番号/FAX）**: Backend（`value_objects.py:350`）はハイフンなし・括弧・スペース・国際番号を許容するが、Frontend（`StoreOperationForms.tsx:39,54-77`）は日本国内ハイフン区切り（または `+81-...`）のみ許可し送信ブロック。
- **論点 / 想定される選択肢**:
  - 営業時間判定ロジックを Docs に補足するか、電話番号バリデーションを BE/FE で揃えるか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。営業時間優先判定ロジックおよび Frontend での日本電話番号形式バリデーション方針を store.md に補足する。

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
  - メモ: 後続フェーズ（現時点は単一フラグで運用し、詳細3観点項目への拡張が必要になった時点で別 Issue 化）。

---

## 4. スタッフ・配属・勤務・FTE・資格・管理薬剤師・法定ポスト（`U-01` 〜 `U-17`）

### U-01. 管理薬剤師の「1店舗1名専任」制約が未検証

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L10,L37): 「管理薬剤師（**1店舗1名専任**・要件未充足は警告アラートのみ）」。
  - [staff.md](staff.md#L43-L45): 他薬局での兼務禁止（同一時点1店舗のみ）を記載（1店舗1名は未記載 → `D-03` 参照）。
- **実装側の事実**:
  - **Backend**: `StaffAppointment.conflicts_with()`（`backend/app/domain/staff/appointments.py:50-56`）は `self.staff_id == other.staff_id and self.store_id != other.store_id and self.period.overlaps(other.period)` のみを競合判定する。`appointment_service.py:138-156,319-321` も対象スタッフ1名の就任履歴しか参照せず、`staff_appointment_repository.py` には `store_id` 単位の検索メソッドがなく、`database.py:225-243` にも店舗単位の排他制約がない。結果として、同一店舗・重複期間に複数名の管理薬剤師や同一スタッフの重複就任を登録できる（`assess_requirements` の事後評価時のみ `len(appointments) > 1` で `409 Conflict`）。
- **論点 / 想定される選択肢**:
  - 登録・訂正時に「同一店舗・重複期間に他の有効な管理薬剤師がいないこと」および「同一スタッフ・同一店舗の期間重複禁止」をブロック検証するよう修正すべき。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #335。管理薬剤師の1店舗1名専任制約（同一店舗・重複期間の複数名就任禁止）を Backend で強制し、staff.md にも明記する。

### U-02. 法定・責任者ポストの汎用構造と管理薬剤師の完全分断

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L30): `就任（法定・責任者ポスト）` は「対象範囲（法人全体または特定店舗）、役割（管理薬剤師・情報セキュリティ責任者［企画管理者］等の将来ポスト拡張可能な汎用構造）、週勤務時間、当該店舗在籍期間、就任期間」を持つ。
- **実装側の事実**:
  - **Backend**: 管理薬剤師は `StaffAppointment` / `staff_appointment_revisions`（`appointments.py`, `database.py:225-243`, `/api/tenant/staff/{staff_id}/appointments`）、情報セキュリティ責任者は `StatutoryPostAssignment` / `tenant_statutory_posts`（`statutory_posts.py`, `database.py:490-535`, `/api/tenant/statutory-posts`）に完全分離。`StatutoryPostType`（`statutory_posts.py:21-25`）は `SECURITY_OFFICER` のみで、週勤務時間・在籍期間・他法人兼務申告フィールドを持たない。
- **論点 / 想定される選択肢**:
  - 管理薬剤師と情報セキュリティ責任者は要件（複数店・履歴・週勤務時間等）が大きく異なるため実装どおり2系統維持して Docs を修正するか、将来的に汎用ポストへ統合するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。管理薬剤師（StaffAppointment）と汎用法定ポスト（StatutoryPostAssignment）の2系統分離を staff.md に反映する。

### U-03. 店舗配属の禁止区分「主所属」が Frontend UI に表示されている

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L27): 店舗配属について「期間が重なる複数店舗への配属を許容し、**主・副の区分は設けない**」。
- **実装側の事実**:
  - **Backend**: `backend/app/domain/staff/relations.py:19,43-46` で `ASSIGNMENT_CATEGORIES = ("regular", "support", "intern", "other")` を定義し、`{"主配属", "副配属", "主", "副"}` をエラーで拒否。
  - **Frontend**: `frontend/src/features/staff/user-detail/UserDetailTwoPane.tsx:103-108,133-136` で `regular` のラベルを `"常勤・主所属"`（選択肢）・`"主所属"`（表示）としている。一方 `frontend/src/features/corporations/CorporationStoreAssignments.tsx:21-25` では `"通常"` としており（かつ `intern` 選択肢欠落）、UI 間でも不統一。
- **論点 / 想定される選択肢**:
  - Frontend の `regular` 表示を「通常」（または「通常配属」など主・副や常勤を連想させない表現）へ統一修正すべき。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #333。UserDetailTwoPane の「常勤・主所属」「主所属」ラベルを「通常配属」へ修正する。

### U-04. 店舗配属の「担当役割（店長・副店長等の社内役職名）」属性

- **区分**: `未実装` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L27) / [tenant-access.md](tenant-access.md#L7): 店舗配属の主な情報として「店舗、**担当役割（「店長」「副店長」等の社内役職名）**、区分（応援等）、期間」を定義し、「店長」「副店長」等の肩書きは職種ではなく店舗配属の担当役割として表現すると規定。
- **実装側の事実**:
  - **Backend / Frontend**: `StaffRelation`（`relations.py:32-40`）、`staff_relation_revisions`（`database.py:189-202`）、`StaffAssignmentRequest`（`routes/staff_relations.py:33-38`）、Frontend いずれにも担当役割／社内役職名フィールドが存在しない。
- **論点 / 想定される選択肢**:
  - 店舗配属に任意の `role_title`（担当役割）カラム・API・UI を追加するか、現時点では不要として保留／削除するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。過去 Issue #308 の「店舗配属の役割項目削除」合意を staff.md / tenant-access.md に反映する。

### U-05. 管理薬剤師任命時の `tenure_from` 固定送信と、届出状態を参照しない常時警告評価

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L41,L46-L47): 「配属期間、実際の勤務時間、管理薬剤師等の就任期間はそれぞれ独立して保持し、混同しない」「管理薬剤師要件は、**施設基準側が渡す店舗・基準日時点の届出状態に従って評価する**」。
- **実装側の事実**:
  - **Frontend**: `UserDetailTwoPane.tsx:487-494,803-823` に `tenure_from` / `tenure_to` の入力欄がなく、`tenure_from: appointValidFrom` をハードコード送信するため、常に「1年以上継続在籍」警告が返る（なお `StaffAppointmentForm.tsx:118-130` には入力欄あり）。
  - **Backend**: `appointment_service.py:220-222,425-427` の登録・一覧取得では届出状態を参照せず無条件に3要件の警告アラートを評価する（`assess_requirements` のみクエリ `notification_status` を受け取るが施設基準との実連携・FE利用なし）。
- **論点 / 想定される選択肢**:
  - `UserDetailTwoPane.tsx` に在籍開始日（`tenure_from`）入力欄を追加し、Backend の届出状態連携（または未連携時の挙動仕様）を整理するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #333 / #343。UserDetailTwoPane に在籍開始日（tenure_from）入力欄を追加し、施設基準未連携時の警告評価挙動を staff.md に補足する。

### U-06. ユーザー詳細 UI の資格ガード案内が「薬剤師」と「保険薬剤師」を混同

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L29,L51): 有効な**保険薬剤師登録**がない場合は `薬歴確定` を許可せず、有効な**薬剤師免許**がない場合は `管理薬剤師` に就任できない。
- **実装側の事実**:
  - **Backend**: `tenant_access/service.py:202`・`medication_history/service.py:105` は `"保険薬剤師"`、`appointment_service.py:117` は `"薬剤師"` を正しく区別して検証。
  - **Frontend**: `UserDetailTwoPane.tsx:301-304,841-843` は `hasPharmacistQualification`（`"薬剤師"` の有無のみ）を `薬歴確定` 向け案内にも流用している（`"薬剤師"` のみ登録すると案内が消え、`"保険薬剤師"` のみだと未取得扱いになる）。
- **論点 / 想定される選択肢**:
  - UI で `hasPharmacistQualification`（管理薬剤師用）と `hasInsurancePharmacistQualification`（薬歴確定用）を明確に分離して判定・表示すべき。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #333。UI の資格ガード判定を「薬剤師（管理薬剤師用）」と「保険薬剤師（薬歴確定用）」に分離する。

### U-07. スタッフ基本情報（`Staff`）テーブルにバイテンポラル・変更履歴がない

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [organization-contracts.md](organization-contracts.md#L35-L36,L48): バイテンポラル管理（有効期間と記録日時の分離）、変更前後・有効期間・変更者・記録日時・根拠の履歴保持。
- **実装側の事実**:
  - **Backend**: `staff` テーブル（`database.py:170-187`）は履歴カラム・履歴テーブルを持たず、`staff_repository.py:102-110` (`save`) が氏名・連絡先・有効フラグを直接 `UPDATE` する。
- **論点 / 想定される選択肢**:
  - 氏名・連絡先等の基本情報変更にも履歴（改訂テーブルまたは監査ログ）を残すか、現行の直接 `UPDATE` を許容して対象範囲を Docs に明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。スタッフ基本情報（氏名・連絡先・有効フラグ）の現行更新方針を staff.md / organization-contracts.md に補足する。

### U-08. 常勤換算（FTE）API のみ法人一般者（`tenant_viewer`）に許可されていない

- **区分**: `矛盾` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L46): 法人一般者は自法人全体の店舗およびスタッフの管理情報を閲覧専用で参照できる。
- **実装側の事実**:
  - **Backend**: `staff.py`, `staff_relations.py`, `staff_qualifications.py`, `staff_appointments.py`, `staff_attendance.py` の参照系はすべて `tenant_viewer` を許可しているが、`routes/staff_fte.py:59` および `fte_service.py:58` のみ `tenant_admin` 限定で `tenant_viewer` を拒否している。
- **論点 / 想定される選択肢**:
  - FTE 算出 API（集計参照）も他の参照系と同様に `tenant_viewer` へ許可を広げるべきか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #339。常勤換算（FTE）API の参照権限を他の参照系と同様に tenant_viewer（法人一般者）へも許可する。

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
  - メモ: 後続フェーズ（4層権限モデルの store_settings_manage との統廃合を別途設計・Issue 化）。

### U-10. ベンダーによる法人スタッフ・資格・情報セキュリティ責任者・法人職種の広範な管理 API/UI

- **区分**: `実装先行` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [staff.md](staff.md#L55): ベンダーの操作は「法人編集の『店舗配属』で配属登録・基準日照会」のみ記載。
  - [tenant-access.md](tenant-access.md#L45,L50): 職種設定・店舗閲覧オプション等は法人管理者の責務として記載（ベンダー操作範囲の明記なし）。
- **実装側の事実**:
  - **Backend / Frontend**: ベンダー向けに、初回法人管理者発行・一般ユーザー作成・法人ユーザー検索（`routes/staff.py:203-276`）、資格照会・登録・訂正（`routes/staff_qualifications.py:48-98`）、情報セキュリティ責任者任免・照会（`routes/statutory_posts.py:44-112`）、法人個別職種 CRUD・既定権限反映・アカウント職種変更（`routes/tenant_access.py:407-512`）、閉店休止店舗閲覧オプション（`routes/tenant_access.py:358-383`）が実装済み。
- **論点 / 想定される選択肢**:
  - ベンダーによる法人サポート／初期セットアップ代行の操作範囲として Docs（`staff.md` / `tenant-access.md`）へ正確に追記するか、一部ベンダー権限を制限するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。過去 Issue #307, #314, #316 の合意どおり、ベンダーによる資格・職種・セキュリティ責任者・閲覧オプション管理を Docs に反映する。

### U-11. スタッフ登録時権限一括付与・`valid_until`・仮PW再設定・停止時セキュリティ責任者終了等

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L25,L27,L35,L56): 基本情報は氏名・連絡先・利用状態のみ、操作は登録・一覧・編集・利用停止のみ（`valid_until`・PW再設定・最後の1名保護は `tenant-access.md` に記載）。
- **実装側の事実**:
  - **Backend / Frontend**: 法人管理者によるスタッフ登録時に `email`, `valid_until`, `admin_role`, `job_title_id`, `managed_store_ids`, `initial_permissions` を一括指定可能（`routes/staff.py:32-108`）。`PATCH /api/tenant/staff/{staff_id}` で `valid_until` 更新可能（`email` は更新不可）。仮パスワード再設定 API/UI（`POST .../reset-password`）。
  - **Backend (利用停止時連動)**: `StaffService.deactivate()`（`staff/service.py:543-616`）はアカウント・ロール・権限・セッション失効に加え、`tenant_statutory_posts`（情報セキュリティ責任者）を当日付で自動終了する（管理薬剤師・所属契約・店舗配属は自動終了しない）。
  - **Backend**: 配属区分 `regular` / `support` / `intern` / `other` の4値固定（`routes/staff_relations.py:37`）、参照系の `tenant_viewer` 許可。
- **論点 / 想定される選択肢**:
  - これら実装仕様を `staff.md` に反映するか（`email` 更新不可や利用停止時の管理薬剤師/配属の扱い含む）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。スタッフ登録時権限一括付与・valid_until・仮PW再設定・利用停止時のセキュリティ責任者自動終了・配属4値を staff.md に反映する。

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
  - メモ: 後続フェーズ（勤務予定/実績・FTE の Frontend 画面実装として別 Issue 化）。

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
  - メモ: 後続フェーズ（所属契約・配属編集/終了/切替/時点照会 UI として別 Issue 化）。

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
  - メモ: 後続フェーズ（管理薬剤師訂正・他法人兼務申告/確認・要件評価 UI として別 Issue 化）。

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
  - メモ: 後続フェーズ（資格選択肢拡張・資格訂正/時点照会 UI として別 Issue 化）。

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
  - メモ: 後続フェーズ（施設基準連携時の FTE 資格フィルタ・staff_id 内訳対応として別 Issue 化）。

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
  - メモ: 後続フェーズ（勤務予定重複検出・実績確認専用操作の拡張として別 Issue 化）。

---

## 5. 認証・ベンダー認証・テナントアクセス・画面導線（`A-01` 〜 `A-15`）

### A-01. ベンダー管理コンソールのユーザー導線3ルートのうち2ルートが消滅／除外

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L105-L108): ベンダー管理コンソールの3ルート（1. 法人一覧→法人詳細→店舗詳細→ユーザー詳細、2. 法人一覧→法人詳細［ユーザータブ］→ユーザー詳細、3. サイドメニュー「法人ユーザー検索」→ユーザー詳細）を定義。
  - [staff.md](staff.md#L55): ベンダーアカウントは法人編集の「店舗配属」から配属登録・基準日照会が可能。
- **実装側の事実**:
  - **Frontend**: `CorporationUsersList.tsx`（ユーザータブ用）および `CorporationStoreAssignments.tsx`（店舗配属用）は実装されているが、`CorporationFormPage.tsx:679-843`（`editTabs`）に未接続（テスト以外から未参照）。
  - **Frontend**: `VendorManagementShell.tsx:38-63` のサイドメニューに「法人ユーザー検索」がなく、`VendorConsoleRoutes.test.tsx:38,91` で「ナビゲーションに法人ユーザー検索を含めない」ことをテストで明示アサートしている。
  - **Backend**: `GET /api/vendor/tenant-users`（`routes/staff.py:259-276`）は Service/Repository 層が横断検索に対応しているにもかかわらず、ルート定義で `corporation_id: Annotated[str, Query(min_length=1)]` と必須化しており横断検索不可。結果、店舗未配属の本部ユーザーはベンダーUIから到達不能。
- **論点 / 想定される選択肢**:
  - Docs どおり「法人詳細のユーザータブ／店舗配属タブ」と「法人ユーザー横断検索」を接続・復活させるか、現行の店舗起点のみにして Docs を修正するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。過去 Issue #306（横断検索廃止）・#314（法人タブ削除）・#316（店舗詳細タブ集約）の合意を tenant-access.md / staff.md に反映する。

### A-02. `RoleAssignment` の「1ユーザー1所属」不変条件が DB 制約で強制されていない

- **区分**: `矛盾` ｜ **重要度**: 高
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L11): 「ユーザーの所属 `affiliation` と異なるスコープへの権限・ロール付与はドメイン層および DB 制約で禁止する。」
- **実装側の事実**:
  - **Backend**: ドメイン層（`domain/auth/entities.py:261-265`）は検証しているが、`auth_role_assignments` テーブル（`database.py:282-304`, `migrations/versions/0005_unified_auth_and_roles.py:51-72`）の FK は `user_id -> auth_users.id` のみで、`(user_id, scope_type, tenant_id)` と `auth_users(id, affiliation_type, tenant_id)` を照合する複合 FK がない（他テーブルの `staff`, `tenant_store_admins` 等には複合 FK あり）。
- **論点 / 想定される選択肢**:
  - マイグレーションを追加して `auth_users(id, affiliation_type, tenant_id)` への複合 FK 制約を DB レベルで強制すべきか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #341。auth_role_assignments に auth_users(id, affiliation_type, tenant_id) との一致を強制する複合 FK 制約を追加する。

### A-03. ベンダーによる一般法人ユーザー発行時に「職種・個人操作権限」を設定不可（明示拒否）

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L21): 「有効なベンダーアカウントまたは法人管理者は、初回法人管理者の発行後に、存続中の法人へスタッフとアカウントを同時に登録できる。発行時は管理者が任意指定した `login_id` と職種・確認後の個人操作権限を設定し、発行者を記録する。」
- **実装側の事実**:
  - **Backend / Frontend**: `POST /api/vendor/corporations/{corporation_id}/staff`（`routes/staff.py:99-101,211-230`）の `VendorStaffRegistrationRequest` には職種・権限フィールドがなく、`StaffService.register_vendor_staff()`（`staff/service.py:223-235`）はこれらが指定されると `ApplicationValidationError("ベンダーからは法人一般ユーザーのみ発行できます。")` で拒否する。`CorporationUserRegistration.tsx:77-84` も同様。
- **論点 / 想定される選択肢**:
  - ベンダーからの発行は意図的に権限なしユーザー作成に限定している（詳細設定は詳細画面で行う）ため Docs を実態に合わせるか、発行時設定を許可するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。過去 Issue #240 以降の設計どおり、ベンダーからの一般法人ユーザー発行は権限なし限定（詳細画面で個別付与）として vendor-auth.md を修正する。

### A-04. ユーザー詳細 2ペイン画面の項目欠落・`null` ハードコード

- **区分**: `矛盾` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L112-L115): 「ユーザー詳細 2ペイン画面構成（ベンダー・法人・店舗管理共通）」の上部サマリに「ユーザー基本情報・`login_id`・雇用区分・法人権限・セキュリティ責任者・資格サマリ・アカウント有効期限・PW再設定/停止操作」を表示。
- **実装側の事実**:
  - **Frontend**: `UserDetailTwoPane.tsx:1193-1235` の上部サマリに「雇用区分」がない。
  - **Frontend / Backend**: `TenantUserDetailContainer.tsx:228,230` で `email={null}`・`validUntil={null}` を固定渡ししている（`GET /api/tenant/access/accounts/{user_id}` の `TenantAccountAccessView` がこれらを返していない）。
  - **Frontend**: `VendorTenantUserDetailContainer.tsx:194` で `corporationRole={null}` を固定渡ししており、ベンダー画面では常に「法人権限なし」表示。また `mode="vendor"` では PW再設定・利用停止・法人権限変更・店舗管理者付与/剥奪・店舗権限編集・履歴が未接続/非表示（`UserDetailTwoPane.tsx:763-767,775,789,982,1208`）。
- **論点 / 想定される選択肢**:
  - 上部サマリの `email` / `valid_until` / `corporationRole` / 雇用区分のデータ連携を修正し、ベンダーモードで許容する操作範囲を確定する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #333 / #343。email・valid_until・corporationRole の null ハードコードを解消し、雇用区分等やベンダーモード操作範囲の現行仕様を tenant-access.md に反映する。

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

### A-06. 法人一般者（閲覧専用）に対して薬歴設定閲覧不可・業務画面切替リンク常時表示

- **区分**: `矛盾` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L46,L54): 法人一般者は自法人全体の店舗およびスタッフの管理情報を閲覧専用で参照でき、薬歴業務権限を持つ店舗があればヘッダー等から業務画面へ切替可能。
- **実装側の事実**:
  - **Backend**: `medication_history/service.py:306-322` (`get_settings`) は `tenant_viewer` による法人設定・店舗設定の GET を許可している。
  - **Frontend**: `TenantHomeContainer.tsx:115` は `is_corporation_admin` のときのみ `CareSettingsPanel` を描画し、`TenantManageStoreDetailContainer.tsx:171-175` も `isViewer` には設定内容を表示せず Alert のみ表示。一方 `TenantManagementShell.tsx:96-99` は `corporation_viewer` でも薬歴業務権限の有無を問わず「業務画面へ切替」リンクを常時表示する。
- **論点 / 想定される選択肢**:
  - 法人一般者にも設定の閲覧専用表示を開放し、「業務画面へ切替」リンクは利用可能店舗が1件以上のときのみ表示するよう修正すべき。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[x] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #339。法人一般者へ薬歴設定の閲覧専用表示を開放し、業務画面切替リンクは利用可能店舗1件以上のときのみ表示する。

### A-07. 業務シェルヘッダーに「個人設定」導線がなく、ページ下部 `<details>` に配置

- **区分**: `矛盾` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L104): 業務シェルのスリムヘッダーに「現在店舗・店舗切替・**個人設定**・管理画面切替［該当者のみ］・ログアウト」を配置。
- **実装側の事実**:
  - **Frontend**: `TenantWorkShell.tsx:37-55` のヘッダーアクションは「店舗一覧へ」「管理画面へ切替」「ログアウト」のみで「個人設定」がない。`CarePersonalSettingsPanel` は `TenantHomeContainer.tsx:127,184` と `TenantStoreDetailContainer.tsx:159` のページ末尾 `<details>` として配置。
- **論点 / 想定される選択肢**:
  - ヘッダーへ個人設定モーダル／リンクを移すか、現行のインライン配置に合わせて Docs を修正するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。個人設定の現行インライン配置に合わせて tenant-access.md の記述を調整する。

### A-08. CLI 初期ベンダー管理者発行では `must_change_password = False`

- **区分**: `矛盾` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L34): 「初期発行および管理者によるパスワード再設定時は `must_change_password = true` とし、初回ログイン時のパスワード変更を必須とする」（CLI 発行の例外記載なし）。
- **実装側の事実**:
  - **Backend**: `domain/auth/entities.py:92-112` (`User.create_bootstrap_vendor_admin`) は `must_change_password=False` で作成される（Web 発行のベンダー社員・法人スタッフは `True`）。
- **論点 / 想定される選択肢**:
  - CLI による初期発行は本人がコンソールで設定するため `False` を許容する例外として Docs に明記するか、CLI 発行でも `True` に統一するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。CLI 初回ベンダー管理者発行ではコンソール設定のため must_change_password=False となる例外を vendor-auth.md に明記する。

### A-09. ベンダー管理のグローバル「デフォルト職種・既定権限テンプレート」CRUD

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L11,L35) / [corporate.md](corporate.md#L58): 「法人作成時に全法人共通の標準操作権限・初期職種テンプレートを自動適用」とあるのみで、ベンダー管理マスタ機能の記述なし。
- **実装側の事実**:
  - **Backend / Frontend**: `vendor_default_job_titles` テーブル（`database.py:334-348`）、API `GET/POST/PATCH/DELETE /api/vendor/default-job-titles`（`routes/tenant_access.py:515-582`）、画面 `/vendor/default-job-titles`（`VendorDefaultJobTitlesContainer.tsx`）が実装済み。法人作成時は `vendor_default_job_titles` を優先適用し、空のときのみコード内 `INITIAL_JOB_TITLE_TEMPLATES` を使用（`tenant_access/service.py:779-818`）。なお `service.py:2201-2210` に未使用の `_require_vendor_actor` 関数（型不一致あり）が残存。
- **論点 / 想定される選択肢**:
  - ベンダー管理機能として Docs（`tenant-access.md` / `corporate.md`）へ追記する（未使用メソッド整理含む）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。過去 Issue #320 のグローバルデフォルト職種・既定権限管理（/vendor/default-job-titles）を tenant-access.md / corporate.md に追記する。

### A-10. `token_version` による即時失効と自己保護・連動失効ルール

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L28,L37): `User` 属性に `token_version` 記載なし、JWT クレームに `ver` 記載なし。自己操作制限や下位権限連動失効の詳細記載なし。
- **実装側の事実**:
  - **Backend**: `User.token_version` と JWT `ver` クレームによりパスワード変更・再設定時に既存アクセストークンを即座に無効化（`entities.py:56,204,211`, `jwt_codec.py:87,178,232`, `auth/commands.py:666-670`）。また、自己利用停止・自己過去期限設定・自己PW再設定の禁止（`staff/service.py:483-487,539-540,632-635`）、および店舗管理者取消時の `store_settings_manage` 失効・法人一般者変更時の全店舗管理者/設定権限失効・スタッフ停止時の全ロール/権限/セッション/情報セキュリティ責任者失効（`tenant_access/service.py:1450-1459,1604-1640`, `staff/service.py:576-616`）を実装。
- **論点 / 想定される選択肢**:
  - セキュリティ・権限整合性の確定仕様として `vendor-auth.md` / `tenant-access.md` へ明記するか。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。token_version（JWT ver クレーム）・自己操作保護・上位権限変更時の下位権限連動失効を vendor-auth.md / tenant-access.md に追記する。

### A-11. 具体的な識別子・API/画面パス体系・環境変数・マルチタブ協調リフレッシュ等

- **区分**: `実装先行` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [vendor-auth.md](vendor-auth.md#L5,L7-L8,L19-L20,L39) / [tenant-access.md](tenant-access.md): 法人側ロール識別子・操作権限識別子・画面/API パス体系・環境変数名・`tenant_id` 直接ログイン・タブ間リフレッシュ制御は未記載。
- **実装側の事実**:
  - **Backend**: `RoleName`（`vendor_admin`, `vendor_member`, `tenant_admin`, `tenant_viewer`）、`AdminTier`（`corporation_admin`, `corporation_viewer`, `store_admin`, `store_user`）、`TenantOperation`（`medication_history_read`, `medication_history_write`, `medication_history_confirm`, `store_settings_manage`, `personal_settings_manage`）、個人設定 `history_order`（`newest_first` / `oldest_first`）。ログイン時の `tenant_id` 直接指定サポート（`dto/auth.py:18`）、`dummy_verify()` タイミング攻撃対策、環境変数 `AUTH_COOKIE_SECURE` / `CLIENT_CERT_AUTH_ENABLED` / `CLIENT_CERT_TENANT_HEADER`（`config.py:27-29,78-80`）。
  - **Frontend**: `navigator.locks` (`auth-refresh-lock`) と `localStorage` (`auth_last_refresh_at`) によるマルチタブ協調リフレッシュ（`features/auth/api.ts:20-99`）、`/tenant/*`・`/vendor/*`・`/change-password` のルート構成。
- **論点 / 想定される選択肢**:
  - 実装確定済みの識別子や設定値を Docs に整理・反映するか（または別紙リファレンス化）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。ロール/操作識別子・環境変数・マルチタブ協調リフレッシュ等を Docs に補足する。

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
  - メモ: 後続フェーズ（医療情報安全管理ガイドライン第7.0版関連の包括監査・不審アクセス検知・保守 AssumeRole・教育/監査記録として別 Issue 群へ分割）。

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
  - メモ: 後続フェーズ（ベンダー社員の無効化・PW再設定・ロール変更・valid_until UI として別 Issue 化）。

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
  - メモ: 後続フェーズ（法人ユーザー発行・PW再設定フォームへのパスワード自動生成ボタン追加として別 Issue 化）。

---

## 6. ドキュメント間の不整合（`D-01` 〜 `D-10`）

### D-01. `01-organization/README.md` に `vendor-auth.md` が未掲載

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [README.md](README.md#L22-L32): 9文書（`organization.md` 〜 `diagram.html`）のみ列挙され、`vendor-auth.md` へのリンク・説明が欠落。
  - [tenant-access.md](tenant-access.md#L6): `[共通認証・ロール管理](vendor-auth.md)` を参照しており、[vendor-auth.md](vendor-auth.md) が実在する。
- **実装側の事実**:
  - `backend/app/domain/auth/*`, `frontend/src/features/auth/*` として独立した共通認証基盤が実装済み。
- **論点 / 想定される選択肢**:
  - `README.md` の「文書と責務」一覧に `vendor-auth.md` を追記する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。README.md の「文書と責務」一覧に vendor-auth.md を追加する。

### D-02. `diagram.html`・`README.md`・`organization-contracts.md` に旧モデル記述が残存

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [diagram.html](diagram.html#L466): 「**二要素認証原則実装**（8文字以上 / なし時13文字以上）」と記載。一方 [tenant-access.md](tenant-access.md#L64) では「二要素認証は将来の対応項目とし、現段階のアプリ実装対象から外す」と明記。
  - [README.md](README.md#L17,L20,L29) / [organization-contracts.md](organization-contracts.md#L19,L30,L45) / [diagram.html](diagram.html#L212,L355,L373,L391,L465): 旧来の「RBAC（Role＋Permission束）認可」「アカウント正本＝`tenant_access`（`auth` コンテキスト欠落）」「勤務の外部取込可」「法人側での NSIPS 設定・薬歴必須条件直接保持」等の旧表現が残存（`tenant-access.md` / `vendor-auth.md` では業務ロール廃止・4層権限モデル＋直接操作権限・共通 `auth` コンテキストに変更済み）。
- **実装側の事実**:
  - 実装は `auth` コンテキスト＋4層権限モデル（2FA 未実装・13文字以上パスワード）に準拠。
- **論点 / 想定される選択肢**:
  - `README.md`・`organization-contracts.md`・`diagram.html` の旧記述を現行モデル（`tenant-access.md` / `vendor-auth.md`）へ同期更新する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。diagram.html の「二要素認証原則実装」誤記および README.md / organization-contracts.md の旧モデル表現を現行仕様へ同期する。

### D-03. 管理薬剤師の「1店舗1名」制約が `tenant-access.md` にはあるが正本 `staff.md` に未記載

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L10,L37): 「管理薬剤師（**1店舗1名専任**・要件未充足は警告アラートのみ）」。
  - [staff.md](staff.md#L43-L45): 「管理薬剤師は他の薬局で管理薬剤師を兼務できない（同一時点において1店舗のみ）」と1人1店舗のみ記載され、1店舗1名制約が未記載。
- **実装側の事実**:
  - `U-01` のとおり、実装は `staff.md` 側の「同一スタッフの別店舗兼務」のみ検証し、1店舗1名は未検証。
- **論点 / 想定される選択肢**:
  - `staff.md` にも「同一時点・同一店舗に1名専任」を明記し、実装も修正するか（`U-01` と連動）。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #335。U-01 と合わせて staff.md に「同一時点において1店舗1名専任」を明記する。

### D-04. ベンダー画面のスタッフ管理導線の食い違い（`staff.md` vs `tenant-access.md`）

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [staff.md](staff.md#L55): 「法人編集の『店舗配属』で対象法人のスタッフを選び、現在その法人に所属する店舗に配属できる」。
  - [tenant-access.md](tenant-access.md#L105-L108,L112-L115): ベンダー管理コンソールの3ルート（店舗詳細／法人詳細ユーザータブ／法人ユーザー検索 → ユーザー詳細2ペイン）を定義。
- **実装側の事実**:
  - `A-01` のとおり、実装は「店舗詳細 → ユーザー詳細2ペイン」のみ実稼働し、法人編集の「店舗配属」「ユーザータブ」および「法人ユーザー検索」は未接続・除外されている。
- **論点 / 想定される選択肢**:
  - `A-01` の判断と合わせて、`staff.md` と `tenant-access.md` の画面導線記述を統一する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。A-01 と合わせて staff.md / tenant-access.md のベンダー管理画面導線を「店舗詳細起点」に統一する。

### D-05. 法定掲示項目の「選定療養」が `facility-compliance.md` と実装にはあるが `store.md` に欠落

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 中
- **Docs 側の記述**:
  - [store.md](store.md#L45): 掲示確認項目リストに「オンライン資格確認体制・保険外併用療養費」とあり「選定療養」が欠落。
  - [facility-compliance.md](facility-compliance.md#L51): 「オンライン資格確認体制、**選定療養**・保険外併用療養費等」と記載。
- **実装側の事実**:
  - `PostingTopic`（`backend/app/domain/store/value_objects.py:338-348`）および `StoreOperationForms.tsx:21-31` に `selected_medical_care`（選定療養）が含まれている。
- **論点 / 想定される選択肢**:
  - `store.md:45` に「選定療養」を追記する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。store.md の法定掲示項目リストに「選定療養」を追記する。

### D-06. 「企画管理者」の指す対象のブレ（`staff.md` / `tenant-access.md`）

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [staff.md](staff.md#L30,L48-L50) / [tenant-access.md](tenant-access.md#L10,L37): 「**情報セキュリティ責任者（企画管理者）**」（法人全体で最大1名、法人管理者以外からも指定可）。
  - [tenant-access.md](tenant-access.md#L68): 「**管理薬剤師（企画管理者）**が設定した対象・周期に基づき、適切な閾値でスクリーニングしたログを定期レビューする」。
- **実装側の事実**:
  - `StatutoryPostType.SECURITY_OFFICER`（`statutory_posts.py:24`）は管理薬剤師（`StaffAppointment`）とは独立した法人単位ポスト。
- **論点 / 想定される選択肢**:
  - `tenant-access.md:68` の記述を「情報セキュリティ責任者（企画管理者）」等へ統一修正する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。tenant-access.md:68 の「管理薬剤師（企画管理者）」を「情報セキュリティ責任者（企画管理者）」に統一する。

### D-07. `corporate.md` 内の `corporation_key` 対象範囲ゆれ

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [corporate.md](corporate.md#L32): `Corporation` の保持情報表に一律 `corporation_key` を記載。
  - [corporate.md](corporate.md#L58): 「また、**システム利用対象となる法人には**、ベンダー任意指定の法人Keyを設定する」と限定表記。
- **実装側の事実**:
  - `C-04` のとおり、DB 上は全法人（`not_started` 含む）で `NOT NULL` 必須。
- **論点 / 想定される選択肢**:
  - `C-04` の判断に合わせて `corporate.md` の表現を統一する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[x] Docsを実装に合わせる` / `[ ] 両方修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。corporate.md の corporation_key 記述を「全法人必須（API省略時自動導出・UI必須）」に統一する。

### D-08. `tenant-access.md` 内の初期職種テンプレート内訳記載漏れ

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [tenant-access.md](tenant-access.md#L11,L35): 初期職種として「薬剤師・事務・栄養士・調剤アシスタント等」の4職種を記載。
  - [tenant-access.md](tenant-access.md#L50): 既定権限の内訳として薬剤師・事務の2職種のみ記載。
- **実装側の事実**:
  - `INITIAL_JOB_TITLE_TEMPLATES`（`backend/app/domain/tenant_access/value_objects.py:112-142`）では4職種すべてに既定権限を定義（`dietitian`: `medication_history_read`, `personal_settings_manage`、`dispensing_assistant`: `medication_history_read`）。
- **論点 / 想定される選択肢**:
  - `tenant-access.md:50` に栄養士・調剤アシスタントの既定権限を追記する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #343。tenant-access.md:50 に栄養士・調剤アシスタントの既定権限内訳を追記する。

### D-09. `organization-contracts.md` のスタッフ正本一覧に法定ポストが欠落

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 低
- **Docs 側の記述**:
  - [organization-contracts.md](organization-contracts.md#L27): スタッフ (`staff`) 領域の正本として「人物・所属契約・店舗配属・資格・勤務・管理薬剤師就任」のみ列挙（情報セキュリティ責任者等の法定ポストの記載なし）。
  - [staff.md](staff.md#L30,L48-L50): スタッフ領域として情報セキュリティ責任者を含む「就任（法定・責任者ポスト）」を定義。
- **実装側の事実**:
  - `statutory_posts.py` / `statutory_post_service.py` として `staff` 領域に実装済み。
- **論点 / 想定される選択肢**:
  - `organization-contracts.md:27` に法定・責任者ポスト（情報セキュリティ責任者等）を追記する。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。organization-contracts.md:27 のスタッフ正本一覧に「情報セキュリティ責任者等の法定・責任者ポスト」を追記する。

### D-10. 屋号モデルおよび「開設者関係」旧表現の不統一

- **区分**: `ドキュメント間不整合` ｜ **重要度**: 低
- **Docs 側の記述**:
  - **屋号モデル**: [store.md](store.md#L42-L43) は `Brand` と `StoreBrandAssignment` を分離定義。一方 [cross-cutting-issues.md](cross-cutting-issues.md#L11) は「屋号・ブランド (`Brand`)：法人と1対1にせず、店舗への適用期間を持つ」と記述。
  - **開設者関係**: [store.md](store.md#L13,L100) と [organization-contracts.md](organization-contracts.md#L12-L13,L26) は店舗が `corporation_id` を直接参照し「所属法人の変更履歴」で管理するとしているが、[cross-cutting-issues.md](cross-cutting-issues.md#L48,L50-L51) と [README.md](README.md#L26) には「開設者関係を登録」「開設者関係を切替」という表現が残存。
- **実装側の事実**:
  - 屋号は `corporation_store_brands` + `store_brand_assignments` + `store_brand_catalog_links`（`database.py:666-713`）、開設者履歴は `store_events` からの投影（`domain/store/history.py:116-146`）。
- **論点 / 想定される選択肢**:
  - `cross-cutting-issues.md`・`README.md` の表現を `store.md`・`organization-contracts.md` へ揃える。
- **▶ 判断・修正方針（記入欄）**:
  - 方針: `[ ] 実装をDocsに合わせる` / `[ ] Docsを実装に合わせる` / `[x] Docs側を修正` / `[ ] 別Issue化・保留` / `[ ] 対応不要`
  - メモ: 対応: #338。cross-cutting-issues.md / README.md の屋号表現・旧「開設者関係」表現を store.md / organization-contracts.md へ揃える。
