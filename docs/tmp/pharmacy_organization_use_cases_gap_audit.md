# 調剤薬局ドメイン（組織・基盤）ユースケース不足監査・整備バックログ（`f6d23176` 基準）

本ドキュメントは、最新リポジトリ（`pharmacy-domain` / `f6d23176`）の `docs/pharmacy/01-organization/` および `backend/app/presentation/routes/` を全件突合し、**既存ユースケース（19件）の軽微なズレ**、**バックエンド実装済みだがユースケース文書が未作成の作業（26件）**、**未実装・実務拡張として追加すべき作業（17件）** を一元整理した監査レポート兼整備バックログである。

## 全体サマリ

| カテゴリ | 法人（`01-corporation`） | 店舗（`02-store`） | スタッフ・認証（`03-staff`） | 合計 |
| --- | ---: | ---: | ---: | ---: |
| 既存ユースケース文書 | 4 | 10 | 5 | 19 |
| 実装済み・未文書化（最優先） | 9 | 8 | 9 | 26 |
| 未実装・実務拡張（次段階） | 6 | 6 | 5 | 17 |
| 合計（整備後の想定総数） | 19 | 24 | 19 | 62 |

## 1. 既存ユースケース（19件）の棚卸しと軽微な修正ポイント

今回の更新で `organization-contracts.md`（行政手続き4分類・3種の電子証明書・4種の実績・半開/閉区間ルール）および `02-store/register-and-update-facility-license.md` が追加された。既存19件のうち、直近で解消すべき軽微なズレは以下の3点である。

| 対象ファイル | 検出されたズレ・不足 | 修正方針 |
| --- | --- | --- |
| `02-store/register-and-update-facility-license.md` | AC-01〜03 は記載済みだが、他の安定版ユースケースにある `### AC–TC 対応` セクションが未記載 | 既存テスト `backend/tests/integration/test_facility_licenses_api.py` との対応表を追記し、`status: stable` 昇格の前提を整える |
| `02-store/view-closed-store.md`（および `02-store/index.md`） | 説明文に「テナント利用者」が残存している | 統一ルールに沿って、システム認可区分（法人管理者・法人一般者・店舗管理者・店舗一般者）または「閲覧権限のあるアカウント」へ揃える |
| `03-staff/change-managing-pharmacist.md` | 「前任者から後任者への交代」のみを扱い、開局時・空席時の **初回就任** や、実装済みの **他法人兼務申告確認・要件評価（`/assessment`）** が対象外 | 初回就任を同文書へ統合するか、別ユースケース（管理薬剤師の初回就任・要件評価・兼務申告確認）として切り出す |

## 2. バックエンド実装済み・ユースケース未文書化の一覧（計26件・最優先）

バックエンドのアプリケーション層およびAPIルートがすでに実装済みであり、既存テストと紐づけて `docs/pharmacy/01-organization/use-cases/` へ即座に文書化できる作業単位である。

### 2.1 法人（`01-corporation`：9件）

| ID | ユースケース（作業単位） | 主アクター | 実装済みAPI / モジュール | 推奨ファイル名案 |
| --- | --- | --- | --- | --- |
| CORP-M01 | 法人の基本情報を変更・過去履歴訂正する | ベンダースタッフ | `PATCH /api/corporations/{id}` 等 | `update-corporation.md` |
| CORP-M02 | 法人の利用停止・解散・吸収合併を登録する | ベンダー管理者 | `corporations.py` 状態遷移API | `change-corporation-status.md` |
| CORP-M03 | 法人間の関係を変更（訂正）・終了する | ベンダー管理者 | `PATCH /api/corporate-relations/{id}`, `POST .../end` | `update-and-end-corporate-relation.md` |
| CORP-M04 | 法人の屋号（`Brand`）を登録・管理する | ベンダースタッフ / 法人管理者 | `POST /api/corporations/{id}/store-brands` | `register-store-brand.md` |
| CORP-M05 | デフォルト職種・法人職種と既定操作権限を設定する | ベンダースタッフ / 法人管理者 | `vendor_default_job_titles` / `POST, PATCH /api/tenant/job-titles` | `manage-job-titles.md` |
| CORP-M06 | 法人既定の薬歴設定・独自イベント種別を管理する | 法人管理者 | `PUT /api/medication-history/settings/corporation`, `POST .../event-types` | `manage-corporation-care-settings.md` |
| CORP-M07 | 情報セキュリティ責任者等の法定・責任者ポストの就任・交代・退任を登録する | 法人管理者 / ベンダースタッフ | `PUT, DELETE /api/statutory-posts/{post_type}` | `manage-statutory-posts.md` |
| CORP-M08 | 権限監査ログを照会・確認する | 法人管理者 / 法人一般者 | `GET /api/tenant/audit-logs` | `view-permission-audit-logs.md` |
| CORP-M09 | ベンダー社員アカウントを発行・権限管理する | ベンダー管理者 | `POST, PATCH /api/vendor/users` | `manage-vendor-users.md` |

