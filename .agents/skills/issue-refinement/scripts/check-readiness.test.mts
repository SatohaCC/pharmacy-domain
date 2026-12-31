import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, test } from "node:test";
import {
  CANONICAL_INV_IDS,
  checkReadiness,
  type ReadinessInput,
  type ReadinessResult,
} from "./check-readiness.mts";

const repoRoot = path.resolve(import.meta.dirname, "../../../..");
const scriptPath = path.join(import.meta.dirname, "check-readiness.mts");

/** 診断コード一覧を取り出す補助関数。 */
function codesOf(result: ReadinessResult): string[] {
  return result.diagnostics.map((d) => d.code);
}

/** 正常な作業タスク（実装単位・mid）の標準本文を生成する。 */
function validWorkItemBody(): string {
  return [
    "### アクターと目的（解決したい業務課題・背景）",
    "精査担当が ready 付与前に機械的な漏れを検出したい。",
    "",
    "### 前提条件",
    "work_item テンプレートに従う。",
    "",
    "### 基本の流れ（具体例）",
    "- 基本-1: 精査担当が CLI を実行すると診断結果を得る。",
    "",
    "### 例外・禁止（拒否条件・境界）",
    "- 例外-1: 本文やラベルを自動変更しない。",
    "",
    "### 受入条件（AC）",
    "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
    "- [ ] AC-02（対応: 例外-1）: 読み取り専用で動作し外部変更を行わない。",
    "",
    "### INV 発動判定（記入欄）",
    "- INV-E1: 対象外（業務証跡の保存なし）",
    "- INV-E2: 対象外（業務証跡の受理なし）",
    "- INV-E3: 対象外（実績日時を扱わない）",
    "- INV-E4: 対象外（状態遷移を更新しない）",
    "- INV-E5: 対象外（一覧照会なし）",
    "- INV-E6: 対象外（監査ログ変更なし）",
    "- INV-T1: 発動（AC-01, AC-02）",
    "- INV-A1: 対象外（アプリ認可変更なし）",
    "- INV-C1: 発動（AC-01）",
    "- INV-S1: 対象外（並行書き込みなし）",
    "- INV-D1: 対象外（日付条件なし）",
    "- INV-X1: 対象外（HTTP 応答なし）",
    "",
    "### 未決事項",
    "なし",
    "",
    "### 範囲外",
    "- 意味上の要件漏れの自動判定（理由: 人の判断領域 / 境界: 構造検査のみ対象 / 後続: なし）",
    "",
    "### 技術方針・変更範囲・成果物",
    "- changed_files_estimate",
    "  - `.agents/skills/issue-refinement/scripts/check-readiness.mts`",
    "- complexity_rationale: 複数ファイルにまたがる読み取り専用検査とテストのため mid。",
    "",
    "### 親 Issue・参照先",
    "- [親 #983](https://github.com/SatohaCC/pharmacy-domain/issues/983) の AC-17",
  ].join("\n");
}

/** #974 相当（未決「なし」と INV の「精査で判定する」が併存、発動先 AC も欠落）の本文。 */
function issue974LikeBody(): string {
  return [
    "## 目的・背景",
    "過去処方マトリクスの表示を改善する。",
    "",
    "## 受入条件",
    "- [ ] AC-01: 表示列は 3 回分までとする。",
    "- [ ] AC-02: 行を用法ごとにグループ化する。",
    "",
    "## INV発動判定",
    "- INV-T1（反証テスト）: 発動。境界ケースをテストで固定する。",
    "- INV-A1（認可経路の統一）: 発動。既存認可経路を通す。",
    "- INV-C1（契約変更の横断追随）: 発動。応答形の追随を確認する。",
    "- INV-E5（件数上限）: 発動。3 回上限の境界を固定する。",
    "- その他（E1〜E4/E6/S1/D1/X1）: 精査で判定する。",
    "",
    "## 未決事項",
    "なし。",
    "",
    "## 範囲外",
    "- Panda CSS への移行。",
    "",
    "## 技術方針・参照先",
    "- changed_files_estimate: 6〜10ファイル",
    "- complexity_rationale: API応答変更と表示変更を伴うため mid。",
  ].join("\n");
}

/** #975 相当（INV-E2・E4 の個別判定が欠落、発動先 AC も欠落）の本文。 */
function issue975LikeBody(): string {
  return [
    "## 目的・背景",
    "NSIPS 取込の仮構造を導入する。",
    "",
    "## 受入条件",
    "- [ ] AC-01: NSIPS 取込台帳を永続化する。",
    "- [ ] AC-02: ファイル名から操作と file_id を判定する。",
    "- [ ] AC-03: 同一キーの再送を冪等に扱う。",
    "- [ ] AC-04: 認可境界（403/隠蔽404）を保つ。",
    "",
    "## INV発動判定",
    "- INV-E1（証跡の永続化）: 発動（AC-01）",
    "- INV-T1（反証テスト）: 発動（AC-01〜04）",
    "- INV-A1（認可経路の統一）: 発動（AC-04）",
    "- INV-S1（並行・原子性）: 発動（AC-03）",
    "- INV-X1（拒否ステータスの一致）: 発動（AC-04）",
    "- INV-E3: 対象外（既存拒否を踏襲）。",
    "- INV-E5: 対象外（一覧を含めない）。",
    "- INV-E6: 対象外（既存監査に載せる）。",
    "- INV-C1: 対象外（新規外部契約なし）。",
    "- INV-D1: 対象外（日付境界の新規ルールなし）。",
    "",
    "## 未決事項",
    "- なし（下記「採用決定」を確定済み）。",
    "",
    "## 範囲外",
    "- NSIPS 実仕様対応。",
    "",
    "## 技術方針・参照先",
    "- changed_files_estimate: 15ファイル以上",
    "- complexity_rationale: ドメイン集約・マイグレーション・認可境界を含むため high。",
  ].join("\n");
}

