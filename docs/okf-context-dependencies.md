# OKF移行に向けた領域間の依存方向の設計

親 Issue #589 の準備3（[#592](https://github.com/SatohaCC/pharmacy-domain/issues/592)）の成果物です。02〜08 を移行対象へ入れる前に、文書の `sources` が領域をまたぐ場合の許可方向と、既存検査への段階的な編入手順を定めます。`01-organization` が他領域に依存しない制約と型ごとの `sources` 規則は維持し、`ALLOWED_CONTEXT_DEPENDENCIES` への実運用追加・02〜08 の文書移行・アプリの依存変更は範囲外です。

## 読み方

- `sources` の方向は「参照する側→参照される側」です。許可するのは下流→上流のみとし、上流側は下流の文書を `sources` に入れません。
- 本文中の関連リンク（ナビゲーション）や業務フロー上の言及は `sources` ではありません。検査が見るのはフロントマターの `sources` だけです。
- 型ごとの規則（`Glossary` は `Glossary` のみ、`DomainContract` は `Glossary` のみ等）は維持します。

## 領域ごとの許可する直接参照先

| 領域 | 許可する直接参照先 | 向きの読み方 | 根拠となる文書 |
| --- | --- | --- | --- |
| 01-organization | なし | 最上流の共通基盤。他領域を参照しない | `ALLOWED_CONTEXT_DEPENDENCIES` の現行値 `[]` |
| 02-reference | なし（02内の相互参照は可） | 業務領域間の最上流。01・04・06への関連リンクはナビゲーションで `sources` にしない | 照合手順は業務フロー記述に留める |
| 03-patient-coverage | 02 | JANコード・成分名コード体系を根拠に参照する | `patient.md` 併用薬プロファイル |
| 04-prescription-dispensing | 02、03 | YJ・GS1・調剤単位・包装単位のコード体系（02）、患者対応づけ・患者スナップショット（03） | `dispensing.md`、`reception-entry.md` |
| 05-pharmaceutical-care | 01、03、04 | 利用認可・AC-A05連携（01 `tenant-access`）、頭書き追記（03 `patient`）、イベントの処方調剤根拠（04 `prescription`・`prescription-review`） | `care-event.md`、`medication-history.md` |
| 06-home-care | 01、02、03、05 | 店舗概念（01 `store`）、在宅協力薬局（02 `external-parties`）、要介護認定連動（03 `coverage`）、訪問指導連携（05） | `home-care.md` |
| 07-reimbursement-billing | 01、02、03、04、05、06 | 届出状態の入力（01 `facility-compliance`）、薬価・コード体系（02）、資格スナップショット（03）、調剤実績（04）、承認済み薬歴（05）、在宅訪問（06） | `reimbursement.md`、`payment.md` |
| 08-inventory-retail | 01、02、03、04、05、07 | 販売資格者ガード（01 `staff`）、調剤単位・外部関係者（02）、調剤払出イベント（04）、患者ID紐づけ（03）、麻薬帳簿の件数一致（05）、精算伝票構造（07 `payment`） | `inventory.md`、`retail.md` |

02・03・04 の01概念への言及（資格の前提条件等）は運用時の前提・関連に留め、`sources` にしません。03・04の04・06・05・07への言及（原記載分離・イベント立上げ・算定へ渡す等）は業務フロー連携であり、`sources` にしません。

全体順序は 01 > 02 > 03 > 04 > 05 > 06 > 07 > 08 で、すべての辺が上流向きのため循環しません。

## 双方向に見える受け渡しの整理

- **03↔04（患者対応づけ／処方箋原記載）**: `04→03` のみ許可します。患者対応づけの根拠は03の患者概念に置き、03側の原記載分離の記述は業務フロー・関連に留めて `sources` に入れません。
- **04↔05（受付イベント立上げ／処方調剤根拠）**: `05→04` のみ許可します。受付がイベントを立ち上げる手順は04側の業務フロー記述に留め、イベント概念の根拠は04の処方・調剤記録に置きます。
- **08↔04（供給不足の双方向連携）**: `08→04` のみ許可します。共有契約（供給不安対応記録）は上流の04側に置き、08はイベント連携として参照します。
- **07↔08（精算伝票／請求明細）**: `08→07` のみ許可します。精算伝票の構造は07の `payment` が定義し、08は請求明細の受渡しとして参照します。07側の物販への言及は関連に留めます。
- **02↔06（在宅協力薬局）**: `06→02` のみ許可します。連携区分の定義は02の `external-parties` に置き、06は概念の利用として参照します。

## 後続の領域追加時の編入手順（AC-03）

1. **`ALLOWED_CONTEXT_DEPENDENCIES` に対象領域のエントリを追加する。** 下流→上流のみ。許可例: `"08-inventory-retail": ["01-organization", "02-reference", "03-patient-coverage", "04-prescription-dispensing", "05-pharmaceutical-care", "07-reimbursement-billing"]`。拒否例: 03の文書が `sources` で04の文書を参照しているのに03のエントリに `04-prescription-dispensing` がない場合、`sources の参照 docs/pharmacy/04-prescription-dispensing/prescription.md（領域 04-prescription-dispensing）は領域 03-patient-coverage から許可されていません` になる。なお現行の方向検査は方向スコープ文書が起点の場合のみ適用されるため、03文書を起点とする拒否が効くのはスコープ拡張後である。
2. **移行文書を対象登録（`TARGET_DOCS`）する。** フロントマターの `type`・`status`・`sources` を必須化し、型ごとの規則を守る。
3. **索引を生成する。** `pnpm gen:docs-index` で `pharmacy/*/index.md` を再生成し、必要に応じて `docs/INDEX.md` の手書き参照を更新する。
4. **検査する。** `pnpm check:docs` → `pnpm check` の順に通す。

注意: 現行の方向検査は、起点が方向スコープ文書（`01-organization` 配下・共通語彙）の場合のみ適用されます。02〜08文書を起点とする検査の有効化（スコープ拡張）は本設計の範囲外とし、移行計画（#594）での判断事項として引き継ぎます。現行の `pnpm check:docs` は通過を維持します。