### 2.2 店舗（`02-store`：8件）

| ID | ユースケース（作業単位） | 主アクター | 実装済みAPI / モジュール | 推奨ファイル名案 |
| --- | --- | --- | --- | --- |
| STORE-M01 | 開設準備中の店舗を準備中止にする | ベンダースタッフ | `PATCH /api/stores/{id}/business-status` | `cancel-store-preparation.md` |
| STORE-M02 | 過去店舗（営業中・閉店済み）を初期取込する | ベンダースタッフ | `POST /api/stores`（初期状態指定） | `import-legacy-store.md` |
| STORE-M03 | 店舗名を変更する（屋号切替とは別） | ベンダースタッフ | `PATCH /api/stores/{id}` | `rename-store.md` |
| STORE-M04 | 店舗のシステム入力状態（`enabled` / `read_only`）を切り替える | ベンダースタッフ | `stores.py` 入力状態変更API | `change-store-system-input-status.md` |
| STORE-M05 | 連絡先・営業時間・祝日例外・臨時休業・休日輪番・掲示/Web掲載を設定する | ベンダースタッフ / 法人管理者 / 店舗管理者（`store_settings_manage`） | `store_operations.py` 一式 | `manage-store-operations.md` |
| STORE-M06 | 保険薬局指定を保留登録し、保険薬局施設電子証明書の確認後に適用切替する | ベンダースタッフ | `insurance_designations.py` 一式 | `manage-insurance-designation.md` |
| STORE-M07 | 店舗ごとの薬歴・NSIPS変更時挙動を上書き設定する | 法人管理者 / 店舗管理者（`store_settings_manage`） | `PUT /api/medication-history/settings/stores/{store_id}` | `manage-store-care-settings.md` |
| STORE-M08 | 閉店・休止店舗の閲覧契約オプションを切り替える | ベンダー管理者 | `closed_view_options` 関連設定 | `toggle-closed-store-view-option.md` |

### 2.3 スタッフ・認証（`03-staff`：9件）

| ID | ユースケース（作業単位） | 主アクター | 実装済みAPI / モジュール | 推奨ファイル名案 |
| --- | --- | --- | --- | --- |
| STAFF-M01 | スタッフ基本情報・アカウント利用終了日（`valid_until`）を変更する | 法人管理者 / ベンダースタッフ | `PATCH /api/staff/{id}` | `update-staff-profile.md` |
| STAFF-M02 | スタッフの法人所属（所属契約）を登録・変更・終了・取消する | 法人管理者 / ベンダースタッフ | `staff_relations.py`（所属契約） | `manage-staff-employment.md` |
| STAFF-M03 | スタッフの店舗配属を変更・終了・取消する | 法人管理者 / ベンダースタッフ | `POST /api/staff/{id}/relations/{id}/change, end, cancel` | `update-and-end-store-assignment.md` |
| STAFF-M04 | スタッフの資格・免許（薬剤師・保険薬剤師等）を登録・更新する | 法人管理者 / ベンダースタッフ | `POST, PUT /api/staff/{id}/qualifications` | `manage-staff-qualifications.md` |
| STAFF-M05 | 管理薬剤師の初回就任・要件評価・他法人兼務申告確認を行う | 法人管理者 | `staff_appointments.py`（`/assessment` 含む） | `appoint-and-assess-managing-pharmacist.md` |
| STAFF-M06 | アカウントの管理区分と利用可能店舗・直接操作権限を付与・取消する | 法人管理者 / 店舗管理者（管理対象店舗内のみ） | `tenant_access.py`（`/accounts/{user_id}` 配下） | `manage-account-permissions.md` |
| STAFF-M07 | 勤務予定（シフト）・勤務実績を登録・確認（単体/一括）・訂正する | 法人管理者 / 店舗管理者 | `staff_attendance.py` 一式 | `manage-staff-attendance.md` |
| STAFF-M08 | 店舗別・目的別の常勤換算を集計・算出する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | `POST /api/staff/fte` | `calculate-store-fte.md` |
| STAFF-M09 | アカウント本人がログイン・初回PW変更・店舗切替・個人設定変更・ログアウトを行う | アカウント本人 | `auth.py` / `PUT /api/medication-history/settings/personal` | `authenticate-and-manage-personal-settings.md` |

