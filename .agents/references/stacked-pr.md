# Stacked PR・依存 PR の運用手順

未マージの先行 PR に依存する場合だけスタック化する。各層で Issue 起票・`ready` 判定・着手承認を済ませる。4 層以上は承認時に層数と理由を伝える。下層へのレビュー指摘修正は全上層へのマージ同期と CI 再実行を連鎖させるため、各層は PR 提出前に独立レビュー（OKF 正本仕様文書を含む）を完了しておく。

各層のマージ直前確認・チェック状態の判定・未解決スレッドの照合・競合解消後の再検証・1 件ごとの再評価と最終報告は、通常 PR と共通の判断基準として [project-context.md](../project-context.md#通常-pr-のマージ直前確認) 以下に集約する。本書は依存関係に固有の同期・ベース付け替え手順だけを定め、共通基準の文言は重複記載しない。

## ネイティブスタック（`github/gh-stack`）

1. `gh --version` で 2.90.0 以上、`git --version` で 2.36 以上、`gh extension list` で `github/gh-stack` を確認する。導入する場合は `gh extension install github/gh-stack` を使う。
2. 承認済みの各ブランチを直下のブランチから作り、各 PR をそのブランチ向けに提出する。`gh stack link <PR1> <PR2> [<PR3> ...] --remote origin` のように**既存スタックの全 PR 番号を下から順にすべて列挙して**登録・更新する（3 層目以降の追加時に 2 PR のみ指定すると、下層 PR の削除扱いとなり exit 5 で失敗する）。確認には GitHub のスタック表示、またはローカル追跡済みなら `gh stack view --json` を使う。
3. 先行層の変更は直下から順に `git merge --no-commit` で取り込み、振り返りと検証を済ませてコミットし、通常の push で同期する。公開済み履歴を force-push する同期は使わない。GitHub が線形履歴を求めてマージを拒否し、通常のマージで解消できない場合は、マージ済みの層がないうちにネイティブ登録を解除し、手作業スタックへ切り替える。既にマージ済みの層があって登録解除できない場合は、その時点で止める。
4. `main` の保護ルールは全層に適用される。最下層の CI とレビュー、`mergeable: clean` を確認して `gh stack merge <最下層PR番号> --yes --merge` を実行する。各層のマージ直前確認は [project-context.md](../project-context.md#通常-pr-のマージ直前確認) の共通基準（対象・最新ベース・現在の head・CI・レビュー・未解決スレッド）に従い、チェック状態の分類と未解決スレッドの照合は [project-context.md](../project-context.md#チェック状態の判定と未解決スレッドの照合) に従う。`gh stack merge` は下層マージ時に次層へ同期コミットを反映して CI を再実行する（直後は `UNKNOWN` / `UNSTABLE` になる）ため、sleep ポーリングはせず、次の層のベースが `main` に切り替わったことと新ヘッドの CI 全通過・`mergeable: clean`・レビュー・`Closes #番号` を確認して同じ手順を繰り返す。競合を解消した層は、[project-context.md](../project-context.md#同一-issue-の複数-pr-突合と競合解消後の再検証) のとおり差分再確認・必要なレビュー・再検証・push 後 CI 確認を経てからマージする。最終層で残り 1 PR となりスタックが自動解消されたために `gh stack merge` がスタック外エラーを返した場合のみ、`base=main`・`CLEAN`・CI 全通過を確認したうえで `gh pr merge <PR番号> --merge` を使ってよい。全層の処理が終わったら [project-context.md](../project-context.md#順次マージの再評価と最終報告) の最終報告（マージ結果・残件・未検証事項）を整理する。
5. エージェントは引数なしの `view`、`submit`、`init`、`merge` や、`modify`、`switch` の対話 UI を起動しない。ネイティブスタックで `gh pr merge` は使わない。

## 手作業スタックへのフォールバック

前提ツールが未導入、または GitHub 側でスタック機能が使えない場合は、PR 本文に「手作業スタック」と理由、先行 PR、ベース付け替えと Issue 閉鎖の確認担当を記録する。

- 先行 PR と後続 PR を順にマージするときは、必ず既定ブランチ（`main`）をベースとする PR に切り替えてからマージする（旧作業ブランチ向けのままマージしない）。
- Stacked PR の履歴整合を保つためマージ方式は通常のマージコミット（`--merge`）を使い、1 件マージするごとに次の PR のベースを `main` へ切り替え、`mergeable: clean`・CI 全通過・PR 本文の `Closes #番号` 確定を確認してから次をマージする。確認項目の分類と未解決スレッドの照合は [project-context.md](../project-context.md#チェック状態の判定と未解決スレッドの照合) の共通基準に従い、競合を解消した層は [project-context.md](../project-context.md#同一-issue-の複数-pr-突合と競合解消後の再検証) のとおり差分再確認・必要なレビュー・再検証・push 後 CI 確認を経てからマージする。全層の処理が終わったら [project-context.md](../project-context.md#順次マージの再評価と最終報告) の最終報告（マージ結果・残件・未検証事項）を整理する。
- マージ完了後は対象 Issue が `closed` になっているか確認し、親 Issue は配下の全サブ Issue が `main` へ反映・クローズされたことを確認してから閉じる。
