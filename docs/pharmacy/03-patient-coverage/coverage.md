---
type: DomainModel
title: 保険・公費等
description: 患者の医療保険・公費等の受給資格と資格確認の扱いを定義する。
status: stable
sources:
  - resource: glossary.md
    title: 患者・受給資格の用語集
references:
  - hoken-chouzai-rikai-r8
  - hoken-chouzai-checklist-r7
  - seikyu-kisei-yoryo-r8
  - rece-denpyo-tebiki-chouzai-r8-10
  - reden-code-shiyou-chouzai-r8-06
  - jahis-shohousen-2d-26-101-v111
  - online-eligibility-vendor-guide
  - myna-shikakukakuninsho-2026-08
  - online-eligibility-madoguchi-guide
  - online-eligibility-terminal-req-r8-05
  - kouhi-online-eligibility-r8
  - kougakuryouyouhi-annai-h30
  - kougakuryouyouhi-minaoshi-r8-08
  - kougakuryouyouhi-gairai-qa-hiyousha
  - iryouhi-jikofutan-wariai
---

# 保険・公費等

## 責務と基本方針

患者が受ける調剤・薬学的管理・在宅医療における**費用負担の条件（医療保険・公費負担医療・介護保険・労災・自賠責・自費等）**と、その**資格確認結果・有効期間**を管理する。療養の給付を受ける資格の確認は保険薬局の義務である（出典: [hoken-chouzai-rikai-r8](reference:hoken-chouzai-rikai-r8) Ⅰ.1 p.3・Ⅲ.1(1)ア p.15）（薬担規則第3条〔e-Gov法令参照〕）。

- **決定（2026-12-20）［処方箋原記載との分離］**: 処方箋に記載された保険者番号・記号・番号等の文字列は「原記載」として [処方箋](../04-prescription-dispensing/prescription.md) に保持し、実際に資格確認した「有効な資格情報」を本領域で管理する。両者に差異がある場合は確認要（不整合）として検知する。
- **決定（2026-12-20）［時点による適用判定］**: 資格には必ず有効期間（開始日・終了日）を持たせ、**調剤実施日（または訪問実施日）時点**で有効な資格組み合わせを算定領域へ渡す。月跨ぎや資格喪失後の遡及変更でも、過去の実施時点の資格を参照できるようにする。

**決定（2026-12-20）［介護保険資格の包含］**: 介護保険資格は `InsuranceCoverage` に含め、要介護度は03受給資格側に置く。

**決定（2026-12-20）［負担割合・限度額はオンライン資格確認の結果を正とする］**: 負担割合・限度額はオンライン資格確認の結果を正とし、自前判定は例外・説明用に限定する（理由: 負担割合・限度額区分の原典条文が未取得でも、根拠の弱い判定ロジックを仕様に固定せずに進めるため。見直し議論中の区分値を固定値としてハードコードせず、年齢・所得区分による割合はマスタとして保持する）。割合の目安は、未就学2割・70歳未満3割・70〜74歳2割（現役並み3割）・75歳以上1割（一定所得以上2割、現役並み3割）である（出典: [iryouhi-jikofutan-wariai](reference:iryouhi-jikofutan-wariai) p.1-2, p.4）（出典: [kougakuryouyouhi-minaoshi-r8-08](reference:kougakuryouyouhi-minaoshi-r8-08) p.4-5）（健康保険法第74条、高齢者の医療の確保に関する法律第67条、国民健康保険法第42条〔e-Gov法令参照〕）。

```mermaid
flowchart LR
    P[患者] --> M[医療保険・介護保険資格]
    P --> K[公費負担医療受給資格]
    M --> C[資格確認結果<br/>オン資/確認書/処方箋照合]
    K --> C
    C -->|調剤日時点の有効条件| B[算定・請求領域へ受け渡し]
```

## 管理する概念

