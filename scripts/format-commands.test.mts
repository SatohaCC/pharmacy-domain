import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("単一ファイルは整形のみ、一括処理は両環境とも安全な修正を行う", () => {
  const root = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
  const frontend = JSON.parse(
    readFileSync(new URL("../frontend/package.json", import.meta.url), "utf8"),
  );

  assert.equal(root.scripts.format, "pnpm format:frontend && pnpm format:backend");
  assert.equal(root.scripts["format:frontend"], "pnpm --filter frontend format");
  assert.equal(root.scripts["format:file:frontend"], "pnpm --filter frontend format:file");
  assert.equal(root.scripts["format:file:backend"], "pnpm -C backend exec ruff format");
  assert.equal(frontend.scripts["format:file"], "biome format --write");
  assert.match(frontend.scripts.format, /\bbiome check --write\b/);
  assert.match(root.scripts["format:backend"], /\bruff check --fix\b.*\bruff format \./);
  assert.doesNotMatch(frontend.scripts.format, /--unsafe/);
  assert.doesNotMatch(root.scripts["format:backend"], /--unsafe/);
});
