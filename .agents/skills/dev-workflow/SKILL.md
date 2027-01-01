---
name: dev-workflow
description: このリポジトリでの開発作業、Issue 参照・起票・分割、要求分析・テスト設計、コードレビュー、コミット、PR 提出・レビュー対応の唯一の入口として使う。依頼内容や工程に応じて各 Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。
---

# 開発ワークフロー（唯一の入口）

この Skill は開発・レビュー・Issue/PR 運用のオーケストレーターである。該当する Skill と運用手順（`.agents/project-context.md` 等）を呼び分ける。

- 対象 Skill が明らかな場合は本ファイルと対象 Skill を同一ターンで並列読込する。運用手順不要の読み取り・要約・案作成のみの単発依頼（例: 既存 Issue 要約 → [github-issue-workflow](../github-issue-workflow/SKILL.md) のみ）は対象 Skill のみを参照してよく、`agent-delegation.md` や `.agents/project-context.md` / `.agents/verification.md` の読込は不要とする。運用手順が必要な単発依頼は対象 Skill と `.agents/project-context.md` / `.agents/verification.md` を並列読込する。複数工程を伴う通常開発では本ファイルを入口として [agent-delegation.md](../../references/agent-delegation.md) および工程別・変更領域別の Skill と必要なリファレンスを参照する。
- 着手時は、何のためにどの Skill を使うかを進捗メッセージで短く伝える。
- **読み込みの差分化**: 鮮度 OK な調査パック・設計メモがある工程では、確定済み範囲の Skill・リファレンス・対象ファイルを再読込せず、未決と差分に関係するものだけを読む。委譲時は引き継ぎ文脈を Issue コメントの URL と未決一覧に絞り、確定済み内容の再調査・再掲を求めない。

## 入口ゲート（停止条件）

変更を伴う依頼は、先に以下のゲートを判定する。

1. **例外（Issue 不要）**: 読み取り調査・質問回答・差分レビューのみ、またはユーザーが「Issue 不要で直接やって」と明示した場合は Issue 不要（後者は着手承認も兼ねゲート 4 免除）。
2. **要望・気づき（実装の明示依頼なし）**: Issue 起票と [issue-refinement](../issue-refinement/SKILL.md) による精査（`refining` → `ready`）で**停止**し、実装へ進まない。
3. **実装依頼**: 対応 Issue がなければ先に起票・精査する。既存 Issue（番号・URL 指定）があれば使う。
4. **着手前の承認ゲート**: 依頼を受けた時点の Issue 状態と依頼種別（実装着手か起票・精査のみか）を記録し、その時点の状態をラベル更新後も保持する。実装着手依頼で、受領時点で着手に必要なラベル（`ready`、`complexity:high` ではさらに `split:checked`）が揃い、依存が解決済みなら承認済みとみなす。受領時点で必要なラベルが不足し、精査で一式が揃った場合は、`ready` が新たに付いたかどうかにかかわらず、判定結果（未決ゼロ・AC・範囲外・INV 発動判定。分割時は親子 URL・ケース案を含む）を提示して着手承認を得る。起票・精査のみの依頼では、`ready` にしても実装へ進まない。未決がある場合はそこで終了せず、下記「未決の解消」で人に選択肢を表示して解決し、条件を満たした後に承認を得る。

## ラベル運用と精査正本

