# OKF移行の進捗

この文書は `.agents/skills/docs-maintenance/scripts/generate-okf-migration-progress.mts` が生成します。手編集しないでください。

## 完了条件

- Model 系（DomainModel/SystemModel）：frontmatter の type・status が揃い、status が stable、sources の参照先がすべて存在すること。sources は `{resource: ...}` のマッピング形式（単一マッピングも可）で、文書相対または `/` 始まり（バンドル起点）で記述する。
- UseCase 系：Model 系の条件に加え、安定版は DomainModel への sources 参照が1件以上あり、実行対象の E2E テストに対応付けられていること（参照のみ・未対応は未完了）。
- README・diagram・index は移行対象から除外する（手運用・生成物のため）。

## 領域別の進捗

| 領域 | 状態 | 移行済み / 対象 |
| --- | --- | ---: |
| 02-reference | 移行途中 | 0 / 2 |
| 03-patient-coverage | 移行途中 | 0 / 2 |
| 04-prescription-dispensing | 移行途中 | 0 / 4 |
| 05-pharmaceutical-care | 移行途中 | 0 / 5 |
| 06-home-care | 移行途中 | 0 / 1 |
| 07-reimbursement-billing | 移行途中 | 0 / 3 |
| 08-inventory-retail | 移行途中 | 0 / 2 |

### 02-reference の未完了文書

- `docs/pharmacy/02-reference/external-parties.md`: frontmatter がありません
- `docs/pharmacy/02-reference/medicine-catalog.md`: frontmatter がありません

### 03-patient-coverage の未完了文書

- `docs/pharmacy/03-patient-coverage/coverage.md`: type が不正です: undefined／status が不正です: undefined／sources がありません
- `docs/pharmacy/03-patient-coverage/patient.md`: type が不正です: undefined／status が不正です: undefined／sources がありません

### 04-prescription-dispensing の未完了文書

- `docs/pharmacy/04-prescription-dispensing/dispensing.md`: frontmatter がありません
- `docs/pharmacy/04-prescription-dispensing/prescription.md`: frontmatter がありません
- `docs/pharmacy/04-prescription-dispensing/prescription-review.md`: frontmatter がありません
- `docs/pharmacy/04-prescription-dispensing/reception-entry.md`: frontmatter がありません

### 05-pharmaceutical-care の未完了文書

- `docs/pharmacy/05-pharmaceutical-care/care-event.md`: frontmatter がありません
- `docs/pharmacy/05-pharmaceutical-care/follow-up.md`: frontmatter がありません
- `docs/pharmacy/05-pharmaceutical-care/medication-counseling.md`: frontmatter がありません
- `docs/pharmacy/05-pharmaceutical-care/medication-history.md`: frontmatter がありません
- `docs/pharmacy/05-pharmaceutical-care/quality.md`: frontmatter がありません

### 06-home-care の未完了文書

- `docs/pharmacy/06-home-care/home-care.md`: frontmatter がありません

### 07-reimbursement-billing の未完了文書

- `docs/pharmacy/07-reimbursement-billing/billing-claim.md`: frontmatter がありません
- `docs/pharmacy/07-reimbursement-billing/payment.md`: frontmatter がありません
- `docs/pharmacy/07-reimbursement-billing/reimbursement.md`: frontmatter がありません

### 08-inventory-retail の未完了文書

- `docs/pharmacy/08-inventory-retail/inventory.md`: frontmatter がありません
- `docs/pharmacy/08-inventory-retail/retail.md`: frontmatter がありません

合計: 0 / 19 文書が移行済みです。
