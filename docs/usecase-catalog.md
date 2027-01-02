# E2E で確認するユースケース一覧

<!-- scripts/docs/generate-usecase-catalog.mts の生成物です。手で編集しないでください。 -->

入力源は [Playwright の E2E テスト](../frontend/e2e/) の対応ユースケース注記です。業務上の意図や禁止事項は各仕様を、一覧の生成方針は [Issue #584](https://github.com/SatohaCC/pharmacy-domain/issues/584) を参照してください。

## [change-corporation-status](pharmacy/01-organization/use-cases/01-corporation/change-corporation-status.md)

- [法人の利用停止・解散・吸収合併を記録し、承継先の条件を検証する](../frontend/e2e/corporation-status.spec.ts)（9 行）

## [confirm-reimbursement-group](pharmacy/01-organization/use-cases/01-corporation/confirm-reimbursement-group.md)

- [同一グループ判定を確定し、履歴と4点セットを確認する](../frontend/e2e/group-assessments.spec.ts)（9 行）

## [execute-data-succession](pharmacy/01-organization/use-cases/01-corporation/execute-data-succession.md)

- [データ承継を実行し、重複コピーと遡及修正を拒否する](../frontend/e2e/data-successions.spec.ts)（12 行）

## [export-records-for-retention](pharmacy/01-organization/use-cases/01-corporation/export-records-for-retention.md)

- [法定保存データ出力を承認・出力・引渡し・受領・復元確認する](../frontend/e2e/retention-exports.spec.ts)（13 行）

## [issue-first-corporation-admin](pharmacy/01-organization/use-cases/01-corporation/issue-first-corporation-admin.md)

- [法人の初回管理者を発行し、同じ法人への再発行を拒否する](../frontend/e2e/corporation-admin.spec.ts)（9 行）

## [manage-corporation-care-settings](pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md)

- [法人の薬歴既定値とイベント種別を設定し、再読込後も維持する](../frontend/e2e/corporation-care-settings.spec.ts)（14 行）
- [既存イベントは作成時の解決値を維持し、新規イベントは新しい既定値で解決される](../frontend/e2e/corporation-care-settings.spec.ts)（53 行）
- [確定後に追記・訂正しても原記載が残り履歴として参照できる](../frontend/e2e/medication-history.spec.ts)（23 行）

## [manage-delegated-support-session](pharmacy/01-organization/use-cases/01-corporation/manage-delegated-support-session.md)

- [法人管理者が保守代行セッションを承認・開始・終了し、監査履歴を確認する](../frontend/e2e/delegated-support-session.spec.ts)（13 行）

## [manage-job-titles](pharmacy/01-organization/use-cases/01-corporation/manage-job-titles.md)

- [職種の既定権限を変更しても既存権限は保たれ、明示適用で反映される](../frontend/e2e/job-titles.spec.ts)（14 行）
- [ベンダーの既定職種が新規法人に反映される](../frontend/e2e/job-titles.spec.ts)（96 行）
- [法人管理者が職種・既定権限を追加し、初期選択表示の確認後にスタッフの個人権限を保存できる](../frontend/e2e/tenant-access.spec.ts)（16 行）

## [manage-statutory-posts](pharmacy/01-organization/use-cases/01-corporation/manage-statutory-posts.md)

- [情報セキュリティ責任者の交代を記録し、権限不足の更新を拒否する](../frontend/e2e/statutory-posts.spec.ts)（14 行）

## [manage-terminal-certificates](pharmacy/01-organization/use-cases/01-corporation/manage-terminal-certificates.md)

- [ベンダー管理画面で端末証明書を発行・更新・失効し、履歴を確認する](../frontend/e2e/terminal-certificates.spec.ts)（9 行）

## [manage-vendor-users](pharmacy/01-organization/use-cases/01-corporation/manage-vendor-users.md)

- [コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる](../frontend/e2e/auth-bootstrap.spec.ts)（19 行）

## [register-corporate-relation](pharmacy/01-organization/use-cases/01-corporation/register-corporate-relation.md)

- [法人間関係を登録・訂正・終了し、不正な登録と根拠なし終了を拒否する](../frontend/e2e/corporate-relations.spec.ts)（10 行）

## [register-corporation](pharmacy/01-organization/use-cases/01-corporation/register-corporation.md)

- [コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる](../frontend/e2e/auth-bootstrap.spec.ts)（19 行）

## [register-store-brand](pharmacy/01-organization/use-cases/01-corporation/register-store-brand.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [roll-out-reimbursement-master-data](pharmacy/01-organization/use-cases/01-corporation/roll-out-reimbursement-master-data.md)

- [算定用マスタを配信し店舗別適用を確認して失敗店舗を再配信する](../frontend/e2e/reimbursement-master-rollouts.spec.ts)（18 行）

## [start-corporation-usage](pharmacy/01-organization/use-cases/01-corporation/start-corporation-usage.md)

- [コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる](../frontend/e2e/auth-bootstrap.spec.ts)（19 行）

## [update-and-end-corporate-relation](pharmacy/01-organization/use-cases/01-corporation/update-and-end-corporate-relation.md)

- [法人間関係を登録・訂正・終了し、不正な登録と根拠なし終了を拒否する](../frontend/e2e/corporate-relations.spec.ts)（10 行）

## [update-corporation](pharmacy/01-organization/use-cases/01-corporation/update-corporation.md)

- [コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる](../frontend/e2e/auth-bootstrap.spec.ts)（19 行）

## [view-permission-audit-logs](pharmacy/01-organization/use-cases/01-corporation/view-permission-audit-logs.md)

- [操作権限の付与・取消が反映され、両操作の監査記録を照会できる](../frontend/e2e/permissions-audit.spec.ts)（15 行）

## [assess-and-file-facility-standards](pharmacy/01-organization/use-cases/02-store/assess-and-file-facility-standards.md)

- [施設基準を評価して届出と受理確認を行い、根拠不足を判定不能として扱う](../frontend/e2e/facility-standards.spec.ts)（14 行）

## [cancel-store-preparation](pharmacy/01-organization/use-cases/02-store/cancel-store-preparation.md)

- [店舗の営業状態を遷移・再開し、不正な遷移を拒否する](../frontend/e2e/store-status-transitions.spec.ts)（13 行）

## [change-store-brand](pharmacy/01-organization/use-cases/02-store/change-store-brand.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [change-store-operator](pharmacy/01-organization/use-cases/02-store/change-store-operator.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [change-store-system-input-status](pharmacy/01-organization/use-cases/02-store/change-store-system-input-status.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [close-store](pharmacy/01-organization/use-cases/02-store/close-store.md)

- [店舗の営業状態を遷移・再開し、不正な遷移を拒否する](../frontend/e2e/store-status-transitions.spec.ts)（13 行）

## [import-legacy-store](pharmacy/01-organization/use-cases/02-store/import-legacy-store.md)

- [店舗を開設準備・閉店初期で登録し、登録イベントと拒否を検証する](../frontend/e2e/store-registration.spec.ts)（15 行）
- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [manage-insurance-designation](pharmacy/01-organization/use-cases/02-store/manage-insurance-designation.md)

- [店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する](../frontend/e2e/stores-settings.spec.ts)（12 行）

## [manage-periodic-regulatory-reports](pharmacy/01-organization/use-cases/02-store/manage-periodic-regulatory-reports.md)

- [定期行政報告を提出・差戻し・受理し医療安全点検を記録する](../frontend/e2e/periodic-reports.spec.ts)（14 行）

## [manage-pharmacy-recognition](pharmacy/01-organization/use-cases/02-store/manage-pharmacy-recognition.md)

- [薬局認定を登録し更新申請を認定確認して新旧の認定期間を確認する](../frontend/e2e/pharmacy-recognitions.spec.ts)（14 行）

## [manage-public-program-designations](pharmacy/01-organization/use-cases/02-store/manage-public-program-designations.md)

- [公費指定を店舗別・制度別に登録し基準日ごとに有効な指定を確認する](../frontend/e2e/public-program-designations.spec.ts)（14 行）

## [manage-store-care-settings](pharmacy/01-organization/use-cases/02-store/manage-store-care-settings.md)

- [委任された店舗管理者が薬歴設定を上書きし、委任外は拒否される](../frontend/e2e/store-care-settings.spec.ts)（14 行）

## [manage-store-operations](pharmacy/01-organization/use-cases/02-store/manage-store-operations.md)

- [閉店・休止店舗の営業時間保存が拒否され、既存記録が残る](../frontend/e2e/store-schedule-rejection.spec.ts)（15 行）
- [店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する](../frontend/e2e/stores-settings.spec.ts)（12 行）
- [権限を付与されたスタッフの営業時間が保存され、変更者が履歴に残る](../frontend/e2e/tenant-staff.spec.ts)（74 行）

## [open-store](pharmacy/01-organization/use-cases/02-store/open-store.md)

- [店舗の営業状態を遷移・再開し、不正な遷移を拒否する](../frontend/e2e/store-status-transitions.spec.ts)（13 行）

## [register-and-update-facility-license](pharmacy/01-organization/use-cases/02-store/register-and-update-facility-license.md)

- [許可を更新して世代履歴を基準日から確認し、必須期限の欠落を拒否する](../frontend/e2e/facility-license-update.spec.ts)（9 行）
- [店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する](../frontend/e2e/stores-settings.spec.ts)（12 行）

## [register-store](pharmacy/01-organization/use-cases/02-store/register-store.md)

- [店舗を開設準備・閉店初期で登録し、登録イベントと拒否を検証する](../frontend/e2e/store-registration.spec.ts)（15 行）

## [relocate-store](pharmacy/01-organization/use-cases/02-store/relocate-store.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [rename-store](pharmacy/01-organization/use-cases/02-store/rename-store.md)

- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）
- [店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する](../frontend/e2e/stores-settings.spec.ts)（12 行）

## [reopen-store](pharmacy/01-organization/use-cases/02-store/reopen-store.md)

- [店舗の営業状態を遷移・再開し、不正な遷移を拒否する](../frontend/e2e/store-status-transitions.spec.ts)（13 行）

## [suspend-store](pharmacy/01-organization/use-cases/02-store/suspend-store.md)

- [店舗の営業状態を遷移・再開し、不正な遷移を拒否する](../frontend/e2e/store-status-transitions.spec.ts)（13 行）
- [店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する](../frontend/e2e/stores-lifecycle.spec.ts)（16 行）

## [toggle-closed-store-view-option](pharmacy/01-organization/use-cases/02-store/toggle-closed-store-view-option.md)

- [閉店店舗の閲覧オプションを切り替え、参照専用と非表示を検証する](../frontend/e2e/closed-store-view.spec.ts)（15 行）

## [view-closed-store](pharmacy/01-organization/use-cases/02-store/view-closed-store.md)

- [閉店店舗の閲覧オプションを切り替え、参照専用と非表示を検証する](../frontend/e2e/closed-store-view.spec.ts)（15 行）
- [閉店・休止店舗の営業時間保存が拒否され、既存記録が残る](../frontend/e2e/store-schedule-rejection.spec.ts)（15 行）

## [appoint-and-assess-managing-pharmacist](pharmacy/01-organization/use-cases/03-staff/appoint-and-assess-managing-pharmacist.md)

- [管理薬剤師を就任・交代させ、重複と無資格の就任を拒否する](../frontend/e2e/staff-managing-pharmacist.spec.ts)（16 行）

## [assess-family-pharmacist](pharmacy/01-organization/use-cases/03-staff/assess-family-pharmacist.md)

- [かかりつけ薬剤師要件を評価し、本人・店舗・未確認根拠を分けて確定可否を判定する](../frontend/e2e/staff-family-pharmacist.spec.ts)（14 行）

## [assign-staff-to-store](pharmacy/01-organization/use-cases/03-staff/assign-staff-to-store.md)

- [法人管理者が配属履歴タブで登録・訂正・終了・異動・取消を行える](../frontend/e2e/tenant-assignment-history.spec.ts)（26 行）
- [TC-10・TC-11: ベンダーが配属履歴を管理し、法人を切り替えて別の履歴を閲覧できる](../frontend/e2e/vendor-assignment-history.spec.ts)（77 行）

## [authenticate-and-manage-personal-settings](pharmacy/01-organization/use-cases/03-staff/authenticate-and-manage-personal-settings.md)

- [TC-02: 利用可能店舗 0件・1件・2件のロール別ログイン直後遷移と店舗一覧戻り](../frontend/e2e/tenant-access.spec.ts)（88 行）
- [法人管理者がスタッフを登録・編集・利用停止できる](../frontend/e2e/tenant-staff.spec.ts)（16 行）

## [calculate-store-fte](pharmacy/01-organization/use-cases/03-staff/calculate-store-fte.md)

- [勤務実績を訂正・確定して常勤換算を集計し、権限外の集計を拒否する](../frontend/e2e/staff-attendance-fte.spec.ts)（15 行）

## [change-managing-pharmacist](pharmacy/01-organization/use-cases/03-staff/change-managing-pharmacist.md)

- [管理薬剤師を就任・交代させ、重複と無資格の就任を拒否する](../frontend/e2e/staff-managing-pharmacist.spec.ts)（16 行）

## [deactivate-staff](pharmacy/01-organization/use-cases/03-staff/deactivate-staff.md)

- [パスワード再設定・利用終了日・利用停止がセッションとログインに効く](../frontend/e2e/staff-account-lifecycle.spec.ts)（10 行）
- [法人管理者がスタッフを登録・編集・利用停止できる](../frontend/e2e/tenant-staff.spec.ts)（16 行）

## [manage-account-permissions](pharmacy/01-organization/use-cases/03-staff/manage-account-permissions.md)

- [操作権限の付与・取消が反映され、両操作の監査記録を照会できる](../frontend/e2e/permissions-audit.spec.ts)（15 行）
- [法人管理者が職種・既定権限を追加し、初期選択表示の確認後にスタッフの個人権限を保存できる](../frontend/e2e/tenant-access.spec.ts)（16 行）

## [manage-staff-attendance](pharmacy/01-organization/use-cases/03-staff/manage-staff-attendance.md)

- [勤務実績を訂正・確定して常勤換算を集計し、権限外の集計を拒否する](../frontend/e2e/staff-attendance-fte.spec.ts)（15 行）

## [manage-staff-employment](pharmacy/01-organization/use-cases/03-staff/manage-staff-employment.md)

- [所属契約を取り消して履歴に残し、資格を訂正して時点照会する](../frontend/e2e/staff-employment-qualifications.spec.ts)（10 行）

## [manage-staff-qualifications](pharmacy/01-organization/use-cases/03-staff/manage-staff-qualifications.md)

- [所属契約を取り消して履歴に残し、資格を訂正して時点照会する](../frontend/e2e/staff-employment-qualifications.spec.ts)（10 行）
- [管理薬剤師を就任・交代させ、重複と無資格の就任を拒否する](../frontend/e2e/staff-managing-pharmacist.spec.ts)（16 行）

## [record-professional-development](pharmacy/01-organization/use-cases/03-staff/record-professional-development.md)

- [スタッフが資格更新と地域活動実績を登録し、管理者が確認状態と種別・有効期間を区別して参照する](../frontend/e2e/staff-professional-development.spec.ts)（9 行）

## [record-staff-leave-and-return](pharmacy/01-organization/use-cases/03-staff/record-staff-leave-and-return.md)

- [休業登録から復職登録を経て在籍期間合算根拠を表示し、権限外操作を拒否する](../frontend/e2e/staff-leave-and-return.spec.ts)（14 行）

## [register-staff](pharmacy/01-organization/use-cases/03-staff/register-staff.md)

- [法人管理者が職種・既定権限を追加し、初期選択表示の確認後にスタッフの個人権限を保存できる](../frontend/e2e/tenant-access.spec.ts)（16 行）
- [法人管理者がスタッフを登録・編集・利用停止できる](../frontend/e2e/tenant-staff.spec.ts)（16 行）

## [reset-staff-password](pharmacy/01-organization/use-cases/03-staff/reset-staff-password.md)

- [パスワード再設定・利用終了日・利用停止がセッションとログインに効く](../frontend/e2e/staff-account-lifecycle.spec.ts)（10 行）

## [track-pharmacist-regulatory-notices](pharmacy/01-organization/use-cases/03-staff/track-pharmacist-regulatory-notices.md)

- [薬剤師異動届出を複数提出先に登録し提出・受理を独立して追跡する](../frontend/e2e/pharmacist-notices.spec.ts)（14 行）

## [update-and-end-store-assignment](pharmacy/01-organization/use-cases/03-staff/update-and-end-store-assignment.md)

- [法人管理者が配属履歴タブで登録・訂正・終了・異動・取消を行える](../frontend/e2e/tenant-assignment-history.spec.ts)（26 行）
- [TC-10・TC-11: ベンダーが配属履歴を管理し、法人を切り替えて別の履歴を閲覧できる](../frontend/e2e/vendor-assignment-history.spec.ts)（77 行）

## [update-staff-profile](pharmacy/01-organization/use-cases/03-staff/update-staff-profile.md)

- [パスワード再設定・利用終了日・利用停止がセッションとログインに効く](../frontend/e2e/staff-account-lifecycle.spec.ts)（10 行）
- [法人管理者がスタッフを登録・編集・利用停止できる](../frontend/e2e/tenant-staff.spec.ts)（16 行）

## [compare-patient-history-timeline](pharmacy/05-pharmaceutical-care/use-cases/compare-patient-history-timeline.md)

- [店舗横断の履歴を個人設定順に比較し確定時点の頭書きとの差分を確認する](../frontend/e2e/medication-history.spec.ts)（1722 行）

## [confirm-medication-history](pharmacy/05-pharmaceutical-care/use-cases/confirm-medication-history.md)

- [記載不足の薬歴は確認後にだけ確定できる](../frontend/e2e/medication-history.spec.ts)（1005 行）

## [correct-after-confirmation](pharmacy/05-pharmaceutical-care/use-cases/correct-after-confirmation.md)

- [確定後に追記・訂正しても原記載が残り履歴として参照できる](../frontend/e2e/medication-history.spec.ts)（23 行）

## [filter-patients-by-care-status](pharmacy/05-pharmaceutical-care/use-cases/filter-patients-by-care-status.md)

- [業務条件・患者区分抽出で全条件に該当する患者の薬歴を開く](../frontend/e2e/medication-history.spec.ts)（1547 行）

## [handover-medication-follow-up](pharmacy/05-pharmaceutical-care/use-cases/handover-medication-follow-up.md)

- [NSIPS差分確認の再完了と関連・引継ぎが店舗境界に従う](../frontend/e2e/medication-history.spec.ts)（285 行）

## [import-demo-nsips-reception](pharmacy/05-pharmaceutical-care/use-cases/import-demo-nsips-reception.md)

- [確定後に追記・訂正しても原記載が残り履歴として参照できる](../frontend/e2e/medication-history.spec.ts)（23 行）
- [患者氏名検索と患者選択方式の架空NSIPS取込で内部患者IDを露出せず操作できる](../frontend/e2e/medication-history.spec.ts)（793 行）

## [link-patient-care-events](pharmacy/05-pharmaceutical-care/use-cases/link-patient-care-events.md)

- [NSIPS差分確認の再完了と関連・引継ぎが店舗境界に従う](../frontend/e2e/medication-history.spec.ts)（285 行）

## [reconfirm-nsips-difference](pharmacy/05-pharmaceutical-care/use-cases/reconfirm-nsips-difference.md)

- [NSIPS差分確認の再完了と関連・引継ぎが店舗境界に従う](../frontend/e2e/medication-history.spec.ts)（285 行）

## [save-medication-history-draft](pharmacy/05-pharmaceutical-care/use-cases/save-medication-history-draft.md)

- [確定後に追記・訂正しても原記載が残り履歴として参照できる](../frontend/e2e/medication-history.spec.ts)（23 行）

## [search-medication-history-by-drug](pharmacy/05-pharmaceutical-care/use-cases/search-medication-history-by-drug.md)

- [薬品名横断検索で3区分を横断取得し期間境界・ID非露出を守って詳細を確認できる](../frontend/e2e/medication-history.spec.ts)（1173 行）

## [search-medication-history-by-text](pharmacy/05-pharmaceutical-care/use-cases/search-medication-history-by-text.md)

- [本文検索で有効な薬歴を見つけて詳細を確認できる](../frontend/e2e/medication-history.spec.ts)（1368 行）

## [search-patient-medication-history](pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md)

- [NSIPS差分確認の再完了と関連・引継ぎが店舗境界に従う](../frontend/e2e/medication-history.spec.ts)（285 行）
- [患者氏名検索と患者選択方式の架空NSIPS取込で内部患者IDを露出せず操作できる](../frontend/e2e/medication-history.spec.ts)（793 行）
- [患者詳細で3カラム表示・受付切替・新規受付・確定・閲覧専用・隠蔽404を確認する](../frontend/e2e/patient-detail.spec.ts)（11 行）
- [患者一覧で選択店舗・当日来局既定・複合検索・新規患者登録・詳細タブ起動を確認する](../frontend/e2e/patient-list.spec.ts)（251 行）
- [患者詳細タブの上限5件・個別閉じ・店舗切替/ログアウト部分失敗・離脱確認と非復元を検証する](../frontend/e2e/patient-list.spec.ts)（357 行）

## [view-todays-patients](pharmacy/05-pharmaceutical-care/use-cases/view-todays-patients.md)

- [本日の患者一覧が初期表示され1行1イベントと内部患者ID非露出で業務開始できる](../frontend/e2e/medication-history.spec.ts)（583 行）

## E2E 未対応のユースケース

- [configure-dispensing-equipment](pharmacy/01-organization/use-cases/02-store/configure-dispensing-equipment.md)
- [verify-electronic-prescription-connection](pharmacy/01-organization/use-cases/02-store/verify-electronic-prescription-connection.md)
- [manage-pharmacist-signing-certificate](pharmacy/01-organization/use-cases/03-staff/manage-pharmacist-signing-certificate.md)
- [compare-nsips-retransmission-diff](pharmacy/05-pharmaceutical-care/use-cases/compare-nsips-retransmission-diff.md)
- [deliver-drug-information-document](pharmacy/05-pharmaceutical-care/use-cases/deliver-drug-information-document.md)
- [export-medication-history-for-audit](pharmacy/05-pharmaceutical-care/use-cases/export-medication-history-for-audit.md)
- [initialize-patient-clinical-profile](pharmacy/05-pharmaceutical-care/use-cases/initialize-patient-clinical-profile.md)
- [investigate-safety-incident](pharmacy/05-pharmaceutical-care/use-cases/investigate-safety-incident.md)
- [manage-kakaritsuke-agreement](pharmacy/05-pharmaceutical-care/use-cases/manage-kakaritsuke-agreement.md)
- [manage-medication-notebook](pharmacy/05-pharmaceutical-care/use-cases/manage-medication-notebook.md)
- [manage-paper-history-retention](pharmacy/05-pharmaceutical-care/use-cases/manage-paper-history-retention.md)
- [match-unregistered-nsips-patient](pharmacy/05-pharmaceutical-care/use-cases/match-unregistered-nsips-patient.md)
- [plan-medication-follow-up](pharmacy/05-pharmaceutical-care/use-cases/plan-medication-follow-up.md)
- [prepare-medication-history-on-behalf](pharmacy/05-pharmaceutical-care/use-cases/prepare-medication-history-on-behalf.md)
- [record-counseling-and-delivery](pharmacy/05-pharmaceutical-care/use-cases/record-counseling-and-delivery.md)
- [record-fee-justifications](pharmacy/05-pharmaceutical-care/use-cases/record-fee-justifications.md)
- [record-medication-follow-up](pharmacy/05-pharmaceutical-care/use-cases/record-medication-follow-up.md)
- [record-statutory-checks](pharmacy/05-pharmaceutical-care/use-cases/record-statutory-checks.md)
- [register-care-event](pharmacy/05-pharmaceutical-care/use-cases/register-care-event.md)
- [report-safety-incident](pharmacy/05-pharmaceutical-care/use-cases/report-safety-incident.md)
- [resolve-carried-over-precautions](pharmacy/05-pharmaceutical-care/use-cases/resolve-carried-over-precautions.md)
- [review-pending-medication-history](pharmacy/05-pharmaceutical-care/use-cases/review-pending-medication-history.md)
- [send-tracing-report](pharmacy/05-pharmaceutical-care/use-cases/send-tracing-report.md)
- [update-patient-clinical-profile](pharmacy/05-pharmaceutical-care/use-cases/update-patient-clinical-profile.md)
- [verify-incident-corrective-action](pharmacy/05-pharmaceutical-care/use-cases/verify-incident-corrective-action.md)