describe("AC-01: 作業タスクの AC・INV・未決事項・範囲外の機械検査", () => {
  test("TC-01: 標準的な作業タスク（親 AC 参照含む）は pass になり自動承認しない旨の助言を返す", () => {
    const result = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement", "complexity:mid", "refining"],
    });

    assert.equal(result.status, "pass");
    assert.equal(result.canProceedToHumanReview, true);
    assert.deepEqual(result.diagnostics, []);
    assert.deepEqual(result.summary.definedAcIds, ["AC-01", "AC-02"]);
    assert.match(result.advisory, /妥当性|承認/);
  });

  test("TC-02: #974 相当の入力は INV の判定待ち・個別漏れ・発動先 AC 欠落を検出し、修正後は pass する", () => {
    const broken = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: issue974LikeBody(),
      labels: ["enhancement", "complexity:mid", "refining"],
    });

    assert.equal(broken.status, "invalid");
    assert.equal(broken.canProceedToHumanReview, false);
    const codes = codesOf(broken);
    assert.ok(codes.includes("inv-pending"), `inv-pending が必要: ${codes.join(", ")}`);
    assert.ok(codes.includes("inv-missing"), `inv-missing が必要: ${codes.join(", ")}`);
    assert.ok(
      codes.includes("inv-trigger-ac-missing"),
      `inv-trigger-ac-missing が必要: ${codes.join(", ")}`,
    );

    const fixedBody = issue974LikeBody().replace(
      /## INV発動判定[\s\S]*?(?=\n## 未決事項)/,
      [
        "## INV発動判定",
        "- INV-E1: 対象外（証跡保存なし）",
        "- INV-E2: 対象外（証跡受理なし）",
        "- INV-E3: 対象外（実績日時なし）",
        "- INV-E4: 対象外（状態遷移なし）",
        "- INV-E5: 発動（AC-01）",
        "- INV-E6: 対象外（監査ログ変更なし）",
        "- INV-T1: 発動（AC-01, AC-02）",
        "- INV-A1: 発動（AC-01）",
        "- INV-C1: 発動（AC-02）",
        "- INV-S1: 対象外（並行更新なし）",
        "- INV-D1: 対象外（日付境界なし）",
        "- INV-X1: 対象外（拒否応答変更なし）",
        "",
      ].join("\n"),
    );

    const fixed = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: fixedBody,
      labels: ["enhancement", "complexity:mid", "refining"],
    });
    assert.equal(fixed.status, "pass");
    assert.deepEqual(fixed.diagnostics, []);
  });

  test("TC-03: #975 相当の入力は INV-E2 と INV-E4 の欠落を個別に示し、補完後は pass する", () => {
    const comments = [
      {
        body: [
          "### 事前調査パック",
          "- 関連ファイル: `backend/app/infrastructure/demo_nsips_parser.py`",
          "- 類似実装: `reception.py`",
          "- AC とのギャップ: 台帳永続化が未実装",
          "- 分割判定: 分割不要（1 成果に収まる）",
        ].join("\n"),
      },
    ];
    const broken = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: issue975LikeBody(),
      labels: ["enhancement", "complexity:high", "refining"],
      comments,
    });

    assert.equal(broken.status, "invalid");
    const missingInvs = broken.diagnostics
      .filter((d) => d.code === "inv-missing")
      .map((d) => d.location)
      .sort();
    assert.deepEqual(missingInvs, ["INV-E2", "INV-E4"]);

    const fixedBody = issue975LikeBody().replace(
      "- INV-E3: 対象外（既存拒否を踏襲）。",
      [
        "- INV-E2: 対象外（生データは台帳に永続化するため不受理対象外）",
        "- INV-E3: 対象外（既存拒否を踏襲）。",
        "- INV-E4: 発動（AC-01）",
      ].join("\n"),
    );
    const fixed = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: fixedBody,
      labels: ["enhancement", "complexity:high", "refining"],
      comments,
    });
    assert.equal(fixed.status, "pass");
    assert.deepEqual(fixed.diagnostics, []);
  });

  test("TC-04: AC なし・ID 重複・不明 AC 参照・発動先なし・対象外理由なし・未決残り・範囲外欠落を区別して全件残す", () => {
    const emptyAcBody = [
      "### 受入条件（AC）",
      "",
      "### INV 発動判定（記入欄）",
      "- INV-E1: 対象外",
      "- INV-E2: 対象外（理由: ...） / 発動（AC-xx）",
      "- INV-T1: 発動",
      "",
      "### 未決事項",
      "- ページング上限が未確定",
      "",
      "### 技術方針・変更範囲・成果物",
      "- changed_files_estimate: `a.ts`",
      "- complexity_rationale: mid",
    ].join("\n");

    const emptyResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: emptyAcBody,
      labels: ["complexity:mid"],
    });
    assert.equal(emptyResult.status, "invalid");
    const emptyCodes = codesOf(emptyResult);
    assert.ok(emptyCodes.includes("ac-missing"));
    assert.ok(emptyCodes.includes("inv-not-applicable-reason-missing"));
    assert.ok(emptyCodes.includes("inv-template-placeholder"));
    assert.ok(emptyCodes.includes("inv-trigger-ac-missing"));
    assert.ok(emptyCodes.includes("open-questions-remaining"));
    assert.ok(emptyCodes.includes("out-of-scope-missing"));

    const dupAndUnknownRefBody = validWorkItemBody()
      .replace(
        "- [ ] AC-02（対応: 例外-1）: 読み取り専用で動作し外部変更を行わない。",
        [
          "- [ ] AC-01（対応: 例外-1）: 重複した ID の定義。",
          "- [ ] AC-02（対応: 基本-1）: 正常な定義。",
        ].join("\n"),
      )
      .replace("- INV-C1: 発動（AC-01）", "- INV-C1: 発動（AC-99）");

    const dupResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: dupAndUnknownRefBody,
      labels: ["complexity:mid"],
    });
    assert.equal(dupResult.status, "invalid");
    assert.ok(
      dupResult.diagnostics.some((d) => d.code === "ac-duplicate" && d.location === "AC-01"),
    );
    assert.ok(
      dupResult.diagnostics.some((d) => d.code === "ac-ref-not-found" && d.location === "AC-99"),
    );
  });

  test("TC-05: 欠番・見出し装飾・表形式・コードブロック/HTML コメント内 ID・範囲参照・親 AC 参照を誤検出しない", () => {
    const decoratedBody = [
      "## 🎯 **1. 目的・背景**",
      "テスト用の装飾付き Issue。",
      "",
      "### ✅ **受入条件（AC）**",
      "<!-- AC-01 AC-99 INV-E1 コメント内の ID は数えない -->",
      "```markdown",
      "- [ ] AC-01: コードブロック内の例は重複にも定義にも数えない",
      "- INV-E1: 精査で判定する",
      "```",
      "| ID | 条件 |",
      "| --- | --- |",
      "| **AC-01** | 最初の条件（例: `AC-99` は例示）。 |",
      "| **AC-03** | AC-01 に続く欠番付き条件（AC-02 は意図的に欠番）。 |",
      "| **AC-05** | 最後の条件。 |",
      "",
      "### 【INV 発動判定】",
      "| INV | 判定 | 内容 |",
      "| --- | --- | --- |",
      ...CANONICAL_INV_IDS.map((inv) =>
        inv === "INV-T1"
          ? `| ${inv} | 発動 | AC-01・03〜05 で検証 |`
          : `| ${inv} | 対象外 | 理由: 本変更では非該当 |`,
      ),
      "",
      "### **未決事項**",
      "- なし（すべて確定済み）。",
      "",
      "### **範囲外**",
      "- 親 #983 の AC-16 に関する別対応は対象外。",
      "",
      "### 技術方針・変更範囲・成果物",
      "- changed_files_estimate: `scripts/a.mts`",
      "- complexity_rationale: `complexity:low` で局所変更のため。",
    ].join("\n");

    const result = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: decoratedBody,
      labels: ["enhancement", "complexity:low"],
    });

    assert.equal(result.status, "pass", JSON.stringify(result.diagnostics, null, 2));
    assert.deepEqual(result.summary.definedAcIds, ["AC-01", "AC-03", "AC-05"]);
  });
});

