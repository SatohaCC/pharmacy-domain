---
name: github-issue-workflow
description: GitHub Issue の難易度別ラベル判定・トリアージ、URL・番号からの参照・要約、下書き・起票・分割、開発対象 Issue の確認と準備、PR レビュー指摘の確認・対応・返信に使う。対話による仕様精査やコード実装には使わない。
---

# GitHub Issue 運用・PR レビュー対応

起票・分割・開発着手・PR 対応時は `.agents/project-context.md` と [label-and-complexity.md](references/label-and-complexity.md) を併せて適用する。CLI 手順とテンプレート詳細は [issue-template-and-cli.md](references/issue-template-and-cli.md) を参照。

## 既存 Issue の参照

URL または番号から対象リポジトリと Issue を特定し、本文・ステータス・必要に応じて親子 Issue・コメント・PR を確認する。参照・要約のみなら読み取り範囲で返し、実装・修正依頼時は目的・受入条件・検証方法・未決事項を確認して着手する。

## サブ Issue に切り出す基準

1. **一つの成果を説明できる**: 他の成果を後回しにしても受け入れられるなら別サブ Issue にする。
2. **完了を判定できる**: 対象範囲・観測可能な期待結果・検証方法を記し、同じ挙動に必要な UI・API・テスト・文書は同じ作業単位に含める。
3. **小さな PR としてレビューできる**: 先行作業完了後の差分と検証結果だけでレビュー・マージできる粒度に切る。先行依存は Issue と着手条件を明記する。

成果が 1 つなら 1 Issue、複数なら親 Issue に全体目的・AC、各サブ Issue に担当条件・成果物・検証方法・依存関係を記す（1 サブ Issue ＝ 1 PR）。依存 PR は `.agents/project-context.md` の手順に従う。

## 起票内容と難易度ラベル

関連 Issue との重複・親子関係を確認し、テンプレート（`.github/ISSUE_TEMPLATE/`）の必須項目を満たす（詳細は [issue-template-and-cli.md](references/issue-template-and-cli.md)）。GitHub への書き込みは開発作業または明示依頼の範囲に限る。

親 Issue には `complexity:*` を付けない。サブ Issue・単独実装 Issue には `complexity:*` を **1 つだけ**付与し、本文に以下を必須記録する（変更時は旧 `complexity:*` を外す）。

- `changed_files_estimate`: 想定変更ファイルのリポジトリ相対パス（特定不能な場合は明記）。
- `complexity_rationale`: 選択理由を 1〜3 行（強制昇格が適用された場合は該当パス・条件を明記）。

| ラベル | 判定基準 |
| --- | --- |
| `complexity:trivial` | コード実行・テスト検証不要のタイポ修正、README・コメント更新、文章整形 |
| `complexity:low` | 既存パターンに沿う 1〜2 ファイル完結のテスト追加、型補完、UI 文言・軽微スタイル修正（ドメイン層・認可・DB・API 契約変更なし） |
| `complexity:mid` | 3 ファイル以上の機能追加・バグ修正、API・スキーマ追加、既存テスト追従を伴うリファクタ |
| `complexity:high` | ドメイン不変条件・状態遷移、認証・認可（テナント境界・管理者権限等）、DB マイグレーション、排他制御、仕様判断が必要 |

### 強制昇格と判断に迷う場合

1. `domain/`、`auth/`、`migrations/`、`schema`、`security` 等を含む場合は行数にかかわらず `complexity:high`。
2. 変更ファイル特定不能、公開 API・型契約変更、テスト期待値自体の書換え、複数層横断は `complexity:mid` 以上。
3. 複数条件に当たる場合は高い方を採用し、迷ったら候補から 1 段階上げる（上限 `complexity:high`）。

## `split:checked` 判定（`complexity:high` のみ）

以下をすべて満たす場合のみ、`ready` 遷移と同時に `split:checked` を付与する（満たさない間は `refining` のまま。調査担当は読み取り専用で親へ返し、親が再取得・検査後に更新する）。

1. `changed_files_estimate` / `complexity_rationale` が難易度表・強制昇格条件と矛盾しない。
2. サブ Issue 分割基準で 1 成果に収まり分割不要（必要なら先に分割）。
3. 調査パック（関連ファイル・類似実装・横断呼び出し元・AC とのギャップ）が Issue コメントへ記録済み。
4. 振る舞いに影響する未決ゼロで、`ready` 遷移前の機械検査と型別終了条件を満たす。

## PR レビュー対応

1. **対象の指摘を取得する**: 差分インラインコメント・レビュー本文・会話欄を確認する。スタック PR の一部で指摘を受けた場合は、**作業着手前と push 前のタイミングでスタック全層 PR の最新コメント・レビューを一括確認し、まとめて 1 回で下層から上層へ修正・同期する**。既返信済み・単なる承認・自動サマリーは返信対象外。
2. **指摘ごとに対応結果を確かめる**: 修正・検証したら [project-context.md の PR 本文基準](../../project-context.md#pr-本文の-ac-別検証証拠管理) に沿って変更内容・影響 AC・未確認/残件・証拠 ID を更新し、**複数修正を個別に push せず 1 回にまとめて push** する。修正済みならコミット・現 head/tree・検証結果、見送りなら根拠を確認する。
3. **対応結果を投稿する**: 修正内容・コミット SHA・証拠 ID・検証結果、または見送り理由を書く（未実施・未登録・実行中を成功としない）。インライン指摘は元スレッドへ返信、レビュー本文・会話欄は元 URL と回答を会話欄へ投稿する。CLI 例は [issue-template-and-cli.md](references/issue-template-and-cli.md)。
4. **GitHub 上で返信を確認する**: 投稿済み URL と元指摘の対応を確認する。エラー・タイムアウト時は再取得して不足分のみ再試行する。完了報告には返信先 URL（未返信なら元 URL と理由）を添える。
