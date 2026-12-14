---
type: Glossary
title: 組織・基盤の用語集
description: 認証・法人・店舗・スタッフ・テナントアクセスの業務用語とドメイン型を対応付ける。
status: stable
tags: [01-organization, glossary]
sources:
  - resource: /glossary.md
---
# 組織・基盤の用語集

分類と共通基盤の型は [共通用語集](../glossary.md) を参照する。モジュール列は `backend/app/domain/` からの相対パス。正本の所有領域と履歴ルールは [領域間契約](organization-contracts.md)、施設基準の詳細は [施設基準・法令順守モデル](facility-compliance.md) を参照する。

## 認証

[認証の仕様](vendor-auth.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| アカウント | `User` | Entity | `auth/entities.py` | 認証主体（1 ユーザー 1 所属スコープ）。 | `User` は認証領域内の認証ユーザー型。スタッフ本人と区別 |
| ロール付与 | `RoleAssignment` | Entity | `auth/entities.py` | ユーザーへのスコープ付きロール付与（半開区間 [valid_from, valid_to)）。 | — |
| 更新用セッション | `RefreshSession` | Entity | `auth/entities.py` | 更新トークンのセッション状態とローテーション履歴を保持する。 | — |
| 端末証明書 | `TerminalCertificate` | Entity | `auth/entities.py` | 端末クライアント証明書の台帳レコード（秘密鍵は保持しない）。 | — |
| ユーザーID | `UserId` | Identifier | `auth/identifiers.py` | 認証ユーザーを一意に識別する ID。 | — |
| ロール付与ID | `RoleAssignmentId` | Identifier | `auth/identifiers.py` | ロール付与を一意に識別する ID。 | — |
| 更新用セッションID | `RefreshSessionId` | Identifier | `auth/identifiers.py` | リフレッシュトークンセッション（JWT jti）を一意に識別する ID。 | — |
| 更新トークン系列ID | `RefreshTokenFamilyId` | Identifier | `auth/identifiers.py` | ローテーション系列（ファミリー）を一意に識別する ID。 | — |
| テナントID | `TenantId` | Identifier | `auth/identifiers.py` | 薬局テナント（法人 ID）を表す識別子。 | 法人ごとのデータ分離境界を指す |
| 端末証明書ID | `TerminalCertificateId` | Identifier | `auth/identifiers.py` | 端末クライアント証明書を一意に識別する ID。 | — |
| 認証メールアドレス | `UserEmail` | Primitive | `auth/primitives.py` | 小文字正規化と形式検証を行うユーザーメールアドレス。 | — |
| ログインID | `UserLoginId` | Primitive | `auth/primitives.py` | 法人ログイン用のID。小文字に正規化して形式を検証する。 | — |
| 表示名 | `UserDisplayName` | Primitive | `auth/primitives.py` | ユーザー表示名（1〜100 文字・制御文字禁止）。 | — |
| 平文パスワード | `PlainPassword` | Primitive | `auth/primitives.py` | 入力制約を検証し、表示時に値をマスクする平文パスワード。 | — |
| パスワードハッシュ | `PasswordHash` | Primitive | `auth/primitives.py` | 永続化用のハッシュ化済みパスワード。 | — |
| トークンハッシュ | `TokenHash` | Primitive | `auth/primitives.py` | 永続化用のトークンハッシュ。 | — |
| 端末名 | `TerminalLabel` | Primitive | `auth/primitives.py` | 業務端末の表示名（1〜100 文字・制御文字禁止）。 | — |
| 証明書フィンガープリント | `TerminalCertificateFingerprint` | Primitive | `auth/primitives.py` | 証明書の SHA-256 フィンガープリント（小文字 hex 64 文字）。 | — |
| 証明書シリアル番号 | `TerminalCertificateSerial` | Primitive | `auth/primitives.py` | 証明書のシリアル番号（1〜128 文字・制御文字禁止）。 | — |
| 所属スコープ種別 | `AffiliationType` | VO | `auth/value_objects.py` | 認証主体およびロール付与先の所属スコープ種別。 | — |
| アカウント状態 | `UserStatus` | VO | `auth/value_objects.py` | 認証ユーザーのアカウント状態。 | — |
| トークン種別 | `TokenType` | VO | `auth/value_objects.py` | JWT トークンの種別。 | — |
| ロール名 | `RoleName` | VO | `auth/value_objects.py` | スコープ付きロール名。 | — |
| 認可スコープ | `AuthScope` | VO | `auth/value_objects.py` | 認可対象となるスコープ（ベンダー全体または特定薬局テナント）。 | — |
| 端末証明書状態 | `TerminalCertificateStatus` | VO | `auth/value_objects.py` | 端末クライアント証明書の状態（active / revoked）。 | — |

### ベンダー側の呼称

| 呼称 | 適用範囲 |
| --- | --- |
| ベンダー管理者 | `vendor_admin` |
| ベンダー担当者 | `vendor_member` |
| ベンダースタッフ | 上記2区分の総称 |
| 保守代行者 | 対象法人・理由・短期有効期限を伴う `AssumeRole` セッションで保守を代行するベンダーユーザー。 |

## 法人

[法人の仕様](corporate.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 法人（個人開設者を含む） | `Corporation` | Entity | `corporate/entities.py` | 現在投影から復元する法人。変更の条件と存続状態の遷移を管理する。 | 開設者は所属法人が担う役割。「企業」は画面上の別名 |
| 法人間関係 | `CorporateRelation` | Entity | `corporate/entities.py` | 法人間関係の両端・種別と記録時点の適用期間を保持する。 | 法人間の関係は別法人テナントへの権限を付与しない |
| データ承継 | `DataSuccession` | Entity | `corporate/succession.py` | 承継元から承継先へのデータ承継。承認フロー・冪等実行・店舗コピー対応を保持する。 | 重複コピー禁止。消滅法人レコードは削除しない |
| 法人履歴 | `CorporationHistory` | VO | `corporate/history.py` | 履歴照会用に法人の改訂を記録順で保持する。 | — |
| 法人ID | `CorporationId` | Identifier | `corporate/identifiers.py` | 法人（個人開設者を含む）を一意に識別する ID。 | — |
| 法人間関係ID | `CorporateRelationId` | Identifier | `corporate/identifiers.py` | 法人間関係を一意に識別する ID。 | — |
| データ承継ID | `DataSuccessionId` | Identifier | `corporate/identifiers.py` | データ承継を一意に識別する ID。 | — |
| 法人名 | `CorporationName` | Primitive | `corporate/primitives.py` | 法人名（個人区分の場合は氏名・屋号等）を表す Domain Primitive。 | — |
| 代表者名 | `RepresentativeName` | Primitive | `corporate/primitives.py` | 代表者名（個人区分の場合は開設者氏名）を表す Domain Primitive。 | — |
| 法人番号 | `CorporateNumber` | Primitive | `corporate/primitives.py` | 13 桁の法人番号を表す Domain Primitive。 | 法人ID・法人キーと区別 |
| 法人所在地 | `CorporateAddress` | Primitive | `corporate/primitives.py` | 法人の所在地を表す Domain Primitive。未設定時は空文字を許容する。 | — |
| 法人キー | `CorporationKey` | Primitive | `corporate/primitives.py` | ログインおよび顧客識別用の英数字 6 文字（大文字正規化）の法人 Key。 | — |
| 法人間関係の検証規則 | `CorporateRelationValidationRule` | VO | `corporate/services.py` | 法人間関係の種別ごとに適用する不変条件ルール。 | — |
| 法人区分 | `CorporationCategory` | VO | `corporate/value_objects.py` | 法人の区分。個人開設者も同一モデルで管理する。 | — |
| 法人存続状態の規則 | `CorporationStatusRule` | VO | `corporate/value_objects.py` | 法人の存続状態ごとに適用される遷移・更新・利用制限のルール。 | — |
| 法人存続状態 | `CorporationStatus` | VO | `corporate/value_objects.py` | 法人の存続状態。合併消滅や解散でもレコードは削除せず保持する。 | システム利用状態と区別 |
| 法人の利用状態 | `CorporationUsageStatus` | VO | `corporate/value_objects.py` | 法人のシステム利用状態。関係図上の参照専用（未利用）とシステム利用中を区別する。 | — |
| 法人変更種別 | `CorporationChangeKind` | VO | `corporate/value_objects.py` | 法人履歴に残す業務操作。 | — |
| 法人改訂 | `CorporationRevision` | VO | `corporate/value_objects.py` | 法人の登録・移行・基本情報変更・訂正・状態遷移の追記レコード。 | — |
| 法人スナップショット | `CorporationSnapshot` | VO | `corporate/value_objects.py` | 指定日・指定記録時点または現在時点における法人の投影スナップショット。 | — |
| 法人間関係種別 | `CorporateRelationType` | VO | `corporate/value_objects.py` | 法人間関係の種別。親子関係の方向は親から子。 | — |
| 法人間関係改訂 | `CorporateRelationRevision` | VO | `corporate/value_objects.py` | 関係の適用期間を、システム記録日時ごとに保持する。 | — |
| 承継実行の冪等キー | `SuccessionIdempotencyKey` | Primitive | `corporate/succession.py` | 承継実行を冪等にするキー。同じキー再試行は同一結果を返す。 | — |
| 承継種別 | `SuccessionKind` | VO | `corporate/succession.py` | 事業譲渡・吸収合併・法人成りの発生要因。 | — |
| 店舗ID継続判断 | `StoreIdContinuity` | VO | `corporate/succession.py` | 承継時に店舗IDを継続するか新規発行するかの判断。 | — |
| 承継状態 | `SuccessionStatus` | VO | `corporate/succession.py` | 下書き・承認済み・実行済みの処理状態。 | — |
| 承継記録種別 | `SuccessionRecordType` | VO | `corporate/succession.py` | 承継範囲の記録種別。譲渡前の調剤・請求実績を保護する対象を含む。 | — |
| 同意・共同利用方針 | `ConsentPolicy` | VO | `corporate/succession.py` | 患者情報の承継を正当化する同意・共同利用方針。 | — |
| 承継範囲 | `SuccessionScope` | VO | `corporate/succession.py` | 承認対象の店舗・記録種別と同意・共同利用方針の範囲。 | 空の範囲は承認できない |
| 法定保存出力 | `RetentionExportJob` | Entity | `corporate/retention_export.py` | 解約・廃業に伴う法定保存データの出力手続。承認から復元確認まで単調に遷移する。 | 消滅法人レコードは削除しない |
| 法定保存出力ID | `RetentionExportId` | Identifier | `corporate/retention_export.py` | 法定保存出力を一意に識別する ID。 | — |
| 法定保存出力の冪等キー | `RetentionExportIdempotencyKey` | Primitive | `corporate/retention_export.py` | 法定保存出力の実行を冪等にするキー。 | — |
| 保管担当者名 | `CustodianName` | Primitive | `corporate/retention_export.py` | 出力データの保管担当者名を表す Domain Primitive。 | — |
| 法定保存出力状態 | `RetentionExportStatus` | VO | `corporate/retention_export.py` | 法定保存出力の処理状態。承認から復元確認まで順に進む。 | — |
| 法定保存対象記録種別 | `RetentionRecordType` | VO | `corporate/retention_export.py` | 法定保存の対象記録種別。新しい保存対象はこの列挙へ追加する。 | — |
| 法定保存の承認対象範囲 | `RetentionScope` | VO | `corporate/retention_export.py` | 承認対象となる法人・店舗・記録種別と保管期限・保管担当者の範囲。 | 空の範囲は承認できない |
| 法定保存マニフェスト | `RetentionExportManifest` | VO | `corporate/retention_export.py` | 記録種別ごとに出力手段を対応付ける拡張可能なマニフェスト。 | 未実装領域は出力手段の登録が必要 |
| 算定用マスタ配信版 | `ReimbursementMasterRollout` | Entity | `corporate/reimbursement_master.py` | 種別・対象地域・適用日・バージョン識別子で固定する算定用マスタの配信単位。 | 02-reference のマスタ本体とは切り離し配信・適用追跡だけを扱う |
| 店舗別適用記録 | `StoreMasterApplication` | Entity | `corporate/reimbursement_master.py` | 配信版と店舗の組ごとの適用予定・適用済み・配信失敗と失敗理由。配信失敗だけを再配信できる。 | 適用済みは失敗理由を持たない |
| 算定用マスタ配信版ID | `ReimbursementMasterRolloutId` | Identifier | `corporate/reimbursement_master.py` | 算定用マスタ配信版を一意に識別する ID。 | — |
| 店舗別適用記録ID | `StoreMasterApplicationId` | Identifier | `corporate/reimbursement_master.py` | 店舗別適用記録を一意に識別する ID。 | — |
| 算定用マスタ種別 | `ReimbursementMasterKind` | VO | `corporate/reimbursement_master.py` | 薬価・調剤報酬・地方公費・その他を区別する。 | — |
| 店舗別適用状態 | `StoreMasterApplicationStatus` | VO | `corporate/reimbursement_master.py` | 適用予定・適用済み・配信失敗を表す。 | — |
| バージョン識別子 | `MasterVersion` | Primitive | `corporate/reimbursement_master.py` | 種別・地域ごとに一意な配信版の識別子（空白・制御文字禁止）。 | — |
| 対象地域 | `MasterRegion` | Primitive | `corporate/reimbursement_master.py` | 算定用マスタ配信の対象地域（都道府県名・地域コード等）。 | — |
| 配信失敗理由 | `MasterFailureReason` | Primitive | `corporate/reimbursement_master.py` | 店舗への配信・適用が失敗した理由。失敗記録には必須。 | — |

## 店舗

[店舗の仕様](store.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 店舗 | `PharmacyStore` | Entity | `store/entities.py` | 基準日時点の店舗。更新操作は検証済みの変更イベントを返す。 | 物理拠点・許可世代と分けて識別 |
| 店舗履歴 | `StoreHistory` | VO | `store/history.py` | 店舗の時点照会と履歴参照に使う追記済みイベント列。 | — |
| 店舗運営情報の改訂 | `StoreOperationRevision` | VO | `store/history.py` | 連絡先・営業日時・掲示のいずれか一つの、効力日付き追記改訂。 | — |
| 物理拠点 | `StoreLocation` | Entity | `store/history.py` | 店舗の所在地・設備・確認事項を適用期間付きで記録する。 | — |
| 屋号割当 | `StoreBrandAssignment` | Entity | `store/history.py` | 店舗で使う屋号と適用期間を記録する。 | — |
| 店舗の行政許可 | `FacilityLicense` | Entity | `store/history.py` | 一つの店舗に紐づく許可世代の指定記録時点での状態。 | 保険薬局指定と区別 |
| 保険薬局指定 | `InsuranceDesignation` | Entity | `store/history.py` | 店舗に対する保険薬局指定の改訂を表す。 | 指定の状態と保険薬局コードそのものは区別 |
| 公費・労災・介護指定 | `PublicProgramDesignation` | Entity | `store/history.py` | 店舗に対する公費負担医療・労災・介護保険等の指定の改訂。同一制度の期間重複を拒否する。 | 保険薬局指定・行政許可と区別 |
| 店舗の薬局認定 | `PharmacyRecognition` | Entity | `store/history.py` | 店舗に対する薬局認定（地域連携薬局等）の改訂。申請中と認定確認済みを状態で分離し、申請中は有効に扱わない。 | 保険薬局指定・公費指定と区別 |
| 店舗ID | `StoreId` | Identifier | `store/identifiers.py` | 薬局店舗を一意に識別する ID。 | 許可番号・保険薬局コードと区別 |
| 公費指定ID | `PublicProgramDesignationId` | Identifier | `store/identifiers.py` | 公費負担医療・労災・介護指定を一意に識別する ID。 | — |
| 薬局認定ID | `PharmacyRecognitionId` | Identifier | `store/identifiers.py` | 薬局認定（地域連携薬局等）を一意に識別する ID。 | — |
| 店舗名 | `StoreName` | Primitive | `store/primitives.py` | 空白のみ・制御文字を許さない店舗名。長さの制約を持つ。 | — |
| 店舗所在地 | `StoreAddress` | Primitive | `store/primitives.py` | 物理拠点の所在地を表す不変 Domain Primitive。 | — |
| 建物内区画 | `StoreBuildingSection` | Primitive | `store/primitives.py` | 物理拠点の区画・建物名・階数を表す不変 Domain Primitive。 | — |
| 緯度 | `Latitude` | Primitive | `store/primitives.py` | 物理拠点の緯度（-90.0 〜 90.0）を表す不変 Domain Primitive。 | — |
| 経度 | `Longitude` | Primitive | `store/primitives.py` | 物理拠点の経度（-180.0 〜 180.0）を表す不変 Domain Primitive。 | — |
| 屋号名 | `StoreBrandName` | Primitive | `store/primitives.py` | 店舗に割り当てる屋号・ブランド名を表す不変 Domain Primitive。 | — |
| 保険薬局コード | `InsurancePharmacyCode` | Primitive | `store/primitives.py` | 都道府県・点数表区分・機関コードを構成要素とし、先頭ゼロを保持する。 | — |
| 公費指定番号 | `PublicProgramDesignationNumber` | Primitive | `store/primitives.py` | 公費・労災・介護指定の指定番号（1〜100 文字・制御文字禁止）と必須条件を表す。 | 欠けると確認済みにできない |
| 公費指定の根拠機関 | `PublicProgramAuthority` | Primitive | `store/primitives.py` | 指定を行った行政機関等の名称（1〜200 文字・制御文字禁止）を表す。 | — |
| 薬局認定の認定機関 | `PharmacyRecognitionAuthority` | Primitive | `store/primitives.py` | 薬局認定を行った認定機関名（1〜200 文字・制御文字禁止）を表す。 | 根拠として改訂のevidenceと併せて保持する |
| 店舗営業状態の規則 | `StoreBusinessStatusRule` | VO | `store/value_objects.py` | 店舗の営業状態ごとに適用される初期許可・遷移先・更新可否のルール。 | — |
| 店舗営業状態 | `StoreBusinessStatus` | VO | `store/value_objects.py` | 店舗の営業状態。過去店舗取込と閉店後の再開を含む 5 状態を定義する。 | 法人アクセス制御での評価用状態は StoreBusinessState |
| 店舗の入力状態 | `StoreSystemInputStatus` | VO | `store/value_objects.py` | 店舗のシステム入力状態。実世界の営業状態とは独立に管理する。 | 法人アクセス制御での評価用状態は StoreSystemInputState |
| 店舗変更種別 | `StoreChangeKind` | VO | `store/value_objects.py` | 店舗履歴に残す業務操作の種別。 | — |
| 店舗登録イベント | `StoreRegistered` | VO | `store/value_objects.py` | 店舗の新規開設・過去店舗取込イベント。 | — |
| 店舗改称イベント | `StoreRenamed` | VO | `store/value_objects.py` | 店舗の名称変更イベント。 | — |
| 店舗営業状態変更イベント | `StoreBusinessStatusChanged` | VO | `store/value_objects.py` | 店舗の営業状態変更イベント。 | — |
| 店舗入力状態変更イベント | `StoreSystemInputStatusChanged` | VO | `store/value_objects.py` | 店舗のシステム入力状態変更イベント。 | — |
| 店舗所属法人変更イベント | `StoreCorporationChanged` | VO | `store/value_objects.py` | 店舗の所属法人（開設者）変更イベント。 | — |
| 店舗スナップショット | `StoreSnapshot` | VO | `store/value_objects.py` | 指定日・記録時点で解決された店舗の状態スナップショット。 | — |
| 店舗所属法人の有効期間 | `StoreCorporationPeriod` | VO | `store/value_objects.py` | 店舗の所属法人（開設者）の有効期間投影 Value Object。 | — |
| 緯度経度 | `GeoCoordinates` | VO | `store/value_objects.py` | 物理拠点の緯度・経度ペアを表す Value Object。 | — |
| 物理拠点の確認状態 | `StoreLocationCompliance` | VO | `store/value_objects.py` | 物理拠点の設備・敷地内禁煙・医療機関独立性の確認状態を表す Value Object。 | — |
| 物理拠点改訂 | `StoreLocationRevision` | VO | `store/value_objects.py` | 物理拠点の記録時点ごとの改訂内容を表す Value Object。 | — |
| 屋号割当改訂 | `StoreBrandAssignmentRevision` | VO | `store/value_objects.py` | 店舗屋号割当の記録時点ごとの改訂内容を表す Value Object。 | — |
| 行政許可種別 | `FacilityLicenseKind` | VO | `store/value_objects.py` | 店舗に紐づく行政許可の種別。 | — |
| 公費指定の制度種別 | `PublicProgramKind` | VO | `store/value_objects.py` | 生活保護・自立支援（精神/更生/育成）・難病・結核・労災・介護保険等の制度種別。 | 保険薬局指定とは区別 |
| 薬局認定の区分 | `PharmacyRecognitionKind` | VO | `store/value_objects.py` | 地域連携薬局・専門医療機関連携薬局・健康増進支援薬局（健康サポート薬局）等の認定区分。 | 公費指定の制度種別とは区別 |
| 薬局認定の状態 | `PharmacyRecognitionStatus` | VO | `store/value_objects.py` | 申請中・認定確認済み・失効を表す。申請中と失効は認定として有効に扱わない。 | 確認済みのみが認定期間内で効力を持つ |
| 店舗連絡先 | `StoreContact` | VO | `store/value_objects.py` | 店舗の公開連絡先。各連絡手段は登録されていない場合がある。 | — |
| 営業時間帯 | `OpeningInterval` | VO | `store/value_objects.py` | 日本時間の半開区間 [start, end)。翌日にまたがる場合は日ごとに登録する。 | — |
| 曜日別営業時間 | `WeeklyOpeningHours` | VO | `store/value_objects.py` | ISO 曜日（月曜 1 から日曜 7）ごとの通常営業時間。 | — |
| 営業日の例外 | `OpeningDayException` | VO | `store/value_objects.py` | 指定日に通常営業時間を上書きする特別営業・臨時休業・祝日例外。 | — |
| 休日輪番 | `HolidayRotation` | VO | `store/value_objects.py` | 指定日に休日輪番として対応する時間帯。 | — |
| 日別営業時間 | `DailyOpeningHours` | VO | `store/value_objects.py` | 指定日の通常・例外適用後・休日輪番の各営業時間。 | — |
| 営業日時の設定 | `StoreSchedule` | VO | `store/value_objects.py` | 曜日別営業時間と日付別の上書き・輪番を持つ営業日時の設定。 | — |
| 掲示・掲載確認 | `PostingConfirmation` | VO | `store/value_objects.py` | 一つの掲示項目について薬局内外と自局サイトを個別に確認する。 | — |
| 店舗の掲示・掲載 | `StorePostings` | VO | `store/value_objects.py` | 店舗の掲示・掲載確認項目。省略された項目は未確認として扱う。 | — |

## スタッフ

[スタッフの仕様](staff.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 他法人兼務申告状態 | `DeclarationState` | VO | `staff/appointments.py` | 他法人での兼務に関する申告・確認の状態。 | — |
| 管理薬剤師就任 | `StaffAppointment` | Entity | `staff/appointments.py` | 管理薬剤師の就任期間・店舗在籍期間・週勤務時間を店舗単位で記録し、専任の判定に使う。 | 1店舗1名。別店舗での期間重複を制限し、他法人兼務は申告・確認を記録する |
| 勤務区分 | `WorkKind` | VO | `staff/attendance.py` | 予定と実績を区別する。 | — |
| 勤務・休憩時間帯 | `WorkSpan` | VO | `staff/attendance.py` | 勤務または休憩を半開時間区間で表す。 | — |
| 勤務記録 | `WorkRecord` | Entity | `staff/attendance.py` | 一つの勤務予定・実績の改訂。 | — |
| スタッフ | `Staff` | Entity | `staff/entities.py` | ログイン主体と区別してスタッフの人物情報を保持する。 | 認証ユーザー・店舗権限と区別 |
| スタッフID | `StaffId` | Identifier | `staff/identifiers.py` | 法人テナント内のスタッフを識別する。 | — |
| 休業記録ID | `StaffLeaveId` | Identifier | `staff/identifiers.py` | スタッフの休業記録を識別する。 | — |
| 薬剤師異動届出ID | `PharmacistRegulatoryNoticeId` | Identifier | `staff/identifiers.py` | 薬剤師異動に伴う行政届出を識別する。 | — |
| スタッフの氏名要素 | `StaffNamePart` | Primitive | `staff/primitives.py` | 名字または名前を表す。 | — |
| スタッフの業務連絡先 | `StaffContact` | Primitive | `staff/primitives.py` | スタッフの任意の業務連絡先を表す。 | — |
| 資格区分 | `QualificationKind` | Primitive | `staff/qualifications.py` | 資格を分類する名称。 | — |
| 資格登録番号 | `QualificationIdentifier` | Primitive | `staff/qualifications.py` | 資格の登録番号等を表す。 | — |
| スタッフ資格 | `StaffQualification` | Entity | `staff/qualifications.py` | 時点照会に使う資格の一つの改訂。 | — |
| 自己研鑽区分 | `DevelopmentCategory` | VO | `staff/professional_development.py` | 認定資格更新・研修・地域活動実績の種別を区別する。 | — |
| 実績確認状態 | `VerificationStatus` | VO | `staff/professional_development.py` | 資格更新・研修・地域活動実績の根拠確認状態（未確認・確認済み・差戻し）。 | 根拠未確認は集計対象外 |
| 自己研鑽名称 | `DevelopmentTitle` | Primitive | `staff/professional_development.py` | 研修名・認定資格名・地域活動名。 | — |
| 主催者・認定機関 | `OrganizerName` | Primitive | `staff/professional_development.py` | 主催者または認定機関の名称。 | — |
| 評価制度区分 | `EvaluationFramework` | Primitive | `staff/professional_development.py` | 実績を利用する評価制度名。 | — |
| 実績証憑情報 | `EvidenceReference` | Primitive | `staff/professional_development.py` | 証憑番号・保管場所・URL などの根拠情報。 | — |
| 実績確認メモ | `VerificationNote` | Primitive | `staff/professional_development.py` | 確認または差戻し時の補足メモ。 | — |
| 資格更新・研修・地域活動実績 | `ProfessionalDevelopmentRecord` | Entity | `staff/professional_development.py` | 資格更新・研修・地域活動実績の一つの改訂と根拠確認状態を保持する。 | 証憑未登録では確認済みにできない |
| 休業区分 | `LeaveCategory` | VO | `staff/leave.py` | 産前産後・育児・介護の休業区分を区別する。 | — |
| 休業・復職記録 | `StaffLeaveRecord` | Entity | `staff/leave.py` | 一つの休業と復職の改訂。復職日と復職先店舗は合わせて指定する。 | 退職と区別。記録しても権限・セッションは自動変更しない |
| 合算在籍期間 | `CombinedStoreTenure` | VO | `staff/leave.py` | 同一店舗復職時の休業前後の合算在籍日数と算定根拠。 | 別店舗復職・復職前は非合算 |
| 薬剤師異動種別 | `PharmacistMovementKind` | VO | `staff/regulatory_notices.py` | 入職・退職・異動・管理薬剤師変更の異動種別。 | — |
| 届出提出先種別 | `PharmacistNoticeRecipientKind` | VO | `staff/regulatory_notices.py` | 地方厚生局・保健所・生活保護・自立支援等の提出先種別。 | 提出先名とは区別する |
| 薬剤師異動届出状態 | `PharmacistNoticeStatus` | VO | `staff/regulatory_notices.py` | 準備中・提出済み・受理済み・差戻しの届出状態。 | 宛先ごとに独立して遷移する |
| 薬剤師異動届出 | `PharmacistRegulatoryNotice` | Entity | `staff/regulatory_notices.py` | 一つの薬剤師異動に対し提出先ごとに提出・受理・差戻しと提出控えを記録する届出。 | 提出控えがない届出は受理済みにしない |
| 所属・配属区分 | `StaffRelationLabel` | Primitive | `staff/relations.py` | 所属区分・配属区分に使う業務ラベル。 | — |
| 所属契約・配属 | `StaffRelation` | Entity | `staff/relations.py` | 一つの所属契約または配属の有効期間と内容。 | 配属により店舗のアクセス権限が付くわけではない |
| 責任者ポストの対象範囲 | `StatutoryPostScope` | VO | `staff/statutory_posts.py` | 法定・責任者ポストの就任対象範囲。 | — |
| 責任者ポストの種別 | `StatutoryPostType` | VO | `staff/statutory_posts.py` | 法定・責任者ポスト種別（将来の店舗/法人ポスト追加に対応）。 | — |
| その他法定・責任者ポスト就任 | `StatutoryPostAssignment` | Entity | `staff/statutory_posts.py` | 情報セキュリティ責任者等の就任を法人または店舗単位で記録する。 | 管理薬剤師の就任記録と分ける。操作権限とは別 |
| 常勤換算の規則 | `FteRule` | VO | `staff/work_fte.py` | 対象期間全体の分母と丸め規則。 | — |
| かかりつけ薬剤師要件評価 | `FamilyPharmacistAssessment` | Entity | `staff/family_pharmacist_assessment.py` | 本人・店舗の不足と未確認根拠を分離して保持する要件評価。 | 不足・未確認がある評価は確定できない |
| 要件評価の確認済み入力 | `FamilyPharmacistRequirementInput` | VO | `staff/family_pharmacist_assessment.py` | 休業合算・確認済み実績を反映した評価入力。未確認根拠は含めない。 | 確認済みのみ充足判定に使う |
| 要件評価ID | `FamilyPharmacistAssessmentId` | Identifier | `staff/identifiers.py` | かかりつけ薬剤師要件評価を一意に識別する ID。 | — |

## テナント・アクセス管理

[テナント・アクセス管理の仕様](tenant-access.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 職種 | `JobTitle` | Entity | `tenant_access/entities.py` | 法人ごとに管理する職種と既定権限テンプレート。 | — |
| 店舗管理者権限付与 | `StoreAdminGrant` | Entity | `tenant_access/entities.py` | 法人アカウントへの店舗単位の店舗管理者権限付与。 | — |
| 直接操作権限 | `OperationPermission` | Entity | `tenant_access/entities.py` | 個人アカウントに直接付与する操作権限（アカウント・操作・対象範囲・適用条件）。 | — |
| 権限監査ログ | `PermissionAuditLog` | Entity | `tenant_access/entities.py` | 権限付与・取消の Append-only 監査記録。 | — |
| 包括的監査ログ | `AuditLog` | Entity | `tenant_access/entities.py` | 認証・閲覧・更新・確定・権限変更等の Append-only 包括的監査記録。 | DB レベルで更新・削除を禁止 |
| 監査定期レビュー記録 | `AuditReviewRecord` | Entity | `tenant_access/entities.py` | 法人管理者または情報セキュリティ責任者による不審アクセス定期レビュー記録。 | — |
| 職種ID | `JobTitleId` | Identifier | `tenant_access/identifiers.py` | 法人内職種マスタを一意に識別する ID。 | — |
| 店舗管理者権限付与ID | `StoreAdminGrantId` | Identifier | `tenant_access/identifiers.py` | 店舗管理者権限の付与レコードを一意に識別する ID。 | — |
| 直接操作権限付与ID | `OperationPermissionId` | Identifier | `tenant_access/identifiers.py` | アカウントへの直接操作権限付与レコードを一意に識別する ID。 | — |
| 権限監査ログID | `PermissionAuditLogId` | Identifier | `tenant_access/identifiers.py` | 権限付与・取消の監査記録を一意に識別する ID。 | — |
| 包括的監査ログID | `AuditLogId` | Identifier | `tenant_access/identifiers.py` | 包括的監査ログの 1 レコードを一意に識別する ID。 | — |
| 監査定期レビュー記録ID | `AuditReviewRecordId` | Identifier | `tenant_access/identifiers.py` | 不審アクセス定期レビュー記録を一意に識別する ID。 | — |
| 権限対象範囲 | `PermissionTargetScope` | VO | `tenant_access/value_objects.py` | 権限の対象範囲。 | — |
| 管理者区分 | `AdminTier` | VO | `tenant_access/value_objects.py` | 法人テナント内の管理者区分。 | — |
| 権限監査操作 | `AuditAction` | VO | `tenant_access/value_objects.py` | 権限監査ログの操作種別。 | — |
| 包括監査操作種別 | `AuditOperationType` | VO | `tenant_access/value_objects.py` | 包括的監査ログの操作種別（ログイン・閲覧・更新・確定・権限変更等）。 | — |
| 包括監査結果 | `AuditOutcome` | VO | `tenant_access/value_objects.py` | 包括的監査ログの実行結果（成功・拒否・失敗）。 | — |
| 不審アクセス異常分類 | `AuditAnomalyType` | VO | `tenant_access/value_objects.py` | 不審アクセス検知ビューで抽出する異常分類。 | — |
| アクセス判定用営業状態 | `StoreBusinessState` | VO | `tenant_access/value_objects.py` | 店舗の営業状態（法人アクセス制御での評価用）。 | 店舗モデルの営業状態は StoreBusinessStatus |
| アクセス判定用入力状態 | `StoreSystemInputState` | VO | `tenant_access/value_objects.py` | 店舗マスタのシステム入力状態（店舗コンテキストとの結合を避ける値）。 | 店舗モデルの入力状態は StoreSystemInputStatus |
| 店舗アクセスモード | `StoreAccessMode` | VO | `tenant_access/value_objects.py` | 営業状態・システム入力状態と閲覧オプションに基づく店舗へのアクセス許可モード。 | — |
| テナントの操作 | `TenantOperation` | VO | `tenant_access/value_objects.py` | アカウント単位で直接付与する業務・設定操作権限。 | — |
| 保守代行セッション | `DelegatedSupportSession` | Entity | `tenant_access/entities.py` | 法人管理者の承認のもとで保守代行者が対象法人で作業する短期セッション。 | — |
| 保守代行セッションID | `DelegatedSupportSessionId` | Identifier | `tenant_access/identifiers.py` | 保守代行セッションを一意に識別する ID。 | — |
| 保守代行セッション状態 | `DelegatedSupportStatus` | VO | `tenant_access/value_objects.py` | 保守代行セッションの状態（要求・承認済み・実行中・終了済み・取消済み）。 | — |
| 保守代行の許可操作 | `DelegatedSupportOperation` | VO | `tenant_access/value_objects.py` | 保守代行セッションで許可できる操作種別（閲覧・検索・保守）。 | — |
| 職種名 | `JobTitleName` | Primitive | `tenant_access/value_objects.py` | 法人内の職種名（1〜60 文字・制御文字禁止）。 | value_objects.py 内の分類例外 |

## 薬歴

[テナント・アクセス管理の仕様](tenant-access.md)・[薬歴記載の仕様](../05-pharmaceutical-care/medication-history.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 薬歴患者ID | `CarePatientId` | Identifier | `medication_history/model.py` | 薬歴の対象患者を法人内で参照するための ID。 | — |
| 薬歴イベントID | `CareEventId` | Identifier | `medication_history/model.py` | 薬歴記載が属するイベントを一意に識別する ID。 | — |
| NSIPS変更方針 | `NsipsChangePolicy` | VO | `medication_history/model.py` | 完了後の NSIPS 変更時に未完了へ戻すか完了を維持するかの方針。 | — |
| 薬歴表示順 | `HistoryOrder` | VO | `medication_history/model.py` | 本人の薬歴一覧表示順（新しい順・古い順）。 | — |
| 記載チェック項目 | `CheckItem` | Primitive | `medication_history/model.py` | イベント種別ごとの記載チェック項目名。 | — |
| イベント種別名 | `EventTypeName` | Primitive | `medication_history/model.py` | 法人独自イベント種別の表示名。 | — |
| 薬歴記載設定 | `CareSettings` | VO | `medication_history/model.py` | 設定された項目だけを保持し未設定項目は上位から継承する記載設定。 | 変更は追記で行い既存イベントの解決値は変えない |
| 解決済み薬歴記載設定 | `ResolvedCareSettings` | VO | `medication_history/model.py` | イベント作成時点の版と適用値（チェックリスト・NSIPS 変更方針）。 | — |
| 独自イベント種別 | `CustomEventType` | Entity | `medication_history/model.py` | 法人内の独自イベント種別。利用停止後も既存イベントが参照する。 | 共通種別と区別 |
| 患者臨床プロファイル | `ClinicalProfile` | VO | `medication_history/model.py` | テナント共通の患者頭書き（アレルギー・副作用）。 | 閉店・休止店舗の薬歴除外でも参照可能 |
| 薬歴下書き | `MedicationDraft` | VO | `medication_history/model.py` | イベントに一件だけ存在する薬歴記載（代行入力を含む）。 | 確定後は上書きできない |
| 薬歴イベント | `CareEvent` | Entity | `medication_history/model.py` | イベントと薬歴記載の確定を一緒に管理する。確定後は原記載を残す。 | 処方・調剤の正本とは別 |
| 追記・訂正ID | `MedicationRevisionId` | Identifier | `medication_history/identifiers.py` | 確定済み薬歴への追記・訂正履歴を一意に識別する ID。 | — |
| イベント関連ID | `CareEventLinkId` | Identifier | `medication_history/identifiers.py` | イベント間関連を一意に識別する ID。 | — |
| フォローアップ記録ID | `FollowUpRecordId` | Identifier | `medication_history/identifiers.py` | フォローアップ実施記録を一意に識別する ID。 | — |
| 追記・訂正種別 | `RevisionKind` | VO | `medication_history/revisions.py` | 確定済み薬歴への追記・訂正の別（追記・訂正）。 | — |
| 追記・訂正理由 | `RevisionReason` | Primitive | `medication_history/revisions.py` | 追記・訂正を行う理由。訂正の経緯追跡のため必須とする。 | — |
| NSIPS受信版 | `NsipsReceiptVersion` | Primitive | `medication_history/revisions.py` | 同一受付内での NSIPS 受信順序を表す 1 以上の整数。 | — |
| 確定済み薬歴の追記・訂正 | `MedicationRevision` | Entity | `medication_history/revisions.py` | 原記載を変更せず追記型履歴として保持する。確定は実施薬剤師本人が行う。 | 確定済み行の物理上書きは禁止 |
| NSIPS差分確認 | `NsipsDifferenceConfirmation` | VO | `medication_history/revisions.py` | 記載修正が不要な場合の差分確認だけで再完了するための確認記録。 | 記載内容自体は変更しない |
| イベント関連種別 | `CareEventRelationType` | VO | `medication_history/revisions.py` | イベント間関連の種別（関連・フォローアップ元）。 | — |
| イベント間関連 | `CareEventLink` | Entity | `medication_history/revisions.py` | 同一テナント・同一患者の範囲で張るイベント間関連。 | 関連で権限は変わらない |
| フォローアップ引継ぎ | `FollowUpHandover` | Entity | `medication_history/revisions.py` | フォローアップの店舗間引継ぎ。引継ぎ先の実施記録は別イベントとして残す。 | 引継ぎで元薬歴への権限は付与しない |

## 既存モデルで表す概念と今後の実装

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 開設者 | `-` | Concept | `domain/store/value_objects.py::StoreSnapshot.corporation_id` | 基準日時点の店舗の所属法人が担う役割 | `StoreHistory.snapshot_at` で指定日の店舗状態を求める |
| 管理主体 | `-` | Concept | `-` | 品質・インシデント案件を管理する発生店舗の開設法人 | 親法人には自動委任しない |
| 企業グループ | `-` | Concept | `domain/corporate/entities.py::CorporateRelation` | 法人間の関係で説明される法人のまとまり | 各法人のテナントは独立する |
| 薬歴設定 | `-` | Concept | `application/medication_history/service.py::MedicationHistoryService.set_settings` | 法人の既定値または店舗の上書き値として管理する薬歴設定。 | — |
| 薬歴イベント種別 | `-` | Concept | `application/medication_history/service.py::MedicationHistoryService.add_event_type` | 法人が薬歴で使うために追加するイベントの分類。 | — |
| テナント | `-` | Concept | `domain/auth/identifiers.py::TenantId` | 法人単位のデータ分離・認可境界 | 型としては TenantId で識別する |
| 屋号 | `-` | Concept | `application/store/brand_commands.py::StoreBrandCommandService.register_brand` | 法人が登録・管理し、複数の店舗で使える名称 | 屋号マスターは登録できる。公開ドメインクラス `Brand` は未定義 |
| 薬局名 | `-` | Concept | `application/store/contracts.py::format_pharmacy_name` | 基準日に適用される屋号と店舗名から求める表示名 | 屋号割当の履歴と店舗名を参照する |
| 法人所属（所属契約） | `-` | Concept | `domain/staff/relations.py::StaffRelation` | 法人とスタッフの契約関係 | 店舗配属や店舗アクセス権とは別 |
| 店舗配属 | `-` | Concept | `domain/staff/relations.py::StaffRelation.store_id` | 通常配属・応援・実習等の店舗別の人員配置 | 配属だけでアクセス権は付与しない |
| 利用可能店舗 | `-` | Concept | `application/tenant_access/service.py::TenantAccessService.list_accessible_stores` | アカウントに利用権限があり、営業状態や閲覧オプション等の利用条件を満たす店舗 | 参照と編集の可否は操作権限で判定する |
| 店舗在籍期間 | `-` | Concept | `domain/staff/appointments.py::StaffAppointment.tenure` | 施設基準等の判定に用いる当該店舗での実質在籍期間 | 店舗配属や勤務予定とは別。休業前後の合算は制度別に扱う |
| 法定・責任者ポスト就任 | `-` | Concept | `呼称` | 管理薬剤師就任とその他の責任者ポスト就任の総称 | システム上の認可区分とは別 |
| 適用期間 | `-` | Concept | `-` | 日単位の業務上の効力を表す半開区間 `[valid_from, valid_to)` | 切替日から新しい記録が適用される |
| アカウント利用終了日 | `-` | Concept | `domain/auth/entities.py::User.valid_until` | アカウントを利用できる最終日。 | 指定した暦日の終わりまで利用可能。 |
| 有効期限・利用終了日 | `-` | Concept | `-` | `expires_on` や `valid_until` で指定する暦日の終わりまで有効 | 期限当日を含む。半開区間の終了日と区別する |
| 行政許可・免許 | `-` | Concept | `domain/store/history.py::FacilityLicense` | 営業・取扱い等の行政上の許可や免許 | 店舗では `FacilityLicense` で扱う |
| 保険・公費指定 | `-` | Concept | `domain/store/history.py::PublicProgramDesignation` | 保険・公費等の制度で事業者が受ける指定 | 保険薬局指定は `InsuranceDesignation`。公費・介護は `PublicProgramDesignation` |
| 薬局認定 | `-` | Concept | `domain/store/history.py::PharmacyRecognition` | 薬局の機能・体制を対象にした認定。申請中と認定確認済みを分離する | 行政許可や行政届出と区別する。地域連携薬局・専門医療機関連携薬局・健康増進支援薬局等を `PharmacyRecognition` で扱う |
| 行政届出・定期報告 | `-` | Concept | `-` | 変更等に伴う行政届出と、対象期間ごとの定期行政報告の総称 | 管理する日付と状態は手続ごとに定める |
| 施設基準の行政届出 | `-` | Concept | `domain/facility_compliance/standards.py::FacilityStandardNotification` | 提出・補正・取下げ等の手続と確認済み適用期間の管理 | 提出状態と算定適用を分ける |

## 施設基準・届出

[施設基準・届出の仕様](facility-compliance.md)

| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |
| --- | --- | --- | --- | --- | --- |
| 同一グループ判定 | `GroupAssessment` | Entity | `facility_compliance/entities.py` | 版・基準日・対象法人・根拠・結果を固定し確定後は不変とする同一グループ判定。 | 法人間関係そのものとは区別 |
| 判定根拠スナップショット | `CorporateRelationEvidence` | VO | `facility_compliance/value_objects.py` | 判定時に参照した法人間関係の適用期間と記録時点の固定スナップショット。 | — |
| 判定状態 | `GroupAssessmentStatus` | VO | `facility_compliance/value_objects.py` | 同一グループ判定の確定状態（下書き・確定済み）。 | — |
| 報酬制度版 | `ReimbursementRegimeVersion` | Primitive | `facility_compliance/primitives.py` | 報酬算定に用いる制度の版を表す Domain Primitive。 | — |
| 同一グループ判定ID | `GroupAssessmentId` | Identifier | `facility_compliance/identifiers.py` | 同一グループ判定を一意に識別する ID。 | — |
| 判定記録 | `GroupAssessmentRecord` | VO | `facility_compliance/history.py` | 追記順に保持する判定レコードの読取表現。 | history.py 内の分類例外 |
| 調剤時点4点セット | `DispensingPointInTime` | VO | `facility_compliance/history.py` | 調剤実施日時点の開設者・管理薬剤師・保険薬局コード・確認済み施設基準。 | history.py 内の分類例外 |
| 施設基準要件の版 | `FacilityStandardRequirementVersion` | Entity | `facility_compliance/standards.py` | 制度版・基準コード・適用期間で固定する施設基準要件の版。 | — |
| 外部実績サマリー | `ExternalPerformanceSummary` | Entity | `facility_compliance/standards.py` | 導入直後・譲受時等の外部集計値と出典・確認時点の固定記録。 | — |
| 根拠参照スナップショット | `EvidenceReferenceSnapshot` | VO | `facility_compliance/standards.py` | 評価・提出時点で固定する根拠データへの参照。 | 法人間関係の証拠とは別 |
| 適合性評価 | `ComplianceAssessment` | Entity | `facility_compliance/standards.py` | 要件×店舗×版ごとの適合性評価。根拠不足は判定不能として明示する。 | — |
| 適合性判定結果 | `ComplianceResult` | VO | `facility_compliance/standards.py` | 充足・不足・判定不能の判定結果。 | — |
| 届出種別 | `FacilityStandardNotificationKind` | VO | `facility_compliance/standards.py` | 新規・変更・取下げの届出種別。 | — |
| 届出状態 | `FacilityStandardNotificationStatus` | VO | `facility_compliance/standards.py` | 準備中・提出済み・確認済み・補正中・取下げの確認状態。 | — |
| 施設基準の行政届出（型） | `FacilityStandardNotification` | Entity | `facility_compliance/standards.py` | 提出時点の根拠を固定し改訂履歴で管理する行政届出。 | 提出状態と算定適用を分ける |
| 特別調剤基本料区分 | `SpecialDispensingBasicCategory` | VO | `facility_compliance/standards.py` | 令和8年度改定の特別調剤基本料の区分。 | — |
| 連動対象加算 | `TargetAddOn` | VO | `facility_compliance/standards.py` | 特別調剤基本料と連動する対象加算。 | — |
| 加算算定判定 | `AddOnBillingDecision` | VO | `facility_compliance/standards.py` | 対象加算の算定可否と適用率の判定結果。 | — |
| 要件版ID | `FacilityStandardRequirementVersionId` | Identifier | `facility_compliance/identifiers.py` | 施設基準要件の版を一意に識別する ID。 | — |
| 外部実績サマリーID | `ExternalPerformanceSummaryId` | Identifier | `facility_compliance/identifiers.py` | 施設基準用外部実績サマリーを一意に識別する ID。 | — |
| 適合性評価ID | `ComplianceAssessmentId` | Identifier | `facility_compliance/identifiers.py` | 店舗ごとの施設基準適合性評価を一意に識別する ID。 | — |
| 施設基準届出ID | `FacilityStandardNotificationId` | Identifier | `facility_compliance/identifiers.py` | 施設基準の行政届出を一意に識別する ID。 | — |
| 定期行政報告 | `PeriodicRegulatoryReport` | Entity | `facility_compliance/periodic.py` | 報告種別・対象期間・提出先ごとに提出控えを固定し状態遷移で管理する定期行政報告。 | 提出控えがないものは受理済みにしない |
| 報告種別 | `PeriodicReportKind` | VO | `facility_compliance/periodic.py` | G-MIS・麻薬年間届・7月定例報告の定期報告種別。 | — |
| 報告状態 | `PeriodicReportStatus` | VO | `facility_compliance/periodic.py` | 準備中・提出済み・受理済み・差戻しの報告状態。 | — |
| 医療安全点検 | `MedicalSafetyInspection` | Entity | `facility_compliance/periodic.py` | 店舗ごと・対象期間ごとに指針・手順書対応の点検項目結果を記録する固定記録。 | — |
| 点検項目 | `MedicalSafetyInspectionItem` | VO | `facility_compliance/periodic.py` | 点検項目コード・名称・結果・メモからなる医療安全点検の1項目。 | — |
| 点検項目結果 | `MedicalSafetyInspectionItemResult` | VO | `facility_compliance/periodic.py` | 適合・不適合・対象外の点検項目結果。 | — |
| 定期行政報告ID | `PeriodicRegulatoryReportId` | Identifier | `facility_compliance/identifiers.py` | 定期行政報告を一意に識別する ID。 | — |
| 医療安全点検ID | `MedicalSafetyInspectionId` | Identifier | `facility_compliance/identifiers.py` | 医療安全点検記録を一意に識別する ID。 | — |

## 共有する列挙値

- `domain/store/value_objects.py::StoreBusinessStatus` = `domain/tenant_access/value_objects.py::StoreBusinessState`