## 3. 未実装・実務拡張として追加すべきユースケース（計17件・次段階）

`doc-impl-gap-review.md` の未解決項目および日本の調剤薬局・レセコン・電子薬歴の実務・法制度（令和8年度調剤報酬改定、医療情報システム安全管理GL第7.0版、電子処方箋、法定5年保存改正など）から見て、モデル拡張とあわせて整備すべき作業単位である。

### 3.1 法人・基盤（6件）

| ID | ユースケース（作業単位） | 主アクター | 根拠・関連ギャップ | ポイント |
| --- | --- | --- | --- | --- |
| CORP-E01 | 報酬算定上の同一グループ判定（`GroupAssessment`）を確定・更新する | 法人管理者 / ベンダースタッフ | `doc-impl-gap-review.md` `X-04` | 法人間関係をもとに制度版・基準日・対象期間ごとの同一グループを判定し、算定領域へ渡す |
| CORP-E02 | 事業譲渡・吸収合併に伴うデータ承継（`DataSuccession`）を実行する | ベンダー管理者 / 法人管理者 | `doc-impl-gap-review.md` `X-05` | 承継範囲・患者同意・共同利用方針・店舗ID継続判断を記録し、譲渡前の調剤・請求実績への遡及修正を防止 |
| CORP-E03 | 保守代行（`AssumeRole`）セッションを開始・終了し、不審アクセスを定期レビューする | 保守代行者 / 法人管理者（業務主体：情報セキュリティ責任者） | `doc-impl-gap-review.md` `A-12` | 医療情報安全管理GL第7.0版対応。作業理由・短期期限付き代行と、時間外・大量閲覧・退職者IDの検知ビュー |
| CORP-E04 | 端末クライアント証明書を発行・更新・失効する | ベンダースタッフ / 法人管理者 | 本番認証運用（`vendor-auth.md`） | 薬局端末の本番ログイン認証（`CLIENT_CERT_AUTH`）用証明書の配布・入替・紛失時失効 |
| CORP-E05 | 薬価・調剤報酬・地方公費マスタを配信・適用確認する | ベンダースタッフ | レセコン実務 | 薬価改定・調剤報酬改定・自治体別地方公費マスタの全店舗配信と適用確認 |
| CORP-E06 | 解約・廃業時の法定保存データを出力・保管設定する | ベンダー管理者 / 法人管理者 | 薬剤師法・薬担規則改正（2027年5月20日施行で3年→5年へ延長） | 解約・廃業後の法定保存期間に対応した調剤録・薬歴・処方箋データのエクスポート・保管契約管理 |

### 3.2 店舗（6件）