describe("AC-02: 型別チェック（バグ型・保全型・要望段階・親 Issue）", () => {
  test("TC-06: バグ型は反例・違反した約束・回帰 AC・関連 INV を確認し、全 12 INV は要求しない", () => {
    const validBug = [
      "### 概要・反例",
      "閲覧専用ロールで 403 ではなく 200 が返る。",
      "",
      "### 違反している既存の約束（ユースケース／AC／INV）",
      "INV-A1 および既存 UC-01 の権限分離規約。",
      "",
      "### 回帰 AC（反例＋同種の脇の入口）",
      "- [ ] AC-01（反例）: 単件 API で 403 が返る。",
      "- [ ] AC-02（同種の脇の入口）: 一覧 API でも権限外を除外する。",
      "",
      "### 関連 INV 発動判定（定義正本は work_item.yml）",
      "- INV-T1: 発動（AC-01, AC-02）",
      "- INV-A1: 発動（AC-01, AC-02）",
      "",
      "### 未決事項",
      "なし",
      "",
      "### 範囲外",
      "- 画面デザインの刷新。",
      "",
      "### 技術方針",
      "- changed_files_estimate: `backend/app/routes.py`",
      "- complexity_rationale: 認可境界に関わるため high。",
    ].join("\n");

    const passResult = checkReadiness({
      issueType: "bug",
      scope: "implementation",
      body: validBug,
      labels: ["bug", "complexity:mid"],
    });
    assert.equal(passResult.status, "pass", JSON.stringify(passResult.diagnostics, null, 2));

    const brokenBug = [
      "### 概要・反例",
      "",
      "### 違反している既存の約束（ユースケース／AC／INV）",
      "",
      "### 回帰 AC（反例＋同種の脇の入口）",
      "",
      "### 関連 INV 発動判定（定義正本は work_item.yml）",
      "",
      "### 未決事項",
      "なし",
      "",
      "### 範囲外",
      "なし",
      "",
      "- changed_files_estimate: `a.py`",
      "- complexity_rationale: low",
    ].join("\n");

    const failResult = checkReadiness({
      issueType: "bug",
      scope: "implementation",
      body: brokenBug,
      labels: ["bug", "complexity:low"],
    });
    assert.equal(failResult.status, "invalid");
    const codes = codesOf(failResult);
    assert.ok(codes.includes("bug-counterexample-missing"));
    assert.ok(codes.includes("bug-violated-promise-missing"));
    assert.ok(codes.includes("bug-regression-ac-missing"));
    assert.ok(codes.includes("bug-related-inv-missing"));
  });

  test("TC-07: 保全型は変えるもの／変えないもの・保全条件・INV-T1 免除根拠を確認し、全 12 INV を要求しない", () => {
    const validMaintenance = [
      "### 目的・背景",
      "文書とスクリプトの配置を整理する。",
      "",
      "### 変えるもの／変えないもの",
      "- 変えるもの: スクリプト配置",
      "- 変えないもの: アプリの振る舞い・公開 API 契約",
      "",
      "### 保全条件・受入条件（AC）",
      "- [ ] AC-01: 既存の CLI 引数と出力形式が変わらない。",
      "",
      "### 反証テスト（INV-T1）免除理由",
      "配線とドキュメントのみの変更で、認可・証跡・状態遷移に触れないため免除。",
      "",
      "### 未決事項",
      "なし",
      "",
      "### 親 Issue・参照先",
      "- changed_files_estimate: `scripts/a.mts`",
      "- complexity_rationale: 配線変更のみのため low。",
    ].join("\n");

    const passResult = checkReadiness({
      issueType: "maintenance",
      scope: "implementation",
      body: validMaintenance,
      labels: ["complexity:low"],
    });
    assert.equal(passResult.status, "pass", JSON.stringify(passResult.diagnostics, null, 2));

    const brokenMaintenance = [
      "### 目的・背景",
      "整理する。",
      "",
      "### 変えるもの／変えないもの",
      "- 変えるもの: ファイル名だけ変える",
      "",
      "### 保全条件・受入条件（AC）",
      "",
      "### 反証テスト（INV-T1）免除理由",
      "",
      "### 未決事項",
      "なし",
      "",
      "- changed_files_estimate: `a.mts`",
      "- complexity_rationale: low",
    ].join("\n");

    const failResult = checkReadiness({
      issueType: "maintenance",
      scope: "implementation",
      body: brokenMaintenance,
      labels: ["complexity:low"],
    });
    assert.equal(failResult.status, "invalid");
    const codes = codesOf(failResult);
    assert.ok(codes.includes("maintenance-scope-missing"));
    assert.ok(codes.includes("maintenance-preservation-ac-missing"));
    assert.ok(codes.includes("maintenance-exemption-missing"));
    assert.ok(!codes.includes("inv-missing"), "保全型に全 12 INV を要求してはならない");
  });

  test("TC-08: 要望段階（feature_request）と親 Issue（scope: parent）には実装単位の難易度を要求しない", () => {
    const featureBody = [
      "### 背景・業務課題",
      "検索が使いにくい。",
      "",
      "### 実現したいこと（利用者・業務視点）",
      "条件を絞って検索できるようにしたい。",
      "",
      "### 受入条件",
      "- [ ] 条件一致する項目だけが表示される。",
    ].join("\n");

    const featurePass = checkReadiness({
      issueType: "feature_request",
      body: featureBody,
      labels: ["enhancement"],
    });
    assert.equal(featurePass.status, "pass", JSON.stringify(featurePass.diagnostics, null, 2));

    const parentBody = validWorkItemBody().replace(
      /- changed_files_estimate[\s\S]*?- complexity_rationale:.*\n/,
      "",
    );
    const parentPass = checkReadiness({
      issueType: "work_item",
      scope: "parent",
      body: parentBody,
      labels: ["enhancement"],
    });
    assert.equal(parentPass.status, "pass", JSON.stringify(parentPass.diagnostics, null, 2));

    const parentWithComplexity = checkReadiness({
      issueType: "work_item",
      scope: "parent",
      body: parentBody,
      labels: ["enhancement", "complexity:high"],
    });
    assert.equal(parentWithComplexity.status, "invalid");
    assert.ok(codesOf(parentWithComplexity).includes("parent-has-complexity-label"));
  });
});

