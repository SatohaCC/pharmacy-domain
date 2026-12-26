# Stacked PR・依存 PR の運用手順

未マージの先行 PR に依存する場合だけスタック化する。各層で Issue 起票・`ready` 判定・着手承認を済ませる。4 層以上は承認時に層数と理由を伝える。

## ネイティブスタック（`github/gh-stack`）

1. `gh --version` で 2.90.0 以上、`git --version` で 2.36 以上、`gh extension list` で `github/gh-stack` を確認する。導入する場合は `gh extension install github/gh-stack` を使う。
2. 承認済みの各ブランチを直下のブランチから作り、各 PR をそのブランチ向けに提出する。下から順に `gh stack link <下層PR番号> <上層PR番号> --remote origin` で登録する。確認には GitHub のスタック表示、またはローカル追跡済みなら `gh stack view --json` を使う。
3. 先行層の変更は直下から順に `git merge --no-commit` で取り込み、振り返りと検証を済ませてコミットし、通常の push で同期する。公開済み履歴を force-push する同期は使わない。GitHub が線形履歴を求めてマージを拒否し、通常のマージで解消できない場合は、マージ済みの層がないうちにネイティブ登録を解除し、手作業スタックへ切り替える。既にマージ済みの層があって登録解除できない場合は、その時点で止める。
4. `main` の保護ルールは全層に適用される。最下層の CI とレビュー、`mergeable: clean` を確認して `gh stack merge <最下層PR番号> --yes --merge` を実行する。次の層のベースが `main` に切り替わったこと、`mergeable: clean`・CI・レビュー・`Closes #番号` を確認して同じ手順を繰り返す。
5. エージェントは引数なしの `view`、`submit`、`init`、`merge` や、`modify`、`switch` の対話 UI を起動しない。ネイティブスタックで `gh pr merge` は使わない。

## 手作業スタックへのフォールバック

前提ツールが未導入、または GitHub 側でスタック機能が使えない場合は、PR 本文に「手作業スタック」と理由、先行 PR、ベース付け替えと Issue 閉鎖の確認担当を記録する。

- 先行 PR と後続 PR を順にマージするときは、必ず既定ブランチ（`main`）をベースとする PR に切り替えてからマージする（旧作業ブランチ向けのままマージしない）。
- Stacked PR の履歴整合を保つためマージ方式は通常のマージコミット（`--merge`）を使い、1 件マージするごとに次の PR のベースを `main` へ切り替え、`mergeable: clean`・CI 全通過・PR 本文の `Closes #番号` 確定を確認してから次をマージする。
- マージ完了後は対象 Issue が `closed` になっているか確認し、親 Issue は配下の全サブ Issue が `main` へ反映・クローズされたことを確認してから閉じる。
