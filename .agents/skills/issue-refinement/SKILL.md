---
name: issue-refinement
description: Issue の入力精査（refining から ready への遷移）を対話で進めるプロトコル。目的確認・具体例・例外・INV 発動判定・未決切り出し・AC 起草・網羅確認を行う。Issue 起票のみや実装作業には使わない。
---

# Issue 対話精査プロトコル（`refining` → `ready`）

単一 Issue（`refining`）を対話で精査し、仕様・受入条件（AC）・INV 発動判定を確定させて `ready` へ遷移させる（複数 Issue 横断の要求定義・変更影響分析は別手順）。

## 基本原則

- **入口は緩く、出口は厳しく**: 起票時は目的（バグ型は反例）のみでよいが、`ready` 遷移には全終了条件が必要。
- **振る舞いに集中する**: 内部実装方式の話題に入ったら、観測可能な振る舞い（誰が何をして何が起きるか）へ戻す。
- **質問は推奨案付きでまとめて出す**: 一問一答を避け、「推奨でよい」で進められる形を標準にする。
- **Issue 本文を唯一の確定形に保つ**: 決定事項は本文へ反映する。確定済み AC の ID は維持し、変更時は変更履歴をコメントへ残す。
- **区別する**: 合意済み要件・確認事実・実現案・仮の数値・共通検査コマンド（`pnpm check` 等）を業務 AC に混ぜない。
- **INV は番号参照する**: 正本（[work_item.yml](../../../.github/ISSUE_TEMPLATE/work_item.yml)）の文言を二重定義しない。

## 対話手順（7 ステップ）

1. **目的確認**: アクターと目的（バグ型は反例と違反した約束、保全型は変えるもの／変えないもの）。
2. **具体例（基本の流れ）**: 操作主体・業務入口・前提・操作手順・観測可能な成果を `基本-1` 等で固定（技術的検証入口やテストレベルは設計へ渡す）。
3. **例外・禁止**: 拒否条件、権限境界、異常入力、禁止操作を `例外-1` 等で列挙。
4. **INV 発動判定**: [work_item.yml](../../../.github/ISSUE_TEMPLATE/work_item.yml) の全項目について発動 AC または「`INV-◯`: 対象外（理由）」を明記。
5. **未決切り出し**: 振る舞いに影響する未決・矛盾・仮数値を推測で埋めず、推奨案付きで確認。
6. **AC 起草**: 観測可能かつ独立に反証可能な `AC-01`〜 を起草し、基本例・例外・禁止・発動 INV を ID 参照で漏れなく紐付ける（各 1 件以下は採番省略可）。
7. **網羅確認**: 矛盾・漏れがないこと、範囲外欄（理由・境界・後続参照先）を確認。一覧・検索・抽出・比較は [readiness-criteria.md](references/readiness-criteria.md) の検算項目を確認し、下の機械検査と型別終了条件を満たして本文を更新する。

## ready 遷移前の機械検査（読み取り専用）

- **実行コマンド**: `node .agents/skills/issue-refinement/scripts/check-readiness.mts`（標準入力に JSON）
- **入力 JSON**: `{ issueType, scope, body, labels, comments, commentsComplete, splitDecision, entryPoint }`
  - `issueType`: `"work_item"` / `"bug"` / `"maintenance"` / `"feature_request"`、`scope`: `"implementation"` / `"parent"`。
  - `labels`・`comments` は未取得（`null`／省略・`commentsComplete: false`）と取得済み空配列（`[]`）を区別する。これから付与する `ready` / `split:checked` 自体は通過条件にしない。
- **出力と停止条件**: `status` は `"pass"` / `"invalid"` / `"unknown"`。`"invalid"`・`"unknown"`・入力破損・非 0 終了時は自動で `ready` に進めない。**`pass` は構造検査の通過のみを意味し、要求の妥当性・分割・着手を自動承認しない。**

## 責任境界とラベル遷移

- **親の精査担当／親スレッド**: 全入力を集めて機械検査を実行し（取得不能を空配列・なしに置換しない）、`pass` 後も意味上の網羅性・未決ゼロ・分割要否を確認してからラベルを更新する。`complexity:high` は `ready` と `split:checked` を同時に付与（`trivial`/`low`/`mid` に `split:checked` は不要）。更新後は再取得して再検査する。
- **`complexity:high` の調査担当**: 読み取り専用で調査パックを親へ返すのみ。Issue 編集・投稿・ラベル更新はしない。
- **着手承認**: 受領時に必要ラベル（`ready`、`high` は `split:checked` も）が揃った実装依頼は承認済み。精査で後から揃った場合は判定結果を提示して承認を得る。起票・精査のみの依頼は `ready` 後も実装へ進まない。
- **型別終了条件**: ユースケース型・バグ型・保全型・`complexity:high` 追加条件の詳細は [readiness-criteria.md](references/readiness-criteria.md) を正本とする。
- **`ready` → `refining` 差し戻し**: 実装中に新たな設計判断・未決・テスト仕様反例が発生したら、テストを書き換えず停止・上位へ返し、`refining` へ差し戻して本文 AC を更新する。

## 共通規則の参照先（同期同梱物）

- [ラベル遷移・難易度判定基準](references/label-and-complexity.md)