| 概念 | 主な情報 | 設計上のポイント |
| --- | --- | --- |
| 保険資格 (`InsuranceCoverage`) | 患者ID、保険種別（社保・国保・後期高齢・介護保険・労災・自賠責等）、保険者番号（8桁/6桁）、記号・番号・枝番（2桁）、**被保険者・被扶養者の別（本人/家族区分：調剤録の通知記載事項・明細書欄）**、**職務上の事由（別表9コード：非該当時は記録省略）**、**一部負担金区分・年齢所得区分特記（未就学者 `6歳` / 高齢受給者・後期高齢一般・低所得 `高一` / 7割給付 `高7` / 8割給付 `高8` / 9割給付 `高9`）**、適用期間 | 個人単位で識別し、レセ電（`RE` 特記事項・`HO` レコード等）および負担金計算に直結。介護保険（居宅療養管理指導・要支援/要介護度）も併せて管理 （出典: [hoken-chouzai-rikai-r8](reference:hoken-chouzai-rikai-r8) p.3, p.18）（出典: [hoken-chouzai-checklist-r7](reference:hoken-chouzai-checklist-r7) p.7）（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.92-95, p.302, p.309）（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) p.14-15, p.21-22, p.124-126）（出典: [jahis-shohousen-2d-26-101-v111](reference:jahis-shohousen-2d-26-101-v111) 表3-16〜3-21 p.12-13）（出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) p.11-12, p.31, p.58） |
| 公費資格 (`PublicExpenseCoverage`) | 患者ID、法別番号（2桁）、公費負担者番号（8桁）、受給者番号（7桁以内の数字）、自己負担上限額・適用区分、**優先順位（第1〜第4公費、`KO` 記録順）**、適用期間 | 複数公費の併用順序や疾患限定（難病・小児慢性・自立支援等）の条件を保持。公費法別番号一覧は記載要領別添2別表1を原典とし重複登録しない。**決定（2026-12-20）［地方単独助成のマスタ化］**: 地方単独医療費助成は自治体別要綱が原典で全国一律資料が無いため、自治体マスタを設定可能にする （出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.88-89, p.94・別添2別表1 p.309-311）（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第4章 p.18-19・別表5・20 p.124, p.133）（出典: [jahis-shohousen-2d-26-101-v111](reference:jahis-shohousen-2d-26-101-v111) 表3-22〜3-25 p.14）（出典: [kouhi-online-eligibility-r8](reference:kouhi-online-eligibility-r8) p.2-3, p.10-11, p.13） |
| 限度額・特例情報 (`CopaymentLimit`) | 限度額適用認定区分、特定疾病療養受療証、高齢受給者証区分、**窓口負担額区分（`MF` レコード用：数字2バイト固定）**、適用期間 | 窓口負担の上限計算および月途中資格喪失時のレセプト振替・分割対象判定に利用。限度額適用認定は月途中交付でも月の初めにさかのぼって適用され、薬局では同一医療機関の処方箋分のみ合算される（出典: [kougakuryouyouhi-gairai-qa-hiyousha](reference:kougakuryouyouhi-gairai-qa-hiyousha) 問4・問10 p.2-3, p.5-6）。令和8年8月診療分からは年間上限が導入され、所得区分は令和9年8月から細分化される（出典: [kougakuryouyouhi-minaoshi-r8-08](reference:kougakuryouyouhi-minaoshi-r8-08) p.1-2, p.4-5）。**決定（2026-12-20）［限度額情報の期間保持］**: 限度額・特例情報は適用期間を持って保持する （出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) p.3, p.13, p.32, p.60）（出典: [kougakuryouyouhi-annai-h30](reference:kougakuryouyouhi-annai-h30) p.3-5, p.14）（出典: [kougakuryouyouhi-minaoshi-r8-08](reference:kougakuryouyouhi-minaoshi-r8-08) p.1-2, p.4-5）（出典: [kougakuryouyouhi-gairai-qa-hiyousha](reference:kougakuryouyouhi-gairai-qa-hiyousha) p.1-3, p.5-7）（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第7章 p.24-25・別表23 p.133） |
| 資格確認記録 (`EligibilityVerification`) | 対象資格、**負担者種別・確認区分（一次請求 `SN` は別表20・21、資格確認補正データ `SN` は別表6・7。例 `02` 変更なし / `03` 確認不能等）**、確認方法（マイナ保険証・資格確認書・目視確認。災害時医療情報閲覧は確認方法ではなく閲覧情報の区分）、確認日時、確認者、確認後の保険者番号・記号・番号・枝番・受給者番号（`SN` レコード用）、**取得した薬剤情報・特定健診・診療情報の参照ID**、処方箋記載との一致/不一致結果 | 「未確認」「不一致」のまま確定請求へ進めないための根拠および `SN` レコード出力・オン資閲覧証跡。**決定（2026-12-20）［請求ガード］**: 未確認・不一致のまま確定請求へ進めない （出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第5章 p.21-22・別表20-21 p.133・第3章3(2) p.16-17）（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) 第1章2(2)イ(ア)b p.26・別表6-7 p.50）（出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) p.7-8, p.11, p.27-28, p.62）（出典: [myna-shikakukakuninsho-2026-08](reference:myna-shikakukakuninsho-2026-08) p.2, p.17, p.19, p.22-24）（出典: [online-eligibility-madoguchi-guide](reference:online-eligibility-madoguchi-guide) p.5-7, p.16）（出典: [online-eligibility-terminal-req-r8-05](reference:online-eligibility-terminal-req-r8-05) p.2-5） |
| 資格適用セット (`CoverageSnapshot`) | 受付・調剤日時点で使用すると確定した保険＋公費の組み合わせ、**当月来局日スロット（`JD` レコード用：1日〜31日の受付区分マッピング）**、適用理由（自費切り替え等含む） | 後日の資格喪失や訂正があっても当時の適用判断を追跡し、月途中の資格変更時に `HO`/`SN`/`JD` を新旧分離できるようにする。**決定（2026-12-20）［スナップショット構造］**: 資格適用セットは確定セットとして保持する （出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第6章 p.23・別表22 p.133）（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) p.20, p.26, p.51） |

