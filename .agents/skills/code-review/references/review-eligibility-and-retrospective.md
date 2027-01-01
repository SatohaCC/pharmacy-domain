<!-- GENERATED FROM .agents/references/shared/review-eligibility-and-retrospective.md — DO NOT EDIT DIRECTLY -->

# 独立レビュー要否判定・振り返りチェック

コミット前・PR 提出前に実施する振り返りチェックと独立レビュー要否判定の共通基準。

## 独立レビュー要否の判定基準

- **独立レビュー必須**:
  - 保護領域（`domain/`・認証/認可・DB マイグレーション・公開 API 契約・重要な業務仕様）を含む変更
  - `complexity:mid` / `complexity:high` の変更
  - 複数ファイルにまたがるロジック変更・テスト追加
- **自己レビュー可／目視確認可**:
  - `complexity:trivial` / `complexity:low` かつ保護領域外の局所修正（差分・反証・検証の確認記録は必須）

## 実装者の振り返りチェック

- [ ] 変更範囲が Issue の AC・範囲内に収まっているか
- [ ] 既存テスト・Red テストの期待値を不当に改変していないか
- [ ] 境界値・エラー系・権限/可視性の漏れがないか
- [ ] `pnpm check` および関連テストがすべて通過しているか