| ID | ユースケース（作業単位） | 主アクター | 根拠・関連ギャップ | ポイント |
| --- | --- | --- | --- | --- |
| STORE-E01 | 施設基準の適合性評価・行政届出・受理確認を管理する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | `facility-compliance.md`（現在 `draft`） | 調剤基本料・各種加算の適合評価、施設基準用外部実績サマリー入力、厚生局への新規・変更・辞退届出と受理確認 |
| STORE-E02 | 公費負担医療・労災・介護保険の指定を登録・更新する | ベンダースタッフ / 法人管理者（業務主体：管理薬剤師） | 公費負担医療法・労災・介護保険法 | 生活保護・自立支援（精神/更生/育成）・難病・結核・労災・居宅療養管理指導の指定番号・適用期間・承継管理 |
| STORE-E03 | 薬局認定（地域連携薬局等）の認定を登録・年次更新する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | 改正薬機法・薬局認定制度 | 地域連携薬局・専門医療機関連携薬局・健康増進支援薬局（健康サポート薬局）の認定と1年更新（満了50日前申請等） |
| STORE-E04 | オンライン資格確認・電子処方箋管理サービスの接続を設定・疎通確認する | ベンダースタッフ（業務主体：管理薬剤師） | 厚労省 電子処方箋導入手引き | 保険薬局施設電子証明書の疎通、顔認証付きカードリーダー、医薬品コード・単位設定の開局前確認 |
| STORE-E05 | レセコン・調剤監査・分包機等とのNSIPS連携・端末構成を設定する | ベンダースタッフ | 調剤システム導入実務 | 店舗別端末台数・ネットワーク・NSIPS共有仕様による機器連携の構築・切替 |
| STORE-E06 | 定期行政報告（G-MIS・麻薬年間届・7月定例報告）と医療安全管理体制を点検・提出管理する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | 薬機法・麻薬取締法・健康保険法 | 薬局機能情報提供制度（G-MIS/機関コード）、麻薬年間届（10〜11月）、7月定例報告の提出控え、安全管理指針・手順書点検 |

### 3.3 スタッフ（5件）

| ID | ユースケース（作業単位） | 主アクター | 根拠・関連ギャップ | ポイント |
| --- | --- | --- | --- | --- |
| STAFF-E01 | 保険薬剤師の入職・退職・異動に伴う行政届出を追跡する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | 健康保険法（保険薬局届出事項変更届） | 常勤・非常勤問わず必須の厚生局異動届および管理薬剤師変更届（保健所・厚生局・生保・自立支援等）の提出・受理管理 |
| STAFF-E02 | 薬剤師のHPKI電子証明書を紐づけ・更新・失効管理する | ベンダースタッフ / 法人管理者（業務主体：保険薬剤師・管理薬剤師） | 電子処方箋運用 | 調剤済署名に必須なHPKIカード（ローカル署名）またはセカンド電子証明書（リモート署名）の認証局・有効期限・端末設定管理 |
| STAFF-E03 | かかりつけ薬剤師の要件を判定・行政届出管理する | 法人管理者 / 店舗管理者（業務主体：管理薬剤師） | 令和8年度調剤報酬改定 | 週31時間以上・店舗在籍期間6か月以上・保険薬局経験3年以上・認定薬剤師・地域活動実績、および店舗側の常勤平均在籍1年以上または管理薬剤師3年以上を判定 |
| STAFF-E04 | 休職（産前産後・育児・介護休業）と復職を登録する | 法人管理者 | 令和8年度調剤報酬改定（在籍期間合算） | 休業中のアカウント一時停止・店舗配属調整に加え、同一店舗復職時の **店舗在籍期間**（休業前後合算ルール）を保持 |
| STAFF-E05 | 地域活動・研修実績および認定薬剤師・指導薬剤師資格を管理する | アカウント本人 / 店舗管理者（業務主体：保険薬剤師・管理薬剤師） | 施設基準・薬局認定・実務実習 | 地域支援体制加算・薬局認定・かかりつけ薬剤師・薬学実務実習受入の根拠となる外部学術研修・地域活動・認定更新記録 |

## 4. 推奨する整備ステップ

1. **ステップ1（即時対応）**: 既存3ファイルの軽微なズレ（`register-and-update-facility-license.md` の `AC–TC 対応`、`view-closed-store.md` の表記統一、`change-managing-pharmacist.md` の初回就任・要件評価の扱い）を解消する。
2. **ステップ2（実装済み26件の文書化）**: `02-store`（8件）→ `03-staff`（9件）→ `01-corporation`（9件）の順に、既存テストファイルと1対1で紐づく `UseCase` 文書を作成し、実装とドキュメントのギャップをゼロにする。
3. **ステップ3（未実装・実務拡張17件の設計）**: `doc-impl-gap-review.md` の未解決項目（`X-04`, `X-05`, `A-05`, `A-12`）および `facility-compliance.md` の `stable` 化と並行して、公費指定・HPKI・電子処方箋/NSIPS導入・かかりつけ薬剤師要件・定期行政報告のモデルとユースケースを拡張する。
