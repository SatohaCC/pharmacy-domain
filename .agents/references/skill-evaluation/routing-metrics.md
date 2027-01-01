# Issue Router の工程配分を計測する

## 目的と境界

工程ごとの実行時間、待機、再試行、レビュー指摘を同じ定義で手作業集計し、モデル配分を比べる材料にする。固定8題の採点結果やCIの所要時間とは別の記録であり、実行モデルの優劣を単独で証明しない。常駐収集や追加の有料APIは使わない。

実データには短い識別子と判断に必要なメタデータだけを記録する。会話全文、個人情報、秘密、内部スレッドURLは記録しない。公開用の資料・例では実際のIssue番号や記録を使わず、架空のIDと値を使う。

## 記録単位

### 試行

比較する一つの作業単位を試行とし、次を記録する。

| 項目 | 記録内容 |
| --- | --- |
| 試行ID | 匿名の一意なID。例 `EX-01` |
| Issue・難易度・範囲 | 実データでは対応するIssue、難易度、対象範囲。公開例では架空値に置き換える |
| 入力・基準版 | Issue本文または入力の版、基準SHA |
| 手順版 | 使用したSkill版と、`routing.json` を読み込んだGitコミットSHA（別管理なら設定内容のハッシュ） |
| 環境 | 比較に関係する実行環境と設定 |
| 全体の開始・終了 | 同じ時計・タイムゾーンの時刻。未取得は `不明` |
| 終了状態 | 成功、失敗、中断など。途中終了を成功扱いしない |

### 工程実行

一つの委譲・実行ごとに一行記録する。並列実行も別の行にする。

| 項目 | 記録内容 |
| --- | --- |
| 試行ID・工程・実行番号 | 試行と工程（design、red、implementation、review 等）を結び付ける一意な番号 |
| 指定モデル・実行モデル | ルーティング設定と実際に動いたモデルを分ける。実行モデルを取得できなければ `不明` とし、指定モデルで補わない |
| 推論設定 | 指定値と取得できた実行時の値。取得不能は `不明` |
| 開始・終了 | 同じ時計・タイムゾーンで記録する。未取得の時刻から時間を推定しない |
| 状態・再試行元 | 成功、失敗、中断等。再試行は新しい実行番号を付け、直前の実行番号へ結び付ける |

親の待機時間とCIは工程実行に加算せず、別の区間として記録する。CIは実行範囲と結果、待機は待った理由と時間だけを記す。

### レビュー指摘

指摘は原因ごとに一つの匿名IDを付け、初検出とその後のイベントを追記する。各IDの初検出は相互排他的に分類する。最初のレビューで見つかった原因は「初回レビュー初検出」、後続レビューで初めて見つかった別原因は「再確認時新規初検出」、提出後に初めて見つかった原因は「提出後初検出」とする。同じ原因が未解消のまま再確認で見つかったものは別の「残存イベント」、解消を確認した後に再び現れたものは別の「再発イベント」として数える。再確認のたびに同じ原因を新しい固有指摘や新規初検出として数えない。コメント本文や内部URLは保存せず、ACと原因を短く分類する。

## 時間と指摘の集計

- **経過時間** = 試行の終了時刻 − 開始時刻。親の作業・子実行・待機・CIを含む全体の壁時計時間。
- **子実行合計** = 各工程実行の終了時刻 − 開始時刻を合計する。並列実行の重なりも含む。
- **子実行稼働区間** = 子実行の時間区間を重複なく合併した長さ。
- **重複時間** = 子実行合計 − 子実行稼働区間。並列実行で重なった分であり、経過時間へ再加算しない。
- **待機時間・CI時間** = 個別に記録した区間の合計。子実行合計に含めない。
- **固有指摘数** = 異なる原因IDの数。初回レビュー初検出、再確認時新規初検出、提出後初検出の件数と、残存・再発イベント数は別に示し、同じ原因を固有数へ重複加算しない。

開始または終了時刻が欠けた区間の時間は `不明` とする。未確認の時間、実行モデル、設定をゼロ・成功・指定値に置き換えない。欠損件数も集計に併記する。

## 比較の手順

1. 同じ題材・Issue条件・難易度・対象範囲・入力版・基準SHA・Skill版・実行環境を揃える。
2. `routing.json` の版を記録し、モデルの工程配分以外の設定（工程条件、`reviewMaxRounds`、`checkCommand` 等）を揃える。推論設定も揃え、モデル別の都合で異なる設定が必要ならその差を明記する。配分だけを変えた比較にならない差があれば、モデル配分の効果と結論しない。
3. 変更するのはモデルの工程配分だけにし、各工程の実行回数・再試行・完了状態を記録する。単発の試行だけで一般化せず、可能なら同じ条件で複数回行う。
4. 経過、子実行合計、稼働区間、待機、CI、失敗・再試行、固有指摘、各初検出分類、残存・再発を同じ定義で並べる。欠損や未評価はそのまま示す。
5. 難易度、Skill版、題材、環境などに差がある場合は別群にする。比較群がない、条件差がある、記録が不完全な場合は記述的な結果だけを示し、モデル配分だけの効果や優劣を結論しない。

## 記入テンプレート

```text
Trial
- id:
- issue / difficulty / scope:
- input version / base SHA:
- Skill version / routing.json commit SHA or content hash:
- environment:
- start / end / outcome:

Execution rows
- trial id / stage / run number:
- assigned model / executed model:
- assigned reasoning setting / executed reasoning setting:
- start / end / status / retry of:

Wait and CI intervals
- trial id / kind / start / end / result:

Finding events
- finding id / AC and short cause category:
- first detection (initial-review first, later-review new first, post-submission first):
- later event (remaining, recurrence; repeat for each event):
- event time / resolved state:

Aggregation
- elapsed / child execution total / child active union / overlap:
- wait / CI / failed runs / retries:
- unique findings / initial-review first / later-review new first / post-submission first / remaining events / recurrence events:
- missing values and counts:
```
