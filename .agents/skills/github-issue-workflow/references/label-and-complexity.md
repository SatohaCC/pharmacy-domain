<!-- GENERATED FROM .agents/references/shared/label-and-complexity.md — DO NOT EDIT DIRECTLY -->

# ラベル遷移・難易度判定基準

Issue の状態遷移（`refining` ↔ `ready`）および難易度ラベル（`complexity:*`）の共通要約。詳細な境界・判定例は `github-issue-workflow` Skill の「難易度ラベルの判定と付与」節および `issue-refinement` Skill の「ラベル遷移と差し戻しルール」節に従う。

## 状態ラベル遷移（`refining` ↔ `ready`）

- **`refining` → `ready`**:
  - 振る舞いに影響する未決事項が 0 件であること
  - 目的・範囲（変えるもの／変えないもの）・観測可能な AC・INV 発動判定が揃っていること
  - `complexity:high` の実装単位 Issue では、事前調査と分割チェックを完了し `split:checked` を同時に付与すること
- **`ready` → `refining`（差し戻し）**:
  - 実装・設計中に振る舞いへ影響する新たな未決事項や分割必要性が判明した場合

## 難易度ラベル（`complexity:*`）

- `complexity:trivial`: コード実行・テスト検証が不要なタイポ修正・README・コメント更新
- `complexity:low`: 1〜2 ファイルのテスト追加・型補完・UI 文言修正など影響範囲が閉じた小規模変更（保護領域外）
- `complexity:mid`: 複数ファイル・複数モジュールにまたがる標準的な機能追加・改修
- `complexity:high`: 保護領域（`domain/`・認証/認可・DB マイグレーション）や大規模横断変更、または分割検討が必要な変更
- **強制昇格条件**: 保護領域への波及・公開契約変更・分割検討が必要な場合は、`complexity:high` へ昇格する
