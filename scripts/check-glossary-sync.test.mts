import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { resolvePythonExe } from "./check-layers.mts";

const root = path.resolve(import.meta.dirname, "..");
const checker = path.join(root, "scripts", "check-glossary-sync.py");

test("新規ドメインパッケージと抽象ドメイン型を用語集検査から除外しない", () => {
  const tempRoot = mkdtempSync(path.join(os.tmpdir(), "glossary-sync-check-"));
  const python = resolvePythonExe(root) ?? "python";
  const code = [
    "import ast, importlib.util, pathlib, sys",
    "spec = importlib.util.spec_from_file_location('glossary_sync', sys.argv[1])",
    "checker = importlib.util.module_from_spec(spec)",
    "spec.loader.exec_module(checker)",
    "root = pathlib.Path(sys.argv[2])",
    "checker.GLOSSARIES = {'docs/pharmacy/glossary.md': frozenset({'foundation'})}",
    "(root / 'backend/app/domain/new_context').mkdir(parents=True)",
    "(root / 'backend/app/domain/new_context/model.py').write_text('class NewContextModel:\\n    pass\\n', encoding='utf-8')",
    "(root / 'docs/pharmacy').mkdir(parents=True)",
    "glossary = root / 'docs/pharmacy/glossary.md'",
    "glossary.write_text('| ' + ' | '.join(checker.COLUMNS) + ' |\\n| ' + ' | '.join('---' for _ in checker.COLUMNS) + ' |\\n', encoding='utf-8')",
    "problems = checker.check(root)",
    "assert any('new_context' in problem for problem in problems), problems",
    "abstract = ast.parse('class AbstractModel:\\n    @abstractmethod\\n    def value(self):\\n        ...\\n').body[0]",
    "assert checker.is_model('foundation/models.py', abstract)",
  ].join("\n");
  try {
    const result = spawnSync(python, ["-B", "-X", "utf8", "-c", code, checker, tempRoot], {
      cwd: root,
      encoding: "utf8",
      timeout: 30_000,
    });
    assert.equal(result.status, 0, (result.stdout ?? "") + (result.stderr ?? ""));
  } finally {
    assert.equal(path.dirname(tempRoot), os.tmpdir());
    rmSync(tempRoot, { recursive: true, force: true });
  }
});