## モデル上のルール

- **記号・番号のレセ電フォーマット制約と省略ルール（`HO` / `SN`）**:
  - 保険者証の記号と番号の間や内部にスペース・中点（・）・ハイフン等を含めない（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第3章2(3)(4) p.14・第5章2(4)-(8) p.21-22）（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.94）（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) p.26）（出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) p.58）。記号・番号は双方とも単一モードとし、一次請求と資格確認補正データで省略ルールが異なる点に注意する。記号に含まれる**丸数字（例：「港②」）は「港（２）」のように全角括弧＋数字へ変換**する。
  - 記号と番号の合計バイト数は38バイト（全角19文字）以内とし、番号は英数モードまたは漢字モードの単一モード（混在不可）で保持・検証する。（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第3章2(3)(4) p.14・第5章2(4)-(8) p.21-22）（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.94）。
  - **後期高齢者医療の場合**: 記号および枝番が存在しないため、`HO` の記号ならびに `SN` の記号・枝番を**必ず省略**する。（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第3章2(3)(4) p.14・第5章2(4)-(8) p.21-22）（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.94）。
  - **公費負担医療の場合**: `SN` の記号・番号・枝番を省略し、`受給者番号`（7桁）のみを記録する（逆に負担者種別が医療保険等の場合は `SN` の受給者番号を省略する）。また電子資格確認対象外の場合は `SN` の枝番を省略する。（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第3章2(3)(4) p.14・第5章2(4)-(8) p.21-22）（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.94）。
- **窓口負担額区分（`MF`）の常時保持**: `MF` レコード（窓口負担額区分）は任意項目であるが、未記録の場合は月途中の資格喪失が確認されたレセプトに係る「レセプト振替・分割」の対象外（基準点数以下を除く）となるため、原則として常時記録する（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) 第7章2 p.24）（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) 別表8コード020 p.51）。**決定（2026-12-20）［`MF` 常時記録］**: `MF` は任意項目だが原則として常時記録する。
- **決定（2026-12-20）［非破壊履歴管理と同一月内資格変更検知］**: オンライン資格確認等で保険者の変更が判明しても、過去の資格レコードを上書き消去せず、旧資格に終了日を設定して新資格を追加する。同一月内に保険資格が切り替わった場合は、算定・請求領域での**レセプト分割（振替）トリガー**として通知・参照できるようにする（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.92）（出典: [kougakuryouyouhi-gairai-qa-hiyousha](reference:kougakuryouyouhi-gairai-qa-hiyousha) 問14 p.7）。
- **オンライン資格確認（マイナ保険証・資格確認書ベース）と処方箋記載の照合**: 令和6年12月2日に健康保険証の新規発行が停止し、令和7年12月1日に従来の健康保険証の有効期限が満了したため、マイナ保険証および資格確認書に基づく確認フローを前提とする（出典: [myna-shikakukakuninsho-2026-08](reference:myna-shikakukakuninsho-2026-08) p.2, p.19, p.22-23）（出典: [online-eligibility-madoguchi-guide](reference:online-eligibility-madoguchi-guide) p.5-7）（出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) p.3, p.31, p.58-59）。オンライン資格確認で取得した最新資格と処方箋記載の保険情報が異なる場合（転職による保険証切替直後など）、自動上書きせず差異を明示し、確認済み資格を適用セットとして記録する。**決定（2026-12-20）［オン資照合の自動上書き禁止］**: オンライン資格確認の結果で既存資格を自動上書きしない。
- **公費対象外の切り分け**: 処方箋内に「公費対象疾患の薬剤」と「対象外の薬剤」が混在する場合や、公費適用外の自費項目（容器代・選定療養・交通費等）が発生する場合は、算定側で明細単位に適用を切り分けられるよう公費の適用条件を明示する（出典: [seikyu-kisei-yoryo-r8](reference:seikyu-kisei-yoryo-r8) p.88-89）（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) p.19）。**決定（2026-12-20）［明細単位の切り分け］**: 公費適用は明細単位に切り分けられるよう条件を明示する。
- **在宅における医療保険と介護保険の優先**: 要介護・要支援認定を受けている患者の訪問薬剤管理指導は原則として介護保険（居宅療養管理指導費）が優先されるため、介護保険被保険者証の資格・認定有効期間も本領域で管理し、[在宅](../06-home-care/home-care.md) へ渡す（出典: [hoken-chouzai-rikai-r8](reference:hoken-chouzai-rikai-r8) p.37, p.90-91）（健康保険法第55条第3項・介護調整告示〔e-Gov法令参照〕）。
- **資格喪失・返戻への耐性**: 調剤後に資格喪失が判明し返戻となった場合、当時の `CoverageSnapshot` を維持したまま、訂正後の資格で再請求できるよう履歴を保持する（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) p.28, p.49, p.51）。**決定（2026-12-20）［返戻耐性と履歴保持］**: 資格喪失・返戻時も当時の適用セットと履歴を保持する。

