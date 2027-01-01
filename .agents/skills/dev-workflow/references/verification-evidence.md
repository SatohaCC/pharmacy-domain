<!-- GENERATED FROM .agents/references/shared/verification-evidence.md — DO NOT EDIT DIRECTLY -->

# 確認証跡テンプレート

PR 本文・Issue コメント・レビュー報告に記録する確認証跡の共通要約。詳細な記録運用は `.agents/project-context.md` および `.agents/verification.md` に従う。

## AC 別検証結果（PR 本文・報告用）

- 各 AC について、実行したケース・コマンド・観測結果・一意の証拠 ID・未確認範囲を記録する。
- 実行予定と実測、未確認と該当なしを明確に区別する。

```markdown
### 受入条件（AC）別 検証結果
- **AC-01**: <検証ケース / コマンド> → <観測結果>（証拠 ID: `EV-01`）
- **AC-02**: <検証ケース / コマンド> → <観測結果>（証拠 ID: `EV-02`）
```

## 必須コマンド結果

- `pnpm check`: 通過（対象ツリー ID / 実行条件を記録）
- 対象テスト（`pnpm test:scripts` 等）: 通過件数・失敗 0 件
