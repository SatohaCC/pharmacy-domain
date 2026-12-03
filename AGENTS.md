# プロジェクトの作業ルール

このリポジトリで作業するときは、対象に応じて以下の規約を読む。

- コメント・docstring: [.agents/rules/coding-style.md](.agents/rules/coding-style.md)
- Backend: [.agents/rules/backend-architecture.md](.agents/rules/backend-architecture.md)
- 認可・テナント分離・機密データ・ドメイン不変条件: [.agents/rules/security-by-design.md](.agents/rules/security-by-design.md)
- Frontend の依存方向（`frontend/src/app/`・`frontend/src/features/` を含む）と共有 UI: [.agents/rules/frontend-shared-ui.md](.agents/rules/frontend-shared-ui.md)
- Frontend の App Router・レイアウト契約・URL 状態同期（`frontend/src/app/`・`frontend/src/features/`）: [.agents/rules/frontend-app-router.md](.agents/rules/frontend-app-router.md)

`frontend/` を変更する場合は、その配下の `AGENTS.md` も読む。

## 作業の入口（`dev-workflow` Skill への一元化）

このリポジトリでの複数工程・変更を伴う開発作業は、着手時に必ず **[dev-workflow Skill](.agents/skills/dev-workflow/SKILL.md)** を入口として読み、依頼内容に応じて適切な Skill とプロジェクト固有手順を呼び分ける。依頼内容から対象 Skill が明らかな場合は、`dev-workflow/SKILL.md` と対象 Skill を**同一ターンで並列読込**する。

- **単発依頼のショートカット**:
  - プロジェクト固有手順が不要な読み取り・案作成のみの単発依頼（既存 Issue の要約のみ、コミットメッセージ案の作成のみ、単発の設計相談など）は、`dev-workflow/SKILL.md` を経由せず該当 Skill のみを直接読んでよい。
  - プロジェクト固有手順が必要な単発依頼（または直接個別 Skill を開いた場合）は、対象 Skill と以下の該当リファレンスを**同一ターンで並列読込**する。
    - Issue 起票・分割 / PR 運用 / レビュー前提規約・静的検査: [.agents/skills/dev-workflow/references/project-context.md](.agents/skills/dev-workflow/references/project-context.md)
    - テスト・E2E・Storybook 検証手順: [.agents/skills/dev-workflow/references/verification.md](.agents/skills/dev-workflow/references/verification.md)
    - コミット前リンター化判断（`lint-review-hook.mts`）: [.agents/skills/dev-workflow/references/lint-review-gate.md](.agents/skills/dev-workflow/references/lint-review-gate.md)
    - スウォーム並列運用・計測ファースト調査: [.agents/skills/dev-workflow/references/swarm-playbook.md](.agents/skills/dev-workflow/references/swarm-playbook.md)
- 該当する依頼では、何のためにどの Skill を使うかを着手時の進捗メッセージで短く伝える。

## ワーカー向け実行契約（並列作業・検証の共通ルール）

- **確認不要で実行できる主要検証コマンド**:
  - 静的検査一式: `pnpm check`
  - テスト一式: `pnpm test`（個別: `pnpm test:backend` / `pnpm test:frontend` / `pnpm test:scripts`）
  - ブラウザ・UI 検証: `pnpm test:e2e` / `pnpm test:storybook`
  - `backend/` 配下の単発実行（`pytest` / `ruff` / `mypy` 等）では `uv run` を使わず、`pnpm -C backend exec ...` を使う。
- **並列作業時の編集境界（Ownership）**:
  - 原則 `backend/`・`frontend/`・`scripts/` で担当を分離する。
  - 共有ファイル（`frontend/src/shared/lib/api/schema.d.ts`、`backend/migrations/`、`package.json`、`AGENTS.md`、`.agents/`、`docs/` の正本仕様）は同時編集せず、コーディネーターの調整または `@verifier` 確認のもとで単独担当が更新する。
- **完了報告の基準（Done means）**:
  - 担当範囲の検証コマンドが通過していること（未実行・未確認の項目は理由付きで明示する）。
  - すべての主張・指摘にリポジトリ相対パスと 1-based 行番号を添え、要約は 15 行以内に収めること。
  - 並列作業や独立レビューが必要な変更は `@verifier`（[.agents/agents/verifier.md](.agents/agents/verifier.md)）の確認を通すこと。
- **禁止事項（Never）**:
  - `.env*` や秘密情報の編集・出力。
  - 未計測の数値や未実行結果の推測・捏造（未計測なら「未計測」と明記する）。
  - 担当範囲外ファイルの無断書き換え。

## 開発・Issue・PR 運用の原則

- 開発作業は Issue で追跡する。作業が 1 単位ならその Issue で実装・検証・PR を行う。個別に完了・レビューできる作業が複数ある場合は、作業単位でサブ Issue に分け、それぞれの PR を提出する。すでに対象のサブ Issue がある場合は再利用する。
- 開発依頼には、このリポジトリでの Issue の起票、分割時の親子の紐付け、作業単位ごとの PR 作成を含む。
- GitHub Issue を新規起票する直前に、該当する `.github/ISSUE_TEMPLATE/*.yml` を開き、本文の必須項目と適用する既定ラベルを確認する。起票後は GitHub 上の本文とラベルを確認する。直接の起票依頼と開発作業に伴う起票の両方に適用する。
- 要求分析から Issue を分解したら、担当する受入条件とテストケース案を実装前に確認する。詳しい手順は dev-workflow を参照する。
- 個別に作業単位（Issue / サブ Issue）の着手を依頼された場合は、各単位の実装・検証・コミットが完了し次第、追加の承認を待たずに作業ブランチを push し、対応する PR を提出する。PR 作成後と PR ブランチへの追加 push 後に CI の結果を確認する。
- PR レビュー対応を依頼された場合、または PR 提出・更新時に対応対象のレビュー指摘を確認した場合は、対象の指摘ごとに対応結果を GitHub に返信し、投稿を確認してから完了を報告する。返信できない指摘は、指摘の URL と理由を報告する。

## Git・コミット

- 作業前に `git status`・`git diff` で既存のユーザー変更を確認し、依頼された作業範囲と区別する。`git checkout --` / `git reset --hard` / `git clean` 等で既存変更を消去したりエラーを隠蔽したりしない。
- `git push` はユーザーから明示的に依頼・承認された場合、または個別に作業開始を依頼された Issue / サブ Issue の作業ブランチを PR 提出・更新する場合に実行する。push 前に `pnpm check` と対象ブランチを確認し、`git push <remote> <branch>` のように対象を明示する。
- コミット実行前、またはコミットメッセージの作成・修正（案のみを含む）を行う前に、必ず `dev-workflow` 経由でコミット手順・レビュー手順を適用する。メッセージは **Conventional Commits 1.0.0 形式で、説明を日本語** にする。
