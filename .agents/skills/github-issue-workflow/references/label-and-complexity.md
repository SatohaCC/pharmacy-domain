<!-- GENERATED FROM .agents/references/shared/label-and-complexity.md — DO NOT EDIT DIRECTLY -->

# ラベル遷移・難易度判定基準

Issue の状態遷移（`refining` ↔ `ready`）および難易度ラベル（`complexity:*`）の共通基準。

## 状態ラベル遷移（`refining` ↔ `ready`）

- **`refining` → `ready`**:
  - 振る舞いに影響する未決事項が 0 件であること
  - 目的・範囲（変えるもの／変えないもの）・観測可能な AC・INV 発動判定が揃っていること
  - `complexity:high` の実装単位 Issue では、事前調査と分割チェックを完了し `split:checked` を同時に付与すること
- **`ready` → `refining`（差し戻し）**:
  - 実装・設計中に振る舞いへ影響する新たな未決事項や分割必要性が判明した場合

## 難易度ラベル（`complexity:*`）

- `complexity:trivial`: 1〜2 ファイルの局所修正・文言変更・設定微修正
- `complexity:low`: 影響範囲が閉じた小規模変更（保護領域外）
- `complexity:mid`: 複数ファイル・複数モジュールにまたがる標準的な機能追加・改修
- `complexity:high`: 保護領域（`domain/`・認証/認可・DB マイグレーション）や大規模横断変更、または分割検討が必要な変更
