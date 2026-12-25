# このリポジトリ固有の開発手順・規約・PR 運用

汎用 Skill を他プロジェクトでも使い回せるよう、このリポジトリ固有のテンプレート・ラベル・規約・PR 運用・汎用 Skill への上書きルールをここに集約する。

> このファイルは `.agent-kit/templates/` から複製した雛形です。プロジェクトに合わせて TODO 箇所を埋めてください。

## 0. 有効スキルと固有規約・正本の対応表

汎用スキル本体は `.agent-kit/skills/`（外部再利用前提・本リポジトリ作業では原則直接編集しない）に配置し、`.agents/skills/` および `.claude/skills/` の薄いラッパーを `node .agent-kit/scripts/sync-skill-wrappers.mts --config .agents/config/agent-kit.json`（package.json がある場合は `pnpm gen:skill-wrappers`）で生成する。

- **INV 正本定義**: <!-- TODO: 共通不変条件の正本へのリンク（例: `.github/ISSUE_TEMPLATE/work_item.yml`）。未定義ならこの行を削る -->
- **PR テンプレート**: <!-- TODO: PR テンプレートへのリンク -->
- **コメント・docstring 言語規約**: コードやテスト内のコメントおよび docstring は **すべて日本語** で記述する（リンター抑制コメントの理由説明も含む）。
- **Backend 変更・レビュー**: <!-- TODO: バックエンド規約文書へのリンク -->
- **Frontend 変更・レビュー**: <!-- TODO: フロントエンド規約文書へのリンク -->
- **検証手順**: [verification.md](verification.md)

## 1. Issue テンプレートとラベル運用

<!-- TODO: 利用する Issue テンプレートと既定ラベルを列挙する -->

### ラベル運用

- リポジトリ定義済みのラベルから選び、勝手に新しいラベルを作成しない。
- 主たる種別は 1 つを付ける。
- **精査状態ラベル（`refining` / `ready`）**:
  - 起票時は `refining`（対話精査中）を付与し、振る舞いに影響する未決事項がゼロになり全 AC・INV 発動判定・範囲外が揃ったら `refining` を外して `ready` へ遷移させる（手順は `issue-refinement` Skill 参照）。
  - 実装中に新たな未決事項や仕様上の反例が見つかった場合は、`ready` を外して `refining` へ差し戻す。

## 2. コードレビュー時に渡すプロジェクト固有情報

<!-- TODO: 静的検査の入口コマンドと適用規約を記載する -->

## 3. PR 提出・Stacked PR・CI 確認の手順

<!-- TODO: push・PR 提出・CI 確認の手順を記載する -->
