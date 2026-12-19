# tenant-access 仕様と実装のずれ検出試行の記録

親 Issue #589 の準備2（[#591](https://github.com/SatohaCC/pharmacy-domain/issues/591)）の試行結果です。01-organization の tenant-access で、認可・状態遷移・拒否時エラーコードを各2件（計6件）選び、契約表による照合を本命、コード・テスト参照を補助、LLM レビューを比較対象として試しました。

## 契約表（AC-01）

| ID | 分類 | 仕様引用 | 期待する振る舞い | テスト参照 |
| --- | --- | --- | --- | --- |
| A1 | 認可 | `tenant-access.md`「最後の有効な1名に対する権限剥奪・降格・アカウント停止は拒否する」 | 最後の法人管理者の降格・権限剥奪・アカウント停止を拒否する | `test_tenant_corp_viewer_api.py::test_last_corporation_admin_protection_on_demote_revoke_and_deactivate`（409 `LAST_CORPORATION_ADMIN_PROTECTED` を検証済み） |
| A2 | 認可 | `tenant-access.md`「作成・更新・削除・権限変更系操作はすべて拒否する」 | 法人一般者は管理情報の閲覧専用で変更系操作をすべて拒否される | `test_tenant_corp_viewer_api.py::test_corp_viewer_read_only_care_isolation_and_tenant_boundary`（変更系403拒否を検証済み） |
| S1 | 状態遷移 | `tenant-access.md`「オプションが無効または未契約の場合、その店舗はログイン後の選択対象から外し、店舗画面・API への直接アクセスも拒否する」 | 閲覧オプション無効の閉店・休止店舗は選択対象外かつ直接アクセス拒否 | `test_tenant_store_access_api.py::test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards` |
| S2 | 状態遷移 | `tenant-access.md`「別の店舗を開いた後に再ログインすると、最後に利用を記録できた店舗へ戻る」 | 再ログイン時は最後に利用を記録できた店舗へ自動復帰する | `test_tenant_store_access_api.py::test_last_store_visit_is_account_specific_and_rechecks_access`（他法人店舗の記録要求は403を検証済み） |
| E1 | エラーコード | `error_message_design_policy.md`「リソースの存在有無を推測させない」 | 他テナントの操作は存在秘匿で404に統一する | `test_staff_api.py::test_staff_lifecycle_and_tenant_boundary`（他テナント→404、権限外→403を検証済み） |
| E2 | エラーコード | `staff.md`「同一時点において1店舗につき1名専任とし、同一店舗への複数人・重複期間の就任もブロックする」 | 管理薬剤師の重複就任は409で拒否する | `test_staff_api.py::test_appointment_enforces_single_managing_pharmacist_per_store`（重複就任の409を検証済み） |

実装参照は各テストが対象 API 経由で検証しているため、テスト参照が実装到達の証拠を兼ねます。個別の実装ファイル特定は試行範囲外とし、未検証範囲に残します。

## 試行結果（AC-02）

試行データは [`scripts/tenant-access-pilot-fixtures.json`](../scripts/tenant-access-pilot-fixtures.json) の6件です。一致データ（仕様引用そのまま）と、期待記述だけを一箇所ずらした変異データ（例: 「拒否する」→「許可する」）を用意しました。再試行手順は `pnpm trial:tenant-access-pilot` を実行することです。

| 方式 | 母数 | 検出 | 見逃し | 誤検知 |
| --- | --- | --- | --- | --- |
| M1 契約表照合（逐語一致） | 6件＋変異6件 | 6/6 | 0/6 | 0/6 |
| M2 コード・テスト参照解決 | 6件 | 6/6 | 0/6 | 0/6 |
| M3 LLMレビュー（目視照合） | 12件（一致6＋変異6） | 6/6 | 0/6 | 0/6（参考値） |

母数は M1 が一致6件・変異6件、M2 が一致6件、M3 が一致6件＋変異6件の12件です。M1・M2 はスクリプトで機械的に数え、結果は `判定: 合格` で再現します。M3 は参照テストの主張を実読して一致／変異を判定しました。M3 の数値は実施者が正解を知る条件での参考値とし、正式な測定は第三者レビュー時に再実施します。変異が原文と同一の不正フィクスチャはスクリプトが拒否すること（INV-T1 の反証）を単体テストで確認しています。

## 比較と準備6への採否判断（AC-03）

| 観点 | M1 契約表 | M2 参照解決 | M3 LLMレビュー |
| --- | --- | --- | --- |
| 作業量 | 低（引用の転記のみ） | 低（テスト名の記録のみ） | 高（6件×2種の実読） |
| 検出範囲 | 逐語のずれのみ | 参照切れのみ | 意味のずれまで届く場合がある |
| 誤検知 | 0/6 | 0/6 | 0/6（参考値） |
| 再現性 | 完全（スクリプト） | 完全（スクリプト） | なし（実施者依存） |

採用判断の根拠（採用基準: 誤検知ゼロ、見逃しは契約表で拾える範囲）:

- 準備6（#595）には M1＋M2 の機械検査を採用します。誤検知ゼロを確認し、見逃しは逐語一致と参照解決で拾える範囲に限ります。
- M3（LLMレビュー）は準備6の完了条件に含めません。再現性がなく工数が高いためです。
- 行間や意図の読み違いといった意味的ずれは本手順の対象外とします。02〜08 への一般化は準備6で扱います。

関連する検査は通過しました。`pnpm test:scripts`（試行スクリプトの単体テスト9件）、参照した既存テスト6件の対象実行、`pnpm check:docs` は通過済みです。`pnpm check` 全体は PR 提出前に確認します。

## 試行範囲と未検証範囲

- 試行範囲: 上表6件の対応付け、3方式の比較、採否判断の記録。
- 未検証範囲: 監査ログ・AssumeRole・料金系エラーコード等の他論点、個別実装ファイルの特定、M3 の第三者による測定、02〜08 への一般化（準備6の作業）。