- 難易度（`complexity:*`）・種別ラベルは [github-issue-workflow](../github-issue-workflow/SKILL.md#難易度ラベルの判定と付与) と `.agents/project-context.md` に従う。
- `refining` ↔ `ready` の遷移条件と差し戻し手順は [issue-refinement](../issue-refinement/SKILL.md#ラベル遷移と差し戻しルール) を正本とする。

## 着手前チェック（事前調査・分割。工程 2〜4 のゲート）

設計・Red に進む前に以下を 1 回実施し、結果を対象 Issue のコメント（調査パック・精査記録）へ記録する。新しい正本は作らず、事前調査は [pre-impl-research](../pre-impl-research/SKILL.md)、分割基準は [github-issue-workflow](../github-issue-workflow/SKILL.md#サブ-issue-に切り出す基準)、`split:checked` の付与条件は [issue-refinement](../issue-refinement/SKILL.md#ラベル遷移と差し戻しルール) を正本とする。チェックで不足が見つかっても差し戻しで終了せず、不足分をその場で補って再チェックする。`ready` と（対象なら）`split:checked` が揃い、入口ゲートの承認を得たら、以降の工程 5〜10 は工程ごとに再承認を求めず PR 提出まで順次進める。途中で新たな未決・分割必要・想定外の保護領域変更が判明した場合は、その工程で止まらず本節の解消手順へ戻る。

調査パックは既存フォーマットを使い、AC ごとに現状の根拠・要求との差・影響する呼び出し元と再利用候補・既存テストの保証範囲と不足・検証経路・残る判断を記録する。公開入口が必要な AC で見つからない場合は検索範囲と到達性の不足を示す。「検索した範囲で該当なし」と「未確認（理由）」、テストを読んだ事実と実行結果を区別する。調査結果を提出できることと設計へ進めることを分け、必須情報を取得できない場合は確認済みにせず、該当 AC と不足理由を依頼者・精査担当（委譲時は親スレッド）へ返す。

### 未決の解消（人に選択肢を表示する）

- 振る舞いに影響する未決が残る場合は、未決ごとに「論点・選択肢 2〜3 件（推奨を明示）・各案が AC と範囲へ与える影響」を表示し、人の選択を得る。表示には利用可能な質問 UI（構造化入力）を使い、委譲工程で判明した未決は担当が独断で決めず、親が表示する。
- 選択結果は Issue 本文・AC・関係する仕様正本へ反映し、選択と理由を Issue コメントへ記録する。反映後に AC・INV 発動判定・難易度・変更ファイル見積もり・分割判定を再チェックし、新たな未決が出たら同じ手順を繰り返す。
- 未決ゼロと型別終了条件の充足を確認したら `ready` へ遷移させる。回答が得られない場合、選択肢で決着しない場合、外部の承認権限が必要な場合は、残る未決を明示して停止する。推測で既定案を採用しない。

### 事前調査チェック

既存の調査パックがある場合は作り直さず、鮮度検証から始める。

- **鮮度**: パックの base ref / 完全 SHA と現行 base の差分パスを確認し、記録済み関連ファイルに加えて差分で追加・変更された呼び出し元、共有依存、テスト、検証設定への影響を調べる。SHA が異なるだけで陳腐化とせず、関連影響がなければ再利用する。Issue 本文は LF 正規化 SHA-256 等の版識別子を比較し、同じ本文なら更新時刻だけで変更と断定しない。コメントのみの追加、本文の調査 URL 追記だけ、無関係な base 更新も、業務条件と関連箇所が変わらないと確認できれば再利用する。
  - 本文の版が変わった場合は AC / INV 要点との内容差を照合し、変更された AC と共有影響箇所だけ補う。関連ファイル・追加された呼び出し元・共有依存・検証設定が変わった場合も、その差分が影響する AC・呼び出し元・テスト・検証経路だけを再調査する。
  - 旧形式、base SHA または本文の版が不明なパックは、編集履歴・現行ファイルから確認できる情報を補う。差分を特定できない範囲や取得できない必須情報は未確認として明記し、確認済み扱いしない。
- **内容**: Issue URL、base ref / 完全 SHA、本文の版、対象 AC・INV の前提と期待結果、実際に開いた関連ファイル（パスと行番号）、類似実装 1〜2 件、横断 grep による呼び出し元と既存テスト、AC ごとの根拠・ギャップ・影響・検証経路・残る判断が既存の調査パック形式で揃っているかを確認する。実行予定と実測、未確認と該当なしを分け、未確認には理由を記す。
- **再利用と着手条件の分離**: パック再利用は ready / split:checked、依存解決、着手承認の代わりにならない。ラベル・依存・承認は毎回別に確認し、変化があれば調査再実施とは分けて判定する。
- **局所修正で調査省略**: 調査パック URL を要求せず、省略理由・確認済み前提・検証方法を設計メモへ記録し、その設計メモのコメント URL を後段の引き継ぎ先にする。
- **停止条件**: 振る舞いに影響する未決、想定外の公開契約・保護領域（`domain/`・認証/認可・DB マイグレーション）への変更、解消できない依存が見つかった場合は、設計・Red へ進まず「未決の解消」へ回す。解消手順でも決着しない場合のみ、精査（`refining`）に留めて停止する。

### 分割チェック

- **判定項目**: ①一つの成果として説明できるか。②各成果を独立に完了判定・受入できるか。③一つの PR の差分と検証結果だけでレビュー・マージできるか。④`changed_files_estimate` と `complexity_rationale` が実態と矛盾せず、先行作業・依存関係が明記されているか。
- **`split:checked` がない場合（`complexity:high` の実装単位 Issue）**: 保留や差し戻しで終了せず、事前調査チェックを自動で実施する。調査パックを Issue コメントへ記録し、本文からコメントと分割結論を参照できる状態にし、分割チェックと未決ゼロを確認できた場合は `ready` と `split:checked` を揃える。受領時点でこの組み合わせが不足していた場合は、追加したラベルにかかわらず入口ゲートの着手承認を待ってから次工程へ進む。
- **分割不要**: 根拠を 1〜3 行で記録する。
- **分割必要**: 親 Issue に全体の目的と AC を置き、サブ Issue を作成または再利用して担当 AC・成果物・検証方法・依存関係を記す。分割先の各 Issue で本チェックを再実施し、着手対象の Issue から次工程へ進む。分割が完了するまで設計・Red は開始しない。設計工程で新たに分割が必要と判明した場合も、Red 作成前に本節へ戻す。
- **判定不能**: 根拠が不足する場合は「未決の解消」へ回し、推測で分割不要にしない。

## 依頼タイプ別の入口（単発・部分依頼）

| 依頼内容 | 呼び出す Skill | 併せて参照するリポジトリ情報 |
| --- | --- | --- |
| docs整備・OKF移行 | [docs-maintenance](../docs-maintenance/SKILL.md) | `docs/INDEX.md` |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集同期 | [domain-glossary-sync](../domain-glossary-sync/SKILL.md) | `docs/INDEX.md`、`pnpm gen:docs-index`、`pnpm check:docs-glossary` |
| Issue の参照・要約・進捗確認 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | — |
| Issue の下書き・起票・分割 | [github-issue-workflow](../github-issue-workflow/SKILL.md) | `.agents/project-context.md` |
| Issue の対話精査（`refining` → `ready`） | [issue-refinement](../issue-refinement/SKILL.md) | [work_item.yml](../../../.github/ISSUE_TEMPLATE/work_item.yml) |
| 要求分析・仕様化・AC精査・変更影響分析 | [requirements-management](../requirements-management/SKILL.md) | 既存の正本・仕様・関連 Issue |
| 事前調査後の AC 別テスト設計・Red 作成 | [test-design](../test-design/SKILL.md) | 担当 AC、業務例、調査・設計記録、`.agents/verification.md` |
| E2E テスト設計・Playwright 実装・ブラウザ検証 | [e2e-testing](../e2e-testing/SKILL.md) | `.agents/verification.md` |
| 実装前の事前調査パック作成（読み取り専用） | [pre-impl-research](../pre-impl-research/SKILL.md) | 対象 Issue・下の Skill 選択表 |
| TDD の Red（失敗テスト）作成 | [test-design](../test-design/SKILL.md) | 対象 Issue・調査パック・`.agents/verification.md` |
| TDD の Green 実装・検証・証跡（テスト改変禁止） | [tdd-green-impl](../tdd-green-impl/SKILL.md) | 対象 Issue・設計メモ・Red 結果・領域 Skill |
| 差分の独立コードレビューのみ | [code-review](../code-review/SKILL.md) | `.agents/project-context.md` |
| コミットメッセージ案の作成・修正のみ | [git-commit](../git-commit/SKILL.md) | ステージ済み差分・変更内容 |
| Git コミットの実行 | [code-review](../code-review/SKILL.md) → [git-commit](../git-commit/SKILL.md) | — |
| PR レビュー指摘の確認・対応・返信 | [github-pr-review-response](../github-pr-review-response/SKILL.md) | 対象 PR 番号・リポジトリ |
| PR のマージ（単独・複数・依存あり） | [github-pr-review-response](../github-pr-review-response/SKILL.md)（未解決指摘がある場合） | 通常 PR は [project-context.md](../../project-context.md) の「PR 提出・Stacked PR・CI 確認の手順」、依存 PR は [stacked-pr.md](../../references/stacked-pr.md) |

T3 Code で `issue-router` の利用を明示された場合のみ、[issue-router](../issue-router/SKILL.md) の「委譲前の基準固定」に従う。親の checkout と対象の版が異なる場合も、取得した base の同一 SHA から本手順・issue-router・routing.json を読み、経路を照合してから `delegate_task` で委譲する。取得失敗・版の不一致・設定不足では委譲しない。委譲された各担当は以下の標準工程のうち指定された範囲を実行する。

## 標準開発フロー（着手〜PR）

工程の用語・入力・確定事項・引き継ぎは [agent-delegation の共通工程表](../../references/agent-delegation.md#用語と工程間の受け渡し) を参照する。個別の判定条件、担当、記録先は本 Skill とリンク先 Skill を正本とする。

モデル分担と工程間の引き継ぎは [agent-delegation.md](../../references/agent-delegation.md) に従う。

1. **要求分析・仕様確認（上位モデル）**: [requirements-management](../requirements-management/SKILL.md) で目的・範囲・制約・観測可能な AC・未決事項を整理する。認可・テナント境界・機密・ドメイン不変条件は許可・拒否時の結果を AC に含める。業務仕様を変える場合は [仕様を先に記載する](../../../docs/INDEX.md#仕様を先に記載する) 手順に従う。
2. **Issue 準備・精査（上位モデル）**: [github-issue-workflow](../github-issue-workflow/SKILL.md) と [project-context.md](../../project-context.md) に従い、1 作業単位＝1 Issue（複数なら親＋サブ Issue）を用意する。「着手前チェック」を実施し、未決は人に選択肢を表示して解消したうえで [issue-refinement](../issue-refinement/SKILL.md) に従い `refining` から `ready` へ進める。`complexity:high` で `split:checked` がない場合は、事前調査と分割チェックを自動で実施し、条件を満たせば `ready` 遷移と同時に付与する。
3. **業務例と着手承認（上位モデル）**: [issue-refinement](../issue-refinement/SKILL.md) に沿って AC ごとに前提・操作・期待する観測結果を業務例として整理し、承認時に示す。ここでは技術的な検証入口・テストレベル・必要データ・既存テスト再利用を決めず、入口ゲートに従い `ready` 判定を提示して着手承認を得る。
4. **事前調査（軽量モデル可）**: [pre-impl-research](../pre-impl-research/SKILL.md) に沿って読み取り専用で調査し、影響範囲・類似実装・検証経路を引き継ぐ。「着手前チェック」の事前調査チェックを通し、既存パックがある場合は鮮度検証と不足分の再調査のみとする。`split:checked` がない `complexity:high` では本工程を省略せず、調査パックの記録まで実施する。局所修正では、チェック項目のすべてが差分から自明な場合に限り、省略理由を 1 行記録して省略できる。
5. **実装設計（旧称「最小設計」、上位モデル）**: [requirements-management](../requirements-management/SKILL.md) と変更領域の Skill に沿って、変更境界・実装方針・AC とテストの対応を定める。調査結果を踏まえ、技術的な検証入口・テストレベル・必要データ・既存テスト再利用の可否もここで決める。調査パックがある場合、設計メモはパックとの差分だけを記録する（未決の確定、パックから変える点と理由、分割チェックの判定を覆す場合の理由、AC とテスト対応の差分）。局所修正で調査を省略する場合は、省略理由・確認済み前提・検証方法を設計メモへ記録し、そのコメント URL を後段の引き継ぎ先にする（調査パック URL を要求しない）。責務・関数・モジュールの移動・削除や呼び出し経路の切替を伴う変更で設計時に変更先が確定した場合、または事前調査を省略・未確認が残る場合は、[pre-impl-research](../pre-impl-research/SKILL.md) 手順 4 のモック・fixture・DI 差し替え照合を補完して実装設計メモへ記録する。パックで確定済みの切り分け・型一覧・ギャップは再掲せず、パックのコメント URL の参照で済ませる。**既存データ・設定との互換** と **可視性**（権限なし・別店舗・認証再確認中に一覧・検索・キャッシュから漏れないか）は、保存形式・認可・一覧/検索/キャッシュに触れる変更でのみ 1 行ずつ確認して記録し、Issue やパックで対象外と判定済みなら再掲しない。記録先は **対象 Issue のコメントのみ** とし（チャット出力のみ・リポジトリ内ファイル保存での引き継ぎは不可）、次の担当へ渡す成果物と参照先の詳細は [agent-delegation.md](../../references/agent-delegation.md) を正本とする。設計工程ではコードとテストを書かず、判断が固まったら工程 6 へ渡す。
   - **共通最低条件と終了条件**: Issue・調査記録・設計メモを合わせ、変える範囲と維持する条件、方針と重要な選択理由、各 AC の検証入口と観測結果を特定できること。既に確定した事実は参照で済ませる。Red 担当が入力と期待結果を推測せずテストを作れ、Green 担当に新たな業務・契約判断が残らない状態を終了条件とする。未決や不足が合否に影響する場合は推測で埋めず、要求精査または設計へ戻す。
   - **変更の影響に応じた深さ**: 後から選び直すと他の担当・公開契約・保存データに影響する判断は設計で確定する。通常変更では、該当する責務配置・入出力・境界・失敗時の挙動を定める。振る舞いに影響しない局所変数や非公開関数の分割などは実装担当に残し、文字数の一律上限は設けない。局所的な表示文言なら対象・維持条件・確認操作を短く記す。通常変更の #974 型なら API と UI の責務、薬剤×用法の行単位、同一用法内の薬剤名順、比較対象と空値時の扱いを確定し、C→B の入力で B→C を期待するなど順序違反を識別する条件を渡す。高リスクの #975 型なら再送と明示的な再処理の違い、公開入口、権限別の可視性、失敗後に保存する状態、二重反映防止と原子性を該当箇所で定める。
   - **高リスク観点と再判定**: 不変条件、状態遷移、競合・原子性、移行・互換・復旧と選択理由は該当する場合だけ記録する。難易度ラベルが低くても、保護領域への波及や見積もり外の変更が判明したら着手前チェックへ戻して範囲・難易度・分割を再判定する。
   - **担当交代と設計変更**: 設計担当が Issue コメントに設計メモを一度記録し、Red/Green の担当交代はその URL を参照する。設計判断の変更が必要になったら設計へ戻し、元メモを黙って上書きせず、元 URL と変更理由を示す追補を Issue コメントに残す。業務判断の変更は Issue 精査へ戻す。
6. **Red テスト実装・コミット（上位モデル。設計とは別担当）**: [test-design](../test-design/SKILL.md) に従って、Issue の業務例と設計メモで合意済みの検証方針から Red テストを作成し、期待した理由で失敗することを確認する。委譲する場合は設計担当とは別の担当・新規コンテキストとし、設計メモのコメント URL と、存在する場合だけ調査パックの URL を引き継ぐ。調査省略時は省略理由・確認済み前提・検証方法が設計メモに記録されていることを確認し、設計メモだけを参照する。**Red 担当は設計メモを新規作成・再投稿・上書きせず、AC と技術的検証方針の対応が不足する場合は設計担当へ戻す。**ただし軽量レーン対象（`complexity:trivial` / `complexity:low` かつ保護領域外）では、委譲を分ける固定費が削減分を上回るため、設計担当が設計メモの記録後に続けて Red まで実施してよい。同一担当が続ける場合も、設計メモを記録してから Red に入り、Red の手戻りで設計判断を変える必要が出たら自分で書き換えず設計へ差し戻す。境界テストは既存の契約検査（import-linter・既存チェッカー・既存の境界テスト）を優先して不足分だけを足し、新規ヘルパーは複数ケースで再利用する場合に限る。アプリの挙動を変更しない作業で Red が該当しない場合は、その理由と代わりの検証を記録する（ただし公開契約が変わらない内部移動・削除・呼び出し経路の切替でも、[test-design](../test-design/SKILL.md#実装移動削除呼び出し経路切替時の既存モックfixturedi-確認) の既存テスト差し替え照合と要追随箇所の更新は Green 前に確認・実施し省略しない）。1 Issue＝1 worktree とし、Issue 専用の worktree を用意してその中で `main`（依存 PR がある場合は先行ブランチ）から作業ブランチを切る。以降の工程は同一 worktree 内で順次進め、別 Issue の worktree は使わない。Red の中間コミットは意図的な失敗テストを含むため、[git-commit](../git-commit/SKILL.md) の前提のうちテスト通過とコミット前レビューを例外として免除し、ステージ内容確認と Conventional Commits 1.0.0（日本語）のみを適用する（独立レビューは工程9で累計差分として実施する）。工程別にコミット権限が指定されている場合は、指定された工程へ引き渡す。
7. **Green 実装（下位モデル可）**: [tdd-green-impl](../tdd-green-impl/SKILL.md) と変更領域の Skill に従い、Red を再現してから実装する。既存テスト・Red は改変しない。テスト失敗が続くなど下位モデルが詰まった場合は、上位モデルにエスカレーションするか、停止して報告する。Red の変更・削除が必要な場合は上位担当へ返し、[project-context.md の「Red の変更」](../../project-context.md#red-の変更) に従い対応 Issue に記録する。
8. **検証・振り返りチェック（実装担当。Green を担当した下位モデルも可）**:
   - [verification.md](../../verification.md)（利用者経路をまたぐ場合は [e2e-testing](../e2e-testing/SKILL.md)）に沿って検証し、確認できない条件と理由を残す。移行対象文書またはドメイン型（Entity・VO・Primitive・Identifier）を追加・改名・削除した場合は、[domain-glossary-sync](../domain-glossary-sync/SKILL.md)・[docs-maintenance](../docs-maintenance/SKILL.md) および AGENTS.md に従って用語集を更新し、`pnpm gen:docs-index`・`pnpm check:docs-glossary`・`pnpm check:docs` を実行する。
   - `git status`・差分と `pnpm check` 通過を確認し（再利用・再検査の条件は [push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) に従い、成功時の対象ツリー ID・実行条件を記録する）、実装者の振り返りチェック（[code-review](../code-review/SKILL.md#独立レビュー前の振り返りチェック)）を [PULL_REQUEST_TEMPLATE.md](../../../.github/PULL_REQUEST_TEMPLATE.md) 形式で記録する。
9. **レビュー・コミット（レビューは設計・実装と別主体の上位モデルまたは独立レビュワー。コミットは実装担当）**:
   - ステージ済み差分を [code-review](../code-review/SKILL.md) に渡す。独立レビューの要否は [code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で対象差分全体から判定し、判定と根拠を記録する（難易度ラベルだけでは自己レビューを許可しない）。自己レビュー可または目視確認可の場合のみ独立レビューを省略（自己レビュー／目視確認）し、自己レビューの場合も差分・反証・検証の確認を残す（事前調査の省略可否は下の軽量レーンの対象定義に従う。push 前の全量 `pnpm check` は軽量レーンでも省略不可）。工程6に独立レビュー未実施の Red 中間コミットがある場合は、ステージ済み差分に加え、Red テストと契約骨格を含む累計差分（例: ベースブランチとの分岐点からステージ済みの状態までの差分）も渡す。Blocking 修正後は再ステージ・再検証し、同じレビュワーで再確認する。
   - [git-commit](../git-commit/SKILL.md) に従い Conventional Commits 1.0.0（日本語）でコミットする。
10. **PR 提出・CI/レビュー対応（上位モデル）**: 1 作業単位＝1 PR（依存 PR 時は [stacked-pr.md](../../references/stacked-pr.md)）。PR 本文の初版、AC 別結果・一意の証拠 ID、レビュー修正後の本文と現 head の同期は [project-context.md の PR 本文基準](../../project-context.md#pr-本文の-ac-別検証証拠管理) に従う。CI 確認は同ファイル、指摘ごとの返信は [github-pr-review-response](../github-pr-review-response/SKILL.md) に従う。マージを依頼された場合は、提出・CI 確認に加えて [project-context.md](../../project-context.md) のマージ直前確認・チェック状態判定・未解決スレッド照合・順次マージの再評価と最終報告に従う（依存 PR では [stacked-pr.md](../../references/stacked-pr.md) の各層手順と併用し、各層にも共通基準を適用する）。

### 軽量レーン（trivial/low・局所修正の省略条件。AC-06）

対象は `complexity:trivial` / `complexity:low` かつ保護領域外（`domain/`・認証/認可・DB マイグレーション・公開 API 契約・重要な業務仕様〈UseCase 等〉に触れない）の局所修正とする。

- **省略可**: 工程 4（事前調査。影響範囲が差分から自明で、省略理由を 1 行記録した場合）、工程 9 の独立サブエージェントレビュー（[code-review の判定（正本）](../code-review/SKILL.md#独立レビュー要否の判定正本) で自己レビュー可または目視確認可と判定した場合のみ、インライン自己レビュー／目視確認で代替する。事前調査の省略可否や設計・Red の同一担当可否とは別の判定であり、混同しない）。分割チェックは省略しない（対象が一つの成果に収まることを差分から確認し、根拠を 1 行記録する）。
- **省略不可**: push 前の全量 `pnpm check`（反復中のみ対象テスト・`pnpm check:changed` 可。文書のみを含む全 push で必須とし、`check:changed`・`check:light`・CI は代替にしない。再利用・再検査の条件は [push 前の全量検査と CI の区別](../../project-context.md#push-前の全量検査と-ci-の区別) 参照）、Red テストの作成（アプリ挙動不変の CI・設定・文書のみの変更は理由 1 行の記録で免除。工程 6 参照）、受入条件ごとの検証記録、ドメイン型変更時の用語集・索引の同 PR 更新、1 Issue＝1 PR、CI 緑。

## 規約追加時の 7 層優先判定

新しい規約や再発防止策を文章追記する前に、層 1〜6 で機械強制できないか先に判定する。

1. **層 1（形）**: 型・不変条件型・モジュール境界・AST コードモッド。
2. **層 2（静的解析）**: リンター・型検査・依存境界・未使用コード検出。
3. **層 3（テスト）**: 統合・E2E・プロパティベース・ミューテーションテスト。
4. **層 4（形式手法）**: SMT ソルバー（Z3）等による網羅検証。
5. **層 5（ランタイム）**: ガード・構造化ログ・分散トレース。
6. **層 6（CI）**: CI ゲートによる自動検知。
7. **層 7（判断）**: 上記で判定できない業務仕様・設計判断・エッジケースのみ Skill/レビューに残す（定型文縛りの手続き門番は増やさない）。

## 変更領域別の Skill 選択表（オンデマンド読込）

関係する行だけを読む。コメント・docstring の言語規約は `.agents/project-context.md` に従う。

| 対象領域・論点 | Skill または参照先 |
| --- | --- |
| Backend の変更・レビュー | [ddd-onion-bestpractices](../ddd-onion-bestpractices/SKILL.md) |
| 認可・テナント境界・機密データ・ドメイン不変条件 | [secure-by-design-ddd-review](../secure-by-design-ddd-review/SKILL.md) |
| Frontend の変更・レビュー | [frontend-development](../frontend-development/SKILL.md) |
| Material Design 3 の設計・実装・レビュー | [material-design-3](../material-design-3/SKILL.md) |
| Vercel へのデプロイ | [deploy-to-vercel](../deploy-to-vercel/SKILL.md) |
| ドメイン型（Entity・VO・Primitive・Identifier）の追加・改名・削除、用語集同期 | [domain-glossary-sync](../domain-glossary-sync/SKILL.md) |
| 追加規約・ツール（AST コードモッド、形式検証等） | `.agents/project-context.md` |
| 文体レビュー | [文体レビューの参照先](../frontend-development/references/frontend.md#文体レビュー) |

## 合意済み要求の変更・検証報告

- 合意済み AC・範囲の変更が必要なら [requirements-management の変更影響分析](../requirements-management/SKILL.md) を行い、合意後に正本・Issue・テスト・PR を更新する。
- 結果は AC ID ごとにケース・コマンド・観測結果・未確認範囲を簡潔に示し、Issue と PR の URL をペアで記載する。
