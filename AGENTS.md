# プロジェクトの作業ルール

## 作業の入口（`dev-workflow` Skill への一元化）

このリポジトリでの複数工程・変更を伴う開発作業は、着手時に必ず **[dev-workflow Skill](.agents/skills/dev-workflow/SKILL.md)** を入口として読み、依頼内容に応じて適切な Skill とプロジェクト固有手順を呼び分ける。依頼内容から対象 Skill が明らかな場合は、`dev-workflow/SKILL.md` と対象 Skill を**同一ターンで並列読込**する。

- **単発依頼のショートカット**:
  - プロジェクト固有手順が不要な読み取り・案作成のみの単発依頼（既存 Issue の要約のみ、コミットメッセージ案の作成のみ、単発の設計相談など）は、`dev-workflow/SKILL.md` を経由せず該当 Skill のみを直接読んでよい。
  - プロジェクト固有手順が必要な単発依頼（または直接個別 Skill を開いた場合）は、対象 Skill と以下の該当リファレンスを**同一ターンで並列読込**する。
    - Issue 起票・分割 / PR 運用 / レビュー前提規約・静的検査: [.agents/skills/dev-workflow/references/project-context.md](.agents/skills/dev-workflow/references/project-context.md)
    - テスト・E2E・Storybook 検証手順: [.agents/skills/dev-workflow/references/verification.md](.agents/skills/dev-workflow/references/verification.md)
    - コミット前リンター化判断（`lint-review-hook.mts`）: [.agents/skills/dev-workflow/references/lint-review-gate.md](.agents/skills/dev-workflow/references/lint-review-gate.md)
- 該当する依頼では、何のためにどの Skill を使うかを着手時の進捗メッセージで短く伝える。

## 開発・Issue・PR 運用の原則

- Issue の起票・分割・テンプレート確認、作業単位ごとの PR 提出・CI 確認、PR レビュー指摘への返信確認はすべて `dev-workflow`（および `project-context.md`）の所定手順に従う。

## 薬局ドメイン文書の参照と同期

- [docs/INDEX.md](docs/INDEX.md) → 該当領域の索引 → 対象ユースケース → `sources` の参照先と `glossary.md` の順で仕様を読む。モデルだけを調べる場合は対象索引からモデル仕様へ進む。
- 業務仕様を変える場合は、[仕様を先に記載する](docs/INDEX.md#仕様を先に記載する) に従い、文書の受入条件を定めてからテストと実装を変更する。
- 正本はフロントマターを持つ移行対象文書（`scripts/docs-okf.mts` の `TARGET_DOCS`）である。02〜08 の仕様は既存 README から案内し、OKF 検査には含めない。`discussion-log.md` と HTML 図解（`*.html`）は、ユーザーが明示した場合にのみ読む。
- 移行対象文書を変更したら `pnpm gen:docs-index` で索引を再生成し、`pnpm check:docs` を通す。生成された `index.md` は直接編集しない。
- 対象コンテキストで Entity、VO、Primitive、Identifier を追加・改名・削除したら、同じ PR で対応する用語集を更新し、`pnpm gen:docs-index` と `pnpm check` を実行する。対象と分類は [docs/INDEX.md](docs/INDEX.md#用語集と型の同期) を参照する。

## コマンド出力

- 出力は対象を絞り、対応コマンドは `rtk` で圧縮する。生出力が必要なら `rtk proxy` を使い、検証はワークスペースの `pnpm` コマンドを使う。例外・計測時は [RTK 共通ルール](.agents/rules/rtk-rules.md) の該当節を読む。

## Git・コミット

- 作業前に `git status`・`git diff` で既存のユーザー変更を確認し、依頼された作業範囲と区別する。`git checkout --` / `git reset --hard` / `git clean` 等で既存変更を消去したりエラーを隠蔽したりしない。
- `git push` はユーザーから明示的に依頼・承認された場合、または個別に作業開始を依頼された Issue / サブ Issue の作業ブランチを PR 提出・更新する場合に実行する。push 前に `pnpm check` と対象ブランチを確認し、`git push <remote> <branch>` のように対象を明示する。
- PR のマージ（`gh pr merge` 等）はユーザーから明示的に依頼・承認された場合にのみ実行する。通常の Issue 対応やレビュー修正では PR 作成・push・CI 確認・返信までにとどめ、マージはユーザーへ委ねる。
- コミット実行前、またはコミットメッセージの作成・修正（案のみを含む）を行う前に、必ず `dev-workflow` 経由でコミット手順・レビュー手順を適用する。メッセージは **Conventional Commits 1.0.0 形式で、説明を日本語** にする。