## 他領域との受け渡し

- **レセコン入力・受付へ**: 患者特定後の資格確認ステータス（有効・期限切れ・不一致）を提供する。
- **在宅へ**: 要介護認定の有無・有効期間（介護保険優先判定の根拠）を提供する。
- **算定・会計・請求へ**: 実施日時点で有効と確認された保険・公費・負担割合・上限情報の確定セットを渡す。

関連: [患者](patient.md)、[処方箋](../04-prescription-dispensing/prescription.md)、[レセコン入力・連携](../04-prescription-dispensing/reception-entry.md)、[在宅](../06-home-care/home-care.md)。

## 法令参照（Web原典）と未入手資料の代替範囲

PDF配布のない法令はmanifest（`docs/reference/*.pdf` 専用）へ登録せず、e-Gov法令検索の条文を原典とする。

| 法令 | 引用条文 | 用途 |
| --- | --- | --- |
| 健康保険法 | 第55条第3項、第74条 | 介護保険との給付調整、一部負担割合 |
| 高齢者の医療の確保に関する法律 | 第67条 | 一部負担割合 |
| 国民健康保険法 | 第42条 | 一部負担割合 |
| 保険薬局及び保険薬剤師療養担当規則（薬担規則） | 第3条 | 資格確認義務 |
| 介護保険法 | （居宅療養管理指導の給付調整） | 医療保険と介護保険の優先 |

| 未入手資料 | 状態 | 代替範囲 |
| --- | --- | --- |
| オンライン資格確認等システム外部インターフェイス仕様書 | 未入手（医療機関等ONS限定公開・ベンダアカウント要） | （出典: [online-eligibility-vendor-guide](reference:online-eligibility-vendor-guide) 機能・連携フロー・項目概要）および（出典: [rece-denpyo-tebiki-chouzai-r8-10](reference:rece-denpyo-tebiki-chouzai-r8-10) `RE`/`HO`/`KO`/`SN`/`JD`/`MF` 記録条件）（出典: [reden-code-shiyou-chouzai-r8-06](reference:reden-code-shiyou-chouzai-r8-06) 同左）で設計し、詳細電文はONS登録後に確定する |
| 高額療養費の外来現物給付化に関するQ&A（国民健康保険・後期高齢者医療） | 厚生労働省Web原典（事務連絡、PDF版は未特定） | 被用者版（出典: [kougakuryouyouhi-gairai-qa-hiyousha](reference:kougakuryouyouhi-gairai-qa-hiyousha)）を登録済みとし、国保・後期分はWeb原典（https://www.mhlw.go.jp/web/t_doc?dataId=00tb7901&dataType=1&pageNo=1）で裏付ける。PDF版を特定できたらmanifestへ追加登録する |
| 地方単独医療費助成 | 全国一律資料なし | 自治体別要綱が原典のため自治体マスタを設定可能とする設計判断として明記 |
| NSIPS仕様書 | 未入手（加盟必須） | 決定事項4に従い仮想仕様・設計判断として明記 |
