# リンター化判断ゲート（`lint-review-hook.mts`）

このリポジトリでは `.agents/hooks.json` と `scripts/lint-review-hook.mts` により、`git commit` 実行前にコードレビューとリンター化判断レビューの確認済みマーカーが必須になっている。

## トークン節約の原則

- 参照するのは **ステージ済み差分（`git diff --cached`）** と **集計済みサマリー（`.cache/lint-review/failure-summary.md`）** のみとする。
- `.cache/agent-failures/*.jsonl` の生ログや会話トランスクリプト全文は読み込まない。

## 失敗記録の仕組み（実装中の運用）

- **自動記録**: `PostToolUse` フックが `run_command` / `edit_file` / `write_file` の失敗を自動記録する（`exit status 1` 等の簡略エラー時はトランスクリプトの対象ステップから具体的なエラー行を抽出し、コマンド表記の違いを吸収してエラー原因ごとに集約する）。失敗傾向の定期集計は `pnpm eval:agent`（`--strict` で再発しきい値超過を検知）で確認できる。
- **明示記録（任意）**: ツールエラーにならない手戻り（レビュー指摘での修正、バックグラウンド実行の失敗、ロジックの見直し等）で再発防止を検討したいものは、実装中に以下で記録できる：

  ```powershell
  node scripts/lint-review-hook.mts record-failure --reason "<原因>" --target "<対象ファイルやコマンド>"
  ```

- コードレビュー指摘による手戻りのうち今後の再発防止でリンター化を検討したいものも、`record-failure` で記録してから判断へ進む。

## リンター化判断レビューと確認済みマークの手順

コードの品質や規約違反を再発させないため、可能な限りリンターで機械的に縛れるかを確認する。一方で、ルール化・静的判定が難しい内容まで無理に縛らず、判断結果のみを残してそのままコミットへ進む。

1. **差分と 2 回以上の失敗記録を確認する**
   - `git diff --cached` で前回コミットからの変更内容を確認する。
   - `.cache/lint-review/failure-summary.md` を読み、実装中に 2 回以上繰り返された失敗パターンを確認する。
   - ネットワーク断・OS 権限エラー・一時的なプロセス競合などの環境要因、および単発のタイポはリンター候補から除外する。
2. **リンターで縛れるか 3 条件で判定する**
   - **静的判定性**: AST・import グラフ・型・命名・設定値だけで機械的に判定できるか。
   - **低誤検知**: 偽陽性が少なく、`biome-ignore` や `# noqa` などの抑制コメントを増やさずに済むか。
   - **費用対効果**: 実装・維持コストに対して今後の再発防止効果が見合うか。
3. **リンター化できる場合の優先順位**
   1. **Biome 設定**（`frontend/biome.json` の推奨ルール追加、`noRestrictedImports`、`noRestrictedGlobals`）
   2. **Ruff 設定**（`backend/pyproject.toml` のルール追加、`TID251` 禁止 API 追加）
   3. **`import-linter` 契約**（`backend/pyproject.toml` の `layers` / `forbidden` 契約）
   4. **Biome GritQL プラグイン**（`frontend/config/*.grit` によるプロジェクト固有 AST 制限）
   5. **軽量検査スクリプト**（`scripts/check-*.mts` + ルート `package.json` の `check` 組み込み）
   - 数行の設定追記で済むものはこの場で追加・`pnpm check` 確認のうえ `git add` する。
   - 大規模な独自リンター実装が必要な場合は、その場で無理に抱え込まず別 Issue / タスク候補として報告し、今回の変更自体はそのままコミットする。
4. **ルール化できない場合**
   - 文脈依存の設計判断、自然言語表現、テストケースの網羅性など静的に縛れない項目は無理にリンター化せず、判断理由だけ整理してそのままコミットを進める。
5. **確認完了をマークする**
   - 追加変更があればステージ（`git add`）したうえで、以下を実行して確認済みマーカーを記録する：

     ```powershell
     node scripts/lint-review-hook.mts mark-reviewed --note "<判断結果の要約>"
     ```

   - `PreToolUse` フックはコマンド実行前に評価されるため、`mark-reviewed` と `git commit` を同一コマンドで連結せず、別々のコマンドとして順に実行する。
   - フックで一時停止された場合は、コードレビューと上記確認・`mark-reviewed` 完了後に元の `git commit` を再実行する。
   - `mark-reviewed` は既定でステージ済み差分だけを確認済みにする。`git add && git commit` や `git commit -a`、パス指定コミットのように未ステージ・未追跡も含めてコミットする場合は、全体差分（`git diff HEAD` と未追跡ファイル）を確認したうえで `mark-reviewed --scope full` を明示する。
