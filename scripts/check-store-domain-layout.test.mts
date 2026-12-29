import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { checkDomainLayout, TEMPORARY_EXEMPTIONS } from "./check-store-domain-layout.mts";

test("現行 backend/app/domain は一時免除14件を含め違反0件で通過する", () => {
  const repoRoot = path.resolve(import.meta.dirname, "..");
  const violations = checkDomainLayout(repoRoot);
  assert.deepEqual(violations, []);
});

test("一時免除リストは14件すべてに理由が記載されている", () => {
  const entries = Object.entries(TEMPORARY_EXEMPTIONS);
  assert.equal(entries.length, 14);
  for (const [file, reason] of entries) {
    assert.ok(reason.trim().length > 0, `${file} の免除理由が空です`);
  }
});

test("標準外ファイルとサブパッケージの新規追加を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-test-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    const subDir = path.join(ctxDir, "subpkg");
    mkdirSync(subDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "");
    writeFileSync(path.join(ctxDir, "extra_topic.py"), "");
    writeFileSync(path.join(subDir, "nested.py"), "");

    const violations = checkDomainLayout(root, {}, {});
    const files = violations.map((v) => v.file).sort();
    assert.deepEqual(files, [
      "backend/app/domain/sample/extra_topic.py",
      "backend/app/domain/sample/subpkg/nested.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("理由が空の一時免除は違反として検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-reason-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "extra.py"), "");
    const violations = checkDomainLayout(
      root,
      {
        "backend/app/domain/sample/extra.py": "   ",
      },
      {},
    );
    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/extra.py");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("domain 直下の __init__.py 以外の .py ファイルを検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-root-"));
  try {
    const domainDir = path.join(root, "backend/app/domain");
    mkdirSync(domainDir, { recursive: true });
    writeFileSync(path.join(domainDir, "__init__.py"), "");
    writeFileSync(path.join(domainDir, "stray.py"), "");

    const violations = checkDomainLayout(root, {}, {});
    assert.deepEqual(
      violations.map((v) => v.file),
      ["backend/app/domain/stray.py"],
    );
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("identifiers.py 以外に新規定義された EntityId サブクラスを検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-id-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "identifiers.py"), "class OkId(EntityId):\n    pass\n");
    writeFileSync(path.join(ctxDir, "entities.py"), "class BadId(EntityId):\n    pass\n");

    const violations = checkDomainLayout(root, {}, {});
    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /BadId/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("多重継承で第一基底以外に EntityId を持つ公開ID定義を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-multi-base-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      ["class Mixin:", "    pass", "", "class B(Mixin, EntityId):", "    pass", ""].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bB\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("修飾名で EntityId を継承する公開ID定義を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-qualified-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "import app.domain.foundation.identifiers as ids",
        "",
        "class C(ids.EntityId):",
        "    pass",
        "",
      ].join("\n"),
    );
    writeFileSync(
      path.join(ctxDir, "services.py"),
      ["class BareQualifiedId(ids.EntityId):", "    pass", ""].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    const sorted = [...violations].sort((a, b) => a.file.localeCompare(b.file));
    assert.equal(sorted.length, 2);
    assert.equal(sorted[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(sorted[0]?.reason ?? "", /\bC\b/);
    assert.equal(sorted[1]?.file, "backend/app/domain/sample/services.py");
    assert.match(sorted[1]?.reason ?? "", /\bBareQualifiedId\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("クラス内・関数内にネストされた EntityId サブクラス定義を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-nested-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "class Outer:",
        "    class NestedId(EntityId):",
        "        pass",
        "",
        "def make():",
        "    class LocalId(EntityId):",
        "        pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 2);
    assert.ok(violations.every((v) => v.file === "backend/app/domain/sample/entities.py"));
    assert.ok(violations.some((v) => /\bNestedId\b/.test(v.reason)));
    assert.ok(violations.some((v) => /\bLocalId\b/.test(v.reason)));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("配置・公開IDの一時免除理由に追跡 Issue 番号が含まれない場合は違反として検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-issue-ref-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "extra_a.py"), "");
    writeFileSync(path.join(ctxDir, "extra_b.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "class LegacyAId(EntityId):",
        "    pass",
        "",
        "class LegacyBId(EntityId):",
        "    pass",
        "",
      ].join("\n"),
    );
    const exemptions = {
      "backend/app/domain/sample/extra_a.py": "移設予定",
      "backend/app/domain/sample/extra_b.py": "#0",
    };
    const idExemptions = {
      "backend/app/domain/sample/entities.py:LegacyAId": "移設予定",
      "backend/app/domain/sample/entities.py:LegacyBId": "#0",
    };

    const violations = checkDomainLayout(root, exemptions, idExemptions);

    assert.deepEqual(violations.map((v) => v.file).sort(), [
      "backend/app/domain/sample/entities.py:LegacyAId",
      "backend/app/domain/sample/entities.py:LegacyBId",
      "backend/app/domain/sample/extra_a.py",
      "backend/app/domain/sample/extra_b.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("配置の一時免除で実在しないファイルや標準ファイルを指す stale exemption を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-stale-file-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "");
    const exemptions = {
      "backend/app/domain/sample/ghost.py": "#849 移設済み",
      "backend/app/domain/sample/entities.py": "#849 標準ファイルへの不要免除",
    };

    const violations = checkDomainLayout(root, exemptions, {});

    assert.deepEqual(violations.map((v) => v.file).sort(), [
      "backend/app/domain/sample/entities.py",
      "backend/app/domain/sample/ghost.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("公開IDの一時免除で実在しないファイル・未定義クラス・非EntityIdクラスを指す stale exemption を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-stale-id-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      ["class RegularEntity:", "    pass", ""].join("\n"),
    );
    const idExemptions = {
      "backend/app/domain/sample/ghost_id.py:GhostId": "#849 移設済み",
      "backend/app/domain/sample/entities.py:MissingId": "#849 削除済み",
      "backend/app/domain/sample/entities.py:RegularEntity": "#849 通常クラスへの不要免除",
    };

    const violations = checkDomainLayout(root, {}, idExemptions);

    assert.deepEqual(violations.map((v) => v.file).sort(), [
      "backend/app/domain/sample/entities.py:MissingId",
      "backend/app/domain/sample/entities.py:RegularEntity",
      "backend/app/domain/sample/ghost_id.py:GhostId",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("identifiers.py 以外での間接サブクラス定義を検出し identifiers.py 内の間接サブクラスは許可する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-indirect-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "identifiers.py"),
      [
        "class CarePatientId(EntityId):",
        "    pass",
        "",
        "class SubPatientId(CarePatientId):",
        "    pass",
        "",
      ].join("\n"),
    );
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "import app.domain.sample.identifiers as ids",
        "from app.domain.sample.identifiers import CarePatientId as BasePid",
        "",
        "class D(CarePatientId):",
        "    pass",
        "",
        "class E(ids.CarePatientId):",
        "    pass",
        "",
        "class F(BasePid):",
        "    pass",
        "",
        "class Mid(CarePatientId):",
        "    pass",
        "",
        "class Leaf(Mid):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 5);
    assert.ok(violations.every((v) => v.file === "backend/app/domain/sample/entities.py"));
    for (const className of ["D", "E", "F", "Mid", "Leaf"]) {
      assert.ok(
        violations.some((v) => new RegExp(`\\b${className}\\b`).test(v.reason)),
        `間接サブクラス ${className} が検出されていません`,
      );
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("文字列・docstring・コメント内の類似記述や EntityId 非継承クラスを誤検出しない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-no-false-pos-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "identifiers.py"),
      ["class CarePatientId(EntityId):", "    pass", ""].join("\n"),
    );
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        '"""',
        "class FakeDocId(EntityId):",
        "    pass",
        '"""',
        "",
        'SAMPLE = """',
        "class FakeId(EntityId):",
        "    pass",
        "class FakeSub(CarePatientId):",
        "    pass",
        '"""',
        "",
        'SINGLE = "class FakeInlineId(EntityId): pass"',
        "",
        "# class FakeCommentId(EntityId):",
        "# class FakeCommentSub(CarePatientId):",
        "",
        "class LocalBase:",
        "    pass",
        "",
        "class LocalChild(LocalBase):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.deepEqual(violations, []);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("添字基底・単純代入エイリアス・相対importの間接サブクラスを検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-subsyntax-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "identifiers.py"),
      "class CarePatientId(EntityId):\n    pass\n",
    );
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from .identifiers import CarePatientId",
        "",
        "BaseId = EntityId",
        "",
        "class SubId(EntityId[str]):",
        "    pass",
        "",
        "class AliasId(BaseId):",
        "    pass",
        "",
        "class RelId(CarePatientId):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 3);
    assert.ok(violations.every((v) => v.file === "backend/app/domain/sample/entities.py"));
    for (const className of ["SubId", "AliasId", "RelId"]) {
      assert.ok(
        violations.some((v) => new RegExp(`\\b${className}\\b`).test(v.reason)),
        `サブクラス ${className} が検出されていません`,
      );
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("ローカル遮蔽・非EntityIdソースimportを誤検出せず構文エラーは明示違反にする", () => {
  const shadowRoot = mkdtempSync(path.join(tmpdir(), "domain-layout-shadow-"));
  try {
    const ctxDir = path.join(shadowRoot, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from other.place import EntityId as ForeignEntityId",
        "",
        "class EntityId:",
        "    pass",
        "",
        "class ShadowId(EntityId):",
        "    pass",
        "",
        "class ForeignId(ForeignEntityId):",
        "    pass",
        "",
      ].join("\n"),
    );

    assert.deepEqual(checkDomainLayout(shadowRoot, {}, {}), []);
  } finally {
    rmSync(shadowRoot, { recursive: true, force: true });
  }

  const syntaxRoot = mkdtempSync(path.join(tmpdir(), "domain-layout-syntax-"));
  try {
    const ctxDir = path.join(syntaxRoot, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "class Broken(:\n");

    const violations = checkDomainLayout(syntaxRoot, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /構文エラー/);
  } finally {
    rmSync(syntaxRoot, { recursive: true, force: true });
  }
});

test("出現順のローカル遮蔽と関数内importを区別し Missed のみを検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-order-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from app.domain.foundation.identifiers import EntityId",
        "",
        "class Missed(EntityId):",
        "    pass",
        "",
        "class EntityId:",
        "    pass",
        "",
        "class AfterLocal(EntityId):",
        "    pass",
        "",
        "def make():",
        "    from other import EntityId",
        "",
        "    class Inside(EntityId):",
        "        pass",
        "",
        "class AfterFunc(EntityId):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bMissed\b/);
    assert.ok(!/\bAfterLocal\b/.test(violations[0]?.reason ?? ""));
    assert.ok(!/\bInside\b/.test(violations[0]?.reason ?? ""));
    assert.ok(!/\bAfterFunc\b/.test(violations[0]?.reason ?? ""));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("ドメイン外の同名シンボルを明示importした継承を誤検出しない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-foreign-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "identifiers.py"),
      ["class CarePatientId(EntityId):", "    pass", ""].join("\n"),
    );
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from other.place import CarePatientId",
        "",
        "import other.place as ext",
        "",
        "class FromSymbol(CarePatientId):",
        "    pass",
        "",
        "class FromModule(ext.CarePatientId):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.deepEqual(violations, []);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("6段以上の別名再エクスポート連鎖を検出し循環再エクスポートでも停止する", () => {
  const chainRoot = mkdtempSync(path.join(tmpdir(), "domain-layout-chain-"));
  try {
    const ctxDir = path.join(chainRoot, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    const chainFiles: [string, string][] = [
      ["identifiers.py", "class CarePatientId(EntityId):\n    pass\n"],
      ["exceptions.py", "from .identifiers import CarePatientId as Re1\n"],
      ["primitives.py", "from .exceptions import Re1 as Re2\n"],
      ["value_objects.py", "from .primitives import Re2 as Re3\n"],
      ["entities.py", "from .value_objects import Re3 as Re4\n"],
      ["repositories.py", "from .entities import Re4 as Re5\n"],
      ["services.py", "from .repositories import Re5 as Re6\n"],
      ["history.py", "from .services import Re6 as Re7\n"],
      ["__init__.py", "from .history import Re7\n\nclass ChainId(Re7):\n    pass\n"],
    ];
    for (const [name, content] of chainFiles) {
      writeFileSync(path.join(ctxDir, name), content);
    }

    const violations = checkDomainLayout(chainRoot, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/__init__.py");
    assert.match(violations[0]?.reason ?? "", /\bChainId\b/);
  } finally {
    rmSync(chainRoot, { recursive: true, force: true });
  }

  const cycleRoot = mkdtempSync(path.join(tmpdir(), "domain-layout-cycle-"));
  try {
    const ctxDir = path.join(cycleRoot, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "exceptions.py"), "from .primitives import LoopId\n");
    writeFileSync(path.join(ctxDir, "primitives.py"), "from .exceptions import LoopId\n");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from .exceptions import LoopId",
        "",
        "class CycleId(LoopId):",
        "    pass",
        "",
        "LoopAliasA = LoopAliasB",
        "LoopAliasB = LoopAliasA",
        "",
        "class AliasCycleId(LoopAliasA):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(cycleRoot, {}, {});

    assert.deepEqual(violations, []);
  } finally {
    rmSync(cycleRoot, { recursive: true, force: true });
  }
});

test("UTF-8 BOM付きPythonファイルを構文エラーにせず EntityIdサブクラスを検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-bom-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "\uFEFFclass BomId(EntityId):\n    pass\n");
    writeFileSync(path.join(ctxDir, "services.py"), "\uFEFFclass Regular:\n    pass\n");

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bBomId\b/);
    assert.ok(!/構文エラー/.test(violations[0]?.reason ?? ""));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("クラス本体で遮蔽した名前がメソッド内クラス定義へ漏れない（LEGB 規則）", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-class-scope-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from app.domain.foundation.identifiers import EntityId",
        "",
        "class Outer:",
        "    class EntityId:",
        "        pass",
        "",
        "    class ShadowedInBody(EntityId):",
        "        pass",
        "",
        "    def method(self):",
        "        class MissedInMethod(EntityId):",
        "            pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bMissedInMethod\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("同修飾名のクラスを再定義しても重複報告せず後続の通常クラスを誤検出しない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-redef-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "class Repeated(EntityId):",
        "    pass",
        "",
        "class Repeated:",
        "    pass",
        "",
        "class FalsePositive(Repeated):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bRepeated\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("別名エイリアスの自己再代入後も元の EntityId サブクラス継承を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-alias-rebind-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "from app.domain.foundation.identifiers import EntityId",
        "",
        "Base = EntityId",
        "Base = Base",
        "",
        "class MissedAfterRebinding(Base):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bMissedAfterRebinding\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("try/except および if/else 分岐の代替束縛をマージし ID 継承を見逃さない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-branch-merge-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "try:",
        "    from app.domain.foundation.identifiers import EntityId",
        "except ImportError:",
        "    EntityId = object",
        "",
        "class TryBadId(EntityId):",
        "    pass",
        "",
        "flag = True",
        "if flag:",
        "    Base = EntityId",
        "else:",
        "    Base = object",
        "",
        "class IfBadId(Base):",
        "    pass",
        "",
        "try:",
        "    NonId = object",
        "except ImportError:",
        "    NonId = int",
        "",
        "class SafeNonId(NonId):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 2);
    assert.ok(violations.every((v) => v.file === "backend/app/domain/sample/entities.py"));
    assert.ok(violations.some((v) => /\bTryBadId\b/.test(v.reason)));
    assert.ok(violations.some((v) => /\bIfBadId\b/.test(v.reason)));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("ネストクラス本体から外側クラス名前空間を除外し正当な通常クラスを誤検出しない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-nested-class-scope-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "Base = object",
        "",
        "class Outer:",
        "    Base = EntityId",
        "",
        "    class DirectChild(Base):",
        "        pass",
        "",
        "    class Inner:",
        "        class Ordinary(Base):",
        "            pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/entities.py");
    assert.match(violations[0]?.reason ?? "", /\bDirectChild\b/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("タプル代入および条件式エイリアス経由の公開ID継承を検出し非IDは誤検出しない", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-tuple-ifexp-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(
      path.join(ctxDir, "entities.py"),
      [
        "BaseA, OtherA = EntityId, object",
        "flag = True",
        "BaseB = EntityId if flag else object",
        "",
        "class TupleBadId(BaseA):",
        "    pass",
        "",
        "class TupleOrdinary(OtherA):",
        "    pass",
        "",
        "class IfExpBadId(BaseB):",
        "    pass",
        "",
      ].join("\n"),
    );

    const violations = checkDomainLayout(root, {}, {});

    assert.equal(violations.length, 2);
    assert.ok(violations.every((v) => v.file === "backend/app/domain/sample/entities.py"));
    assert.ok(violations.some((v) => /\bTupleBadId\b/.test(v.reason)));
    assert.ok(violations.some((v) => /\bIfExpBadId\b/.test(v.reason)));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("免除理由の追跡 Issue 番号に英数字が続く形式は違反として検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-issue-boundary-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    mkdirSync(ctxDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "extra.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "class LegacyId(EntityId):\n    pass\n");

    const violations = checkDomainLayout(
      root,
      { "backend/app/domain/sample/extra.py": "#123abc 移設予定" },
      { "backend/app/domain/sample/entities.py:LegacyId": "#123abc 移設予定" },
    );

    assert.deepEqual(violations.map((v) => v.file).sort(), [
      "backend/app/domain/sample/entities.py:LegacyId",
      "backend/app/domain/sample/extra.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