describe("AC-03: 難易度・見積もり・根拠および complexity:high の調査コメント・分割判定", () => {
  test("TC-09: 実装単位の難易度 0 件・複数件・未取得と見積もり・根拠欠落を区別する", () => {
    const noComplexity = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement"],
    });
    assert.equal(noComplexity.status, "invalid");
    assert.ok(codesOf(noComplexity).includes("complexity-label-missing"));

    const multiComplexity = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["complexity:low", "complexity:mid"],
    });
    assert.equal(multiComplexity.status, "invalid");
    assert.ok(codesOf(multiComplexity).includes("complexity-label-multiple"));

    const unfetchedLabels = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: null,
    });
    assert.equal(unfetchedLabels.status, "unknown");
    assert.ok(codesOf(unfetchedLabels).includes("labels-not-fetched"));
    assert.ok(!codesOf(unfetchedLabels).includes("complexity-label-missing"));

    const noEstimateBody = validWorkItemBody()
      .replace(/- changed_files_estimate\n {2}- `[^`]+`\n/, "")
      .replace(/- complexity_rationale:.*\n/, "");
    const missingMeta = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: noEstimateBody,
      labels: ["complexity:mid"],
    });
    assert.equal(missingMeta.status, "invalid");
    assert.ok(codesOf(missingMeta).includes("changed-files-estimate-missing"));
    assert.ok(codesOf(missingMeta).includes("complexity-rationale-missing"));
  });

  test("TC-10: complexity:high はコメント未取得→unknown、全件中に記録なし→invalid、コメントのみに記録あり→pass（ready/split:checked 不要）", () => {
    const baseHighInput: ReadinessInput = {
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement", "complexity:high", "refining"],
    };

    // 1. コメント未取得（null / undefined / commentsComplete: false） -> unknown
    const unfetched = checkReadiness({
      ...baseHighInput,
      comments: null,
    });
    assert.equal(unfetched.status, "unknown");
    assert.ok(codesOf(unfetched).includes("high-research-pack-unverifiable"));
    assert.ok(codesOf(unfetched).includes("high-split-decision-unverifiable"));

    const incompleteComments = checkReadiness({
      ...baseHighInput,
      comments: [],
      commentsComplete: false,
    });
    assert.equal(incompleteComments.status, "unknown");
    assert.ok(codesOf(incompleteComments).includes("high-research-pack-unverifiable"));

    // 2. 全件取得済みだが調査コメント・分割判定なし -> invalid
    const emptyComments = checkReadiness({
      ...baseHighInput,
      comments: [],
      commentsComplete: true,
    });
    assert.equal(emptyComments.status, "invalid");
    assert.ok(codesOf(emptyComments).includes("high-research-pack-missing"));
    assert.ok(codesOf(emptyComments).includes("high-split-decision-missing"));

    // 3. コメントのみに調査パックと分割判定あり（ready / split:checked 未付与） -> pass
    const commentOnly = checkReadiness({
      ...baseHighInput,
      comments: [
        {
          id: "comment-1",
          body: [
            "## 事前調査パック",
            "- 関連ファイル: `backend/app/domain/foo.py`",
            "- 類似実装: `backend/app/domain/bar.py`",
            "- 呼び出し元: `routes.py`",
            "- AC とのギャップ: バリデーション未実装",
            "- 分割判定: 分割不要（1 PR で独立に完了判定可能）",
          ].join("\n"),
        },
      ],
      commentsComplete: true,
    });
    assert.equal(commentOnly.status, "pass", JSON.stringify(commentOnly.diagnostics, null, 2));

    // 4. 分割必要（split-required） -> invalid
    const splitRequired = checkReadiness({
      ...baseHighInput,
      comments: [{ body: "## 事前調査パック\n- 関連ファイル: `a.py`\n- AC とのギャップ: あり" }],
      splitDecision: { decision: "split-required", rationale: "2 成果に分かれる" },
    });
    assert.equal(splitRequired.status, "invalid");
    assert.ok(codesOf(splitRequired).includes("split-required"));
  });
});

describe("AC-04 & INV-C1: 通常経路と issue-router の一貫性・旧書式・CLI 失敗扱い", () => {
  test("TC-11: 通常経路と issue-router に同じ入力を渡すと同一の status・診断を返す", () => {
    const input: ReadinessInput = {
      issueType: "work_item",
      scope: "implementation",
      body: issue974LikeBody(),
      labels: ["enhancement", "complexity:mid"],
    };
    const standardResult = checkReadiness({ ...input, entryPoint: "standard" });
    const routerResult = checkReadiness({ ...input, entryPoint: "issue-router" });

    assert.deepEqual(standardResult, routerResult);
    assert.equal(standardResult.status, "invalid");
    assert.equal(standardResult.canProceedToHumanReview, false);
  });

  test("TC-12: 解釈不能な旧書式や曖昧な INV 記述は推測で pass にせず unknown で人へ返す", () => {
    const legacyBody = [
      "## やること",
      "画面の検索条件を保存できるようにする。",
      "",
      "## 完了条件",
      "- リロードしても条件が残る",
      "- テストが通る",
    ].join("\n");

    const legacyResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: legacyBody,
      labels: ["enhancement", "complexity:mid"],
    });
    assert.equal(legacyResult.status, "unknown");
    assert.equal(legacyResult.canProceedToHumanReview, false);
    assert.ok(codesOf(legacyResult).includes("legacy-format-manual-review"));

    const ambiguousInvBody = validWorkItemBody().replace(
      "- INV-E1: 対象外（業務証跡の保存なし）",
      "- INV-E1: 確認済み",
    );
    const ambiguousResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: ambiguousInvBody,
      labels: ["enhancement", "complexity:mid"],
    });
    assert.equal(ambiguousResult.status, "unknown");
    assert.equal(ambiguousResult.canProceedToHumanReview, false);
    assert.ok(
      ambiguousResult.diagnostics.some(
        (d) => d.code === "inv-status-ambiguous" && d.location === "INV-E1",
      ),
    );
  });

  test("TC-13: CLI は標準入力 JSON から診断を出力し、破損入力は非 0 終了で成功扱いにしない", () => {
    const passRun = spawnSync(process.execPath, [scriptPath], {
      input: JSON.stringify({
        issueType: "work_item",
        scope: "implementation",
        body: validWorkItemBody(),
        labels: ["enhancement", "complexity:mid"],
      }),
      encoding: "utf8",
    });
    assert.equal(passRun.status, 0, passRun.stderr);
    const passParsed = JSON.parse(passRun.stdout) as ReadinessResult;
    assert.equal(passParsed.status, "pass");

    const brokenJsonRun = spawnSync(process.execPath, [scriptPath], {
      input: "{broken json",
      encoding: "utf8",
    });
    assert.notEqual(brokenJsonRun.status, 0, "破損 JSON を exit 0 で通してはならない");
  });

  test("TC-14 (INV-C1): issue-refinement・github-issue-workflow・issue-router が同じ検査スクリプトを参照する", () => {
    const refinementDoc = readFileSync(
      path.join(repoRoot, ".agents/skills/issue-refinement/SKILL.md"),
      "utf8",
    );
    const workflowDoc = readFileSync(
      path.join(repoRoot, ".agents/skills/github-issue-workflow/SKILL.md"),
      "utf8",
    );
    const routerDoc = readFileSync(
      path.join(repoRoot, ".agents/skills/issue-router/SKILL.md"),
      "utf8",
    );

    assert.match(refinementDoc, /check-readiness\.mts/);
    assert.match(workflowDoc, /check-readiness\.mts|ready-遷移前の機械検査/);
    assert.match(routerDoc, /check-readiness\.mts/);
  });
});

describe("回帰・境界ケース（独立レビュー指摘の固定）", () => {
  test("TC-15: GitHub Issue Forms の未記入プレースホルダ（_No response_）を有効値とみなさない", () => {
    const noResponseWorkItem = validWorkItemBody().replace(
      "- 意味上の要件漏れの自動判定（理由: 人の判断領域 / 境界: 構造検査のみ対象 / 後続: なし）",
      "_No response_",
    );
    const workItemResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: noResponseWorkItem,
      labels: ["complexity:mid"],
    });
    assert.equal(workItemResult.status, "invalid");
    assert.ok(codesOf(workItemResult).includes("out-of-scope-missing"));

    const noResponseBug = [
      "### 概要・反例",
      "_No response_",
      "",
      "### 違反している既存の約束（ユースケース／AC／INV）",
      "_No response_",
      "",
      "### 回帰 AC（反例＋同種の脇の入口）",
      "- [ ] AC-01: 反例を修正する。",
      "",
      "### 関連 INV 発動判定（定義正本は work_item.yml）",
      "- INV-T1: 発動（AC-01）",
      "",
      "### 未決事項",
      "なし",
      "",
      "### 範囲外",
      "_No response_",
      "",
      "### 技術方針",
      "- changed_files_estimate: `a.ts`",
      "- complexity_rationale: low",
    ].join("\n");
    const bugResult = checkReadiness({
      issueType: "bug",
      scope: "implementation",
      body: noResponseBug,
      labels: ["bug", "complexity:low"],
    });
    assert.equal(bugResult.status, "invalid");
    assert.ok(codesOf(bugResult).includes("bug-counterexample-missing"));
    assert.ok(codesOf(bugResult).includes("bug-violated-promise-missing"));
    assert.ok(codesOf(bugResult).includes("out-of-scope-missing"));
  });

  test("TC-16: 箇条書き内のパイプ区切り（ | ）を表行と誤認せず AC 定義・INV 判定を正しく解析する", () => {
    const pipeBulletBody = validWorkItemBody()
      .replace(
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        "- [ ] AC-01（対応: 基本-1）: pass | invalid | unknown の 3 状態を返す。",
      )
      .replace(
        "- INV-X1: 対象外（HTTP 応答なし）",
        "- [x] INV-X1: 発動（AC-01: 403 | 404 の区別を返す）",
      );

    const result = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: pipeBulletBody,
      labels: ["enhancement", "complexity:mid"],
    });
    assert.equal(result.status, "pass", JSON.stringify(result.diagnostics, null, 2));
    assert.deepEqual(result.summary.definedAcIds, ["AC-01", "AC-02"]);
  });

  test("TC-17: AC 参照抽出は一般数値・MAC-01・バッククォート付き親/欠番参照を誤爆せず、全角チルダと継続行の不明参照を検出する", () => {
    const safeBody = validWorkItemBody()
      .replace(
        "- [ ] AC-02（対応: 例外-1）: 読み取り専用で動作し外部変更を行わない。",
        [
          "- [ ] AC-02（対応: 例外-1）: AC-01、403/404を返す・3回上限・100ms以内で動作し MAC-01 は無関係。",
          "  - 補足: `AC-03` は意図的に欠番。親 #983 の `AC-17` を参照。",
        ].join("\n"),
      )
      .replace("- INV-T1: 発動（AC-01, AC-02）", "- INV-T1: 発動（AC-01～02）");

    const passResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: safeBody,
      labels: ["complexity:mid"],
    });
    assert.equal(passResult.status, "pass", JSON.stringify(passResult.diagnostics, null, 2));

    // 全角チルダ範囲外（AC-01～09）および継続行の不明参照（AC-88）は検出する。
    const brokenRefBody = safeBody
      .replace("- INV-T1: 発動（AC-01～02）", "- INV-T1: 発動（AC-01～09）")
      .replace(
        "  - 補足: `AC-03` は意図的に欠番。親 #983 の `AC-17` を参照。",
        "  - 補足: 詳細は AC-88 に従う。",
      );
    const failResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: brokenRefBody,
      labels: ["complexity:mid"],
    });
    assert.equal(failResult.status, "invalid");
    assert.ok(
      failResult.diagnostics.some((d) => d.code === "ac-ref-not-found" && d.location === "AC-09"),
    );
    assert.ok(
      failResult.diagnostics.some((d) => d.code === "ac-ref-not-found" && d.location === "AC-88"),
    );
  });

  test("TC-18: INV の否定表現（発動しない・適用しない・該当せず）を発動と逆判定せず、未決の矛盾行も検出する", () => {
    const negatedBody = validWorkItemBody()
      .replace(
        "- INV-E1: 対象外（業務証跡の保存なし）",
        "- INV-E1: 発動しない（読み取り専用のため）",
      )
      .replace("- INV-E2: 対象外（業務証跡の受理なし）", "- INV-E2: 適用しない（証跡入力なし）")
      .replace("- INV-E3: 対象外（実績日時を扱わない）", "- INV-E3: 該当せず（実績日時なし）");

    const passResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: negatedBody,
      labels: ["complexity:mid"],
    });
    assert.equal(passResult.status, "pass", JSON.stringify(passResult.diagnostics, null, 2));

    const contradictingOpenQ = validWorkItemBody().replace(
      "### 未決事項\nなし",
      "### 未決事項\nなし（1件未決）",
    );
    const openQResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: contradictingOpenQ,
      labels: ["complexity:mid"],
    });
    assert.equal(openQResult.status, "invalid");
    assert.ok(codesOf(openQResult).includes("open-questions-remaining"));
  });

  test("TC-19: changed_files_estimate / complexity_rationale の文中言及だけで記入済みと誤認しない", () => {
    const proseMentionOnly = validWorkItemBody()
      .replace(
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        "- [ ] AC-01（対応: 基本-1）: changed_files_estimate と complexity_rationale の欠落を検出する。",
      )
      .replace(/- changed_files_estimate\n {2}- `[^`]+`\n/, "")
      .replace(/- complexity_rationale:.*\n/, "- changed_files_estimate は未定\n");

    const result = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: proseMentionOnly,
      labels: ["complexity:mid"],
    });
    assert.equal(result.status, "invalid");
    assert.ok(codesOf(result).includes("changed-files-estimate-missing"));
    assert.ok(codesOf(result).includes("complexity-rationale-missing"));
  });

  test("TC-20: complexity:high は本文中の関連ファイル/分割言及でコメント記録を代替せず、コメントの分割不要を上書きしない", () => {
    const bodyWithProseWords = validWorkItemBody().replace(
      "### 技術方針・変更範囲・成果物",
      [
        "### 技術方針・変更範囲・成果物",
        "- 関連ファイルと呼び出し元と検証経路を確認し、必要なら分割必要かを検討する。",
      ].join("\n"),
    );

    // 本文に語句があっても comments 未取得なら unknown
    const unfetched = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: bodyWithProseWords,
      labels: ["complexity:high"],
      comments: null,
    });
    assert.equal(unfetched.status, "unknown");
    assert.ok(codesOf(unfetched).includes("high-research-pack-unverifiable"));
    assert.ok(codesOf(unfetched).includes("high-split-decision-unverifiable"));

    // comments が空配列なら invalid（本文の語句では代替不可）
    const emptyComments = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: bodyWithProseWords,
      labels: ["complexity:high"],
      comments: [],
      commentsComplete: true,
    });
    assert.equal(emptyComments.status, "invalid");
    assert.ok(codesOf(emptyComments).includes("high-research-pack-missing"));
    assert.ok(codesOf(emptyComments).includes("high-split-decision-missing"));

    // コメントに調査パックと分割不要があれば、本文一般記述の「分割必要」語句に上書きされず pass
    const commentOverridesProse = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: bodyWithProseWords,
      labels: ["complexity:high"],
      comments: [
        {
          body: "## 事前調査パック\n- 関連ファイル: `a.mts`\n- AC とのギャップ: なし\n- 分割判定: 分割不要（1 PR に収まる）",
        },
      ],
      commentsComplete: true,
    });
    assert.equal(
      commentOverridesProse.status,
      "pass",
      JSON.stringify(commentOverridesProse.diagnostics, null, 2),
    );
  });

  test("TC-21: AC 本文の空・プレースホルダ（... / … / _No response_）およびメタデータの ... を invalid にし、継続行ありは pass する", () => {
    for (const placeholderAc of [
      "- [ ] AC-01",
      "- [ ] AC-01:",
      "- [ ] AC-01: ...",
      "- [ ] AC-01: …",
      "- [ ] AC-01: _No response_",
      "- [ ] AC-01（対応: 基本-1）: ...",
    ]) {
      const body = validWorkItemBody().replace(
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        placeholderAc,
      );
      const res = checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body,
        labels: ["complexity:mid"],
      });
      assert.equal(res.status, "invalid", `${placeholderAc} は invalid になるべき`);
      assert.ok(
        res.diagnostics.some((d) => d.code === "ac-description-empty" && d.location === "AC-01"),
        `${placeholderAc} に ac-description-empty が必要: ${JSON.stringify(res.diagnostics)}`,
      );
    }

    // 継続行に具体的な本文があれば pass、継続行も ... だけなら invalid。
    const multiLineValid = validWorkItemBody().replace(
      "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
      "- [ ] AC-01:\n  - 必須項目の欠落を理由コード付きで報告する。",
    );
    assert.equal(
      checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body: multiLineValid,
        labels: ["complexity:mid"],
      }).status,
      "pass",
    );

    const multiLinePlaceholder = validWorkItemBody().replace(
      "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
      "- [ ] AC-01:\n  - ...",
    );
    assert.equal(
      checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body: multiLinePlaceholder,
        labels: ["complexity:mid"],
      }).status,
      "invalid",
    );

    // changed_files_estimate / complexity_rationale の ... も invalid。
    const placeholderMeta = validWorkItemBody()
      .replace(
        "- changed_files_estimate\n  - `.agents/skills/issue-refinement/scripts/check-readiness.mts`",
        "- changed_files_estimate: ...",
      )
      .replace(
        "- complexity_rationale: 複数ファイルにまたがる読み取り専用検査とテストのため mid。",
        "- complexity_rationale: ...",
      );
    const metaResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: placeholderMeta,
      labels: ["complexity:mid"],
    });
    assert.equal(metaResult.status, "invalid");
    assert.ok(codesOf(metaResult).includes("changed-files-estimate-missing"));
    assert.ok(codesOf(metaResult).includes("complexity-rationale-missing"));
  });

  test("TC-22: 親セクション配下の子見出しを継承し、（正本定義）見出し配下は継承しない", () => {
    const nestedAcBody = validWorkItemBody().replace(
      [
        "### 受入条件（AC）",
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        "- [ ] AC-02（対応: 例外-1）: 読み取り専用で動作し外部変更を行わない。",
      ].join("\n"),
      [
        "### 受入条件（AC）",
        "#### 基本",
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        "#### 例外",
        "- [ ] AC-02（対応: 例外-1）: 読み取り専用で動作し外部変更を行わない。",
      ].join("\n"),
    );
    const nestedAcResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: nestedAcBody,
      labels: ["complexity:mid"],
    });
    assert.equal(
      nestedAcResult.status,
      "pass",
      JSON.stringify(nestedAcResult.diagnostics, null, 2),
    );
    assert.deepEqual(nestedAcResult.summary.definedAcIds, ["AC-01", "AC-02"]);

    // 未決事項配下の #### 補足 に未確定事項があれば「なし」のまま pass させない。
    const nestedOpenQBody = validWorkItemBody().replace(
      "### 未決事項\nなし",
      ["### 未決事項", "なし", "#### 補足", "- エラーコードの命名が未確定"].join("\n"),
    );
    const nestedOpenQResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: nestedOpenQBody,
      labels: ["complexity:mid"],
    });
    assert.equal(nestedOpenQResult.status, "invalid");
    assert.ok(codesOf(nestedOpenQResult).includes("open-questions-remaining"));

    // （正本定義）見出し配下は親セクションへ継承しない。
    const withCanonicalDefChild = validWorkItemBody().replace(
      "### 未決事項\nなし",
      [
        "### 未決事項",
        "なし",
        "#### INV（正本定義）",
        "- INV-E1: 精査で判定する（説明用テンプレ）",
      ].join("\n"),
    );
    const canonicalChildResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: withCanonicalDefChild,
      labels: ["complexity:mid"],
    });
    assert.equal(
      canonicalChildResult.status,
      "pass",
      JSON.stringify(canonicalChildResult.diagnostics, null, 2),
    );
  });

  test("TC-23: バグ型は INV-T1 および違反している既存の約束に現れる INV ID の個別判定を必須とする", () => {
    const missingInvT1Bug = [
      "### 概要・反例",
      "閲覧専用ロールで 403 ではなく 200 が返る。",
      "",
      "### 違反している既存の約束（ユースケース／AC／INV）",
      "INV-A1 に違反している。",
      "",
      "### 回帰 AC（反例＋同種の脇の入口）",
      "- [ ] AC-01（反例）: 単件 API で 403 が返る。",
      "",
      "### 関連 INV 発動判定（定義正本は work_item.yml）",
      "- INV-A1: 発動（AC-01）",
      "",
      "### 未決事項",
      "なし",
      "",
      "### 範囲外",
      "なし",
      "",
      "### 技術方針",
      "- changed_files_estimate: `backend/app/routes.py`",
      "- complexity_rationale: mid",
    ].join("\n");

    const t1MissingResult = checkReadiness({
      issueType: "bug",
      scope: "implementation",
      body: missingInvT1Bug,
      labels: ["bug", "complexity:mid"],
    });
    assert.equal(t1MissingResult.status, "invalid");
    assert.ok(
      t1MissingResult.diagnostics.some((d) => d.code === "inv-missing" && d.location === "INV-T1"),
    );

    const missingViolatedInvBug = missingInvT1Bug
      .replace("INV-A1 に違反している。", "INV-A1 および INV-X1 に違反している。")
      .replace("- INV-A1: 発動（AC-01）", "- INV-T1: 発動（AC-01）\n- INV-A1: 発動（AC-01）");

    const violatedMissingResult = checkReadiness({
      issueType: "bug",
      scope: "implementation",
      body: missingViolatedInvBug,
      labels: ["bug", "complexity:mid"],
    });
    assert.equal(violatedMissingResult.status, "invalid");
    assert.ok(
      violatedMissingResult.diagnostics.some(
        (d) => d.code === "inv-missing" && d.location === "INV-X1",
      ),
    );
  });

  test("TC-24: complexity:high の調査パック・分割判定は否定・未実施・作成予定・未決のコメントで pass させない", () => {
    const baseHigh: ReadinessInput = {
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement", "complexity:high"],
      commentsComplete: true,
    };

    const unexecutedResearch = checkReadiness({
      ...baseHigh,
      comments: [{ body: "事前調査パックは未実施。分割判定: 分割不要" }],
    });
    assert.equal(unexecutedResearch.status, "invalid");
    assert.ok(codesOf(unexecutedResearch).includes("high-research-pack-missing"));

    const negatedNoSplit = checkReadiness({
      ...baseHigh,
      comments: [
        {
          body: [
            "## 事前調査パック",
            "- 関連ファイル: `a.mts`",
            "- AC とのギャップ: なし",
            "分割不要とは言えない",
          ].join("\n"),
        },
      ],
    });
    assert.equal(negatedNoSplit.status, "unknown");
    assert.ok(codesOf(negatedNoSplit).includes("split-decision-unknown"));

    const bothNegated = checkReadiness({
      ...baseHigh,
      comments: [{ body: "事前調査パックは作成していない。分割不要ではない。" }],
    });
    assert.equal(bothNegated.status, "invalid");
    assert.ok(codesOf(bothNegated).includes("high-research-pack-missing"));
    assert.ok(codesOf(bothNegated).includes("split-decision-unknown"));

    const plannedAndUndecided = checkReadiness({
      ...baseHigh,
      comments: [{ body: "次に調査パックを作る。分割チェックは不要でよいか未決。" }],
    });
    assert.equal(plannedAndUndecided.status, "invalid");
    assert.ok(codesOf(plannedAndUndecided).includes("high-research-pack-missing"));
    assert.ok(codesOf(plannedAndUndecided).includes("split-decision-unknown"));

    // 丁寧体（です・ます）の否定表現も同様に素通りさせない。
    const politeBothNegated = checkReadiness({
      ...baseHigh,
      comments: [{ body: "事前調査パックは作成していません。分割不要ではありません。" }],
    });
    assert.equal(politeBothNegated.status, "invalid");
    assert.ok(codesOf(politeBothNegated).includes("high-research-pack-missing"));
    assert.ok(codesOf(politeBothNegated).includes("split-decision-unknown"));

    const politeNegatedNoSplit = checkReadiness({
      ...baseHigh,
      comments: [
        {
          body: [
            "## 事前調査パック",
            "- 関連ファイル: `a.mts`",
            "- AC とのギャップ: なし",
            "分割不要とは言えません。",
          ].join("\n"),
        },
      ],
    });
    assert.equal(politeNegatedNoSplit.status, "unknown");
    assert.ok(codesOf(politeNegatedNoSplit).includes("split-decision-unknown"));
  });

  test("TC-25: INV の理由文・説明文中の一般語（要確認フラグ・未決事項）を inv-pending と誤認しない", () => {
    const safeReasonBody = validWorkItemBody()
      .replace(
        "- INV-E1: 対象外（業務証跡の保存なし）",
        "- INV-E1: 対象外（要確認フラグの保存なし）",
      )
      .replace("- INV-C1: 発動（AC-01）", "- INV-C1: 発動（AC-01、未決事項の扱いを含む）");

    const passResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: safeReasonBody,
      labels: ["complexity:mid"],
    });
    assert.equal(passResult.status, "pass", JSON.stringify(passResult.diagnostics, null, 2));

    // ステータス冒頭が未決・要確認の場合は引き続き inv-pending を検出する。
    const realPendingBody = validWorkItemBody().replace(
      "- INV-E1: 対象外（業務証跡の保存なし）",
      "- INV-E1: 要確認（証跡の要否を精査中）",
    );
    const pendingResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: realPendingBody,
      labels: ["complexity:mid"],
    });
    assert.equal(pendingResult.status, "invalid");
    assert.ok(
      pendingResult.diagnostics.some((d) => d.code === "inv-pending" && d.location === "INV-E1"),
    );
  });

  test("TC-26: スラッシュ省略参照（AC-01/99）の不存在 AC を検出し、403/404 は誤爆しない", () => {
    const slashUnknownRef = validWorkItemBody().replace(
      "- INV-T1: 発動（AC-01, AC-02）",
      "- INV-T1: 発動（AC-01/99）",
    );
    const failResult = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: slashUnknownRef,
      labels: ["complexity:mid"],
    });
    assert.equal(failResult.status, "invalid");
    assert.ok(
      failResult.diagnostics.some((d) => d.code === "ac-ref-not-found" && d.location === "AC-99"),
    );

    const slashValidRef = validWorkItemBody().replace(
      "- INV-T1: 発動（AC-01, AC-02）",
      "- INV-T1: 発動（AC-01/02）",
    );
    assert.equal(
      checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body: slashValidRef,
        labels: ["complexity:mid"],
      }).status,
      "pass",
    );
  });

  test("TC-27: splitDecision の自己申告（no-split）がコメントの分割必要・未確定を上書きしない", () => {
    const conflictSplitRequired = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["complexity:high"],
      comments: [
        {
          body: "## 事前調査パック\n- 関連ファイル: `a.mts`\n- AC とのギャップ: あり\n- 分割判定: 分割必要",
        },
      ],
      commentsComplete: true,
      splitDecision: "no-split",
    });
    assert.equal(conflictSplitRequired.status, "invalid");
    assert.ok(codesOf(conflictSplitRequired).includes("split-required"));

    const conflictUnknown = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["complexity:high"],
      comments: [
        {
          body: "## 事前調査パック\n- 関連ファイル: `a.mts`\n- AC とのギャップ: あり\n- 分割不要とは言えない",
        },
      ],
      commentsComplete: true,
      splitDecision: "no-split",
    });
    assert.equal(conflictUnknown.status, "unknown");
    assert.ok(codesOf(conflictUnknown).includes("split-decision-unknown"));
  });

  test("TC-28: 難易度ラベルの前後空白・大文字小文字ゆれを正規化して認識する", () => {
    for (const labels of [[" complexity:mid "], ["Complexity:Mid"], ["  COMPLEXITY:LOW  "]]) {
      const res = checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body: validWorkItemBody(),
        labels,
      });
      assert.equal(res.status, "pass", `${JSON.stringify(labels)} は pass になるべき`);
    }
  });

  test("TC-29: 主要セクション見出しの重複（例: 受入条件が2節）は pass にせず unknown で人照合へ返す", () => {
    const duplicatedAcSection = `${validWorkItemBody()}\n\n### 受入条件\nなし\n`;
    const res = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: duplicatedAcSection,
      labels: ["complexity:mid"],
    });
    assert.equal(res.status, "unknown");
    assert.equal(res.canProceedToHumanReview, false);
    assert.ok(codesOf(res).includes("duplicate-section"));
  });

  test("TC-30: 調査パック見出し配下の分割判定行・未実施・プレースホルダや未添付/省略文では pass させない", () => {
    const baseHigh: ReadinessInput = {
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement", "complexity:high"],
      commentsComplete: true,
    };

    for (const commentBody of [
      "### 事前調査パック\n未実施\n分割不要。",
      "### 事前調査パック\n分割不要。",
      "### 事前調査パック\n作成予定\n分割不要。",
      "### 事前調査パック\nあとで書く\n分割不要。",
      "### 事前調査パック\nXXX\n分割不要。",
      "調査パックは未添付。分割判定: 分割不要",
      "調査パックは省略する。分割判定: 分割不要",
    ]) {
      const res = checkReadiness({
        ...baseHigh,
        comments: [{ body: commentBody }],
      });
      assert.equal(res.status, "invalid", `${commentBody} は invalid になるべき`);
      assert.ok(
        codesOf(res).includes("high-research-pack-missing"),
        `${commentBody} に high-research-pack-missing が必要: ${JSON.stringify(res.diagnostics)}`,
      );
    }
  });

  test("TC-31: 括弧包みプレースホルダおよび自由形式プレースホルダ（XXX / あとで書く / 未記入です）を AC・メタデータとも invalid にする", () => {
    for (const placeholderAc of [
      "- [ ] AC-01: （...）",
      "- [ ] AC-01: （未定）",
      "- [ ] AC-01: XXX",
      "- [ ] AC-01: あとで書く",
      "- [ ] AC-01: 未記入です",
    ]) {
      const body = validWorkItemBody().replace(
        "- [ ] AC-01（対応: 基本-1）: 必須項目の欠落を理由コード付きで報告する。",
        placeholderAc,
      );
      const res = checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body,
        labels: ["complexity:mid"],
      });
      assert.equal(res.status, "invalid", `${placeholderAc} は invalid になるべき`);
      assert.ok(
        res.diagnostics.some((d) => d.code === "ac-description-empty" && d.location === "AC-01"),
      );
    }

    for (const [est, rat] of [
      ["（...）", "（未定）"],
      ["XXX", "あとで書く"],
      ["未記入です", "（TBD）"],
    ]) {
      const body = validWorkItemBody()
        .replace(
          "- changed_files_estimate\n  - `.agents/skills/issue-refinement/scripts/check-readiness.mts`",
          `- changed_files_estimate: ${est}`,
        )
        .replace(
          "- complexity_rationale: 複数ファイルにまたがる読み取り専用検査とテストのため mid。",
          `- complexity_rationale: ${rat}`,
        );
      const res = checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body,
        labels: ["complexity:mid"],
      });
      assert.equal(res.status, "invalid");
      assert.ok(codesOf(res).includes("changed-files-estimate-missing"));
      assert.ok(codesOf(res).includes("complexity-rationale-missing"));
    }
  });

  test("TC-32: 未決事項の否定形・解消表明（未決はない / なし（未決は解消済み） / 検討中のものはない）を誤検出しない", () => {
    for (const clearText of ["未決はない", "なし（未決は解消済み）", "検討中のものはない"]) {
      const body = validWorkItemBody().replace("### 未決事項\nなし", `### 未決事項\n${clearText}`);
      const res = checkReadiness({
        issueType: "work_item",
        scope: "implementation",
        body,
        labels: ["complexity:mid"],
      });
      assert.equal(
        res.status,
        "pass",
        `${clearText} は pass になるべき: ${JSON.stringify(res.diagnostics)}`,
      );
    }

    // 解消表明と未解消の残件が同居する括弧注記は引き続き invalid。
    const mixedNote = validWorkItemBody().replace(
      "### 未決事項\nなし",
      "### 未決事項\nなし（未決は解消済みだが1件要確認）",
    );
    const mixedRes = checkReadiness({
      issueType: "work_item",
      scope: "implementation",
      body: mixedNote,
      labels: ["complexity:mid"],
    });
    assert.equal(mixedRes.status, "invalid");
    assert.ok(codesOf(mixedRes).includes("open-questions-remaining"));
  });

  test("TC-33: 分割判定の同義表現（分割はしない / 分割しなくてよい / 要分割ではない）を no-split として認識し、否定・未決は unknown に倒す", () => {
    const baseHigh: ReadinessInput = {
      issueType: "work_item",
      scope: "implementation",
      body: validWorkItemBody(),
      labels: ["enhancement", "complexity:high"],
      commentsComplete: true,
    };

    for (const phrase of ["分割はしない", "分割しなくてよい", "要分割ではない"]) {
      const res = checkReadiness({
        ...baseHigh,
        comments: [
          {
            body: `## 事前調査パック\n- 関連ファイル: \`a.mts\`\n- AC とのギャップ: なし\n- ${phrase}`,
          },
        ],
      });
      assert.equal(
        res.status,
        "pass",
        `${phrase} は pass になるべき: ${JSON.stringify(res.diagnostics)}`,
      );
    }

    const negatedSynonym = checkReadiness({
      ...baseHigh,
      comments: [
        {
          body: "## 事前調査パック\n- 関連ファイル: `a.mts`\n- AC とのギャップ: なし\n- 分割はしないとは言えない",
        },
      ],
    });
    assert.equal(negatedSynonym.status, "unknown");
    assert.ok(codesOf(negatedSynonym).includes("split-decision-unknown"));
  });
});
