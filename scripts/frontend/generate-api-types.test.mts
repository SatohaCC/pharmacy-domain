import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  checkApiTypes,
  computeApiTypesInputHash,
  generateApiTypes,
  type OpenApiDocument,
  openApiToTypeScript,
} from "./generate-api-types.mts";

const ROOT = path.resolve(import.meta.dirname, "../..");

test("OpenAPI スキーマのプリミティブ・Union・参照・オブジェクトを決定論的に変換する", () => {
  const spec: OpenApiDocument = {
    paths: {
      "/api/items": {
        get: {
          parameters: [
            { name: "limit", in: "query", required: false, schema: { type: "integer" } },
          ],
          responses: {
            "200": {
              content: {
                "application/json": {
                  schema: {
                    type: "array",
                    items: { $ref: "#/components/schemas/Item" },
                  },
                },
              },
            },
          },
        },
        post: {
          requestBody: {
            required: true,
            content: {
              "application/json": {
                schema: { $ref: "#/components/schemas/CreateItem" },
              },
            },
          },
          responses: {
            "204": {},
          },
        },
      },
    },
    components: {
      schemas: {
        CreateItem: {
          type: "object",
          required: ["name"],
          properties: {
            name: { type: "string" },
            note: { anyOf: [{ type: "string" }, { type: "null" }] },
            role: { enum: ["admin", "user"] },
          },
        },
        Item: {
          type: "object",
          required: ["id", "status"],
          properties: {
            id: { type: "string" },
            status: { const: "active", type: "string" },
            meta: { type: "object", additionalProperties: { type: "string" } },
          },
        },
      },
    },
  };

  const first = openApiToTypeScript(spec);
  const second = openApiToTypeScript(spec);

  assert.equal(first, second);
  assert.equal(first.includes("\r\n"), false);
  assert.match(first, /"/);
  assert.match(first, /note\?: string \| null;/);
  assert.match(first, /role\?: "admin" \| "user";/);
  assert.match(first, /status: "active";/);
  assert.match(first, /\[key: string\]: string;/);
  assert.match(first, /"application\/json": Array<components\["schemas"\]\["Item"\]>;/);
  assert.match(first, /requestBody: \{/);
  assert.match(first, /204: \{\s+content\?: never;\s+\};/);
});

test("allOf で Union を含む複数メンバーを結合する際に各メンバーを括弧で囲む", () => {
  const spec: OpenApiDocument = {
    components: {
      schemas: {
        Item: { type: "string" },
        SingleAllOf: {
          allOf: [{ $ref: "#/components/schemas/Item" }],
        },
        UnionIntersection: {
          allOf: [
            {
              anyOf: [
                { type: "object", required: ["a"], properties: { a: { type: "string" } } },
                { type: "object", required: ["b"], properties: { b: { type: "string" } } },
              ],
            },
            { type: "object", required: ["id"], properties: { id: { type: "string" } } },
          ],
        },
      },
    },
  };

  const output = openApiToTypeScript(spec);

  assert.match(output, /SingleAllOf: components\["schemas"\]\["Item"\];/);
  assert.match(
    output,
    /UnionIntersection: \(\{\s+a: string;\s+\} \| \{\s+b: string;\s+\}\) & \(\{\s+id: string;\s+\}\);/,
  );
});

test("現行の生成済み型ファイルに対して checkApiTypes が最新と判定する", () => {
  const result = checkApiTypes({ root: ROOT });

  assert.equal(result.upToDate, true);
});

const SIMPLE_SPEC: OpenApiDocument = {
  paths: {
    "/api/health": {
      get: {
        responses: {
          "200": {
            content: {
              "application/json": {
                schema: {
                  type: "object",
                  required: ["status"],
                  properties: { status: { type: "string" } },
                },
              },
            },
          },
        },
      },
    },
  },
};

test("ドリフトした型ファイルに対して checkApiTypes が差分ありと判定する", () => {
  const tempDir = mkdtempSync(path.join(os.tmpdir(), "api-types-test-"));
  try {
    const targetPath = path.join(tempDir, "schema.d.ts");
    writeFileSync(targetPath, "// drifted\n", "utf8");

    const result = checkApiTypes({ root: ROOT, targetPath, spec: SIMPLE_SPEC });

    assert.equal(result.upToDate, false);
    assert.equal(result.cacheHit, false);
  } finally {
    rmSync(tempDir, { recursive: true, force: true });
  }
});

test("generateApiTypes で一時ファイルへ生成した直後は checkApiTypes が最新と判定する", () => {
  const tempDir = mkdtempSync(path.join(os.tmpdir(), "api-types-test-"));
  try {
    const outputPath = path.join(tempDir, "schema.d.ts");
    generateApiTypes({ root: ROOT, outputPath, spec: SIMPLE_SPEC });

    const result = checkApiTypes({ root: ROOT, targetPath: outputPath, spec: SIMPLE_SPEC });

    assert.equal(result.upToDate, true);
    assert.equal(result.cacheHit, false);
  } finally {
    rmSync(tempDir, { recursive: true, force: true });
  }
});

test("入力ハッシュがキャッシュと一致すれば Python を起動せず最新扱いとなり、変更で失効する", () => {
  const tempDir = mkdtempSync(path.join(os.tmpdir(), "api-types-cache-"));
  try {
    const appDir = path.join(tempDir, "backend", "app");
    const targetPath = path.join(tempDir, "frontend", "src", "shared", "lib", "api", "schema.d.ts");
    const cachePath = path.join(tempDir, ".cache", "api-types.hash");
    mkdirSync(appDir, { recursive: true });
    mkdirSync(path.dirname(targetPath), { recursive: true });
    mkdirSync(path.dirname(cachePath), { recursive: true });
    writeFileSync(path.join(appDir, "main.py"), "app = 1\n", "utf8");
    writeFileSync(targetPath, "export type paths = Record<string, never>;\n", "utf8");

    const initialHash = computeApiTypesInputHash(tempDir, targetPath);
    writeFileSync(cachePath, `${initialHash}\n`, "utf8");

    // backend/.venv が存在しない tempDir でもキャッシュ一致なら Python を起動せず成功する。
    const hit = checkApiTypes({ root: tempDir, targetPath, cachePath });
    assert.equal(hit.upToDate, true);
    assert.equal(hit.cacheHit, true);

    // backend/app/*.py の変更でハッシュが失効し、Python 解決へ進む。
    writeFileSync(path.join(appDir, "main.py"), "app = 2\n", "utf8");
    assert.notEqual(computeApiTypesInputHash(tempDir, targetPath), initialHash);
    assert.throws(() => checkApiTypes({ root: tempDir, targetPath, cachePath }), /Python/);

    // 元に戻して schema.d.ts を書き換えた場合もキャッシュが失効する。
    writeFileSync(path.join(appDir, "main.py"), "app = 1\n", "utf8");
    writeFileSync(targetPath, "// changed\n", "utf8");
    assert.notEqual(computeApiTypesInputHash(tempDir, targetPath), initialHash);
    assert.throws(() => checkApiTypes({ root: tempDir, targetPath, cachePath }), /Python/);
    assert.equal(readFileSync(cachePath, "utf8").trim(), initialHash);

    // schema.d.ts が欠落している場合は <missing> ハッシュが一致してもキャッシュヒットしない。
    rmSync(targetPath, { force: true });
    writeFileSync(cachePath, `${computeApiTypesInputHash(tempDir, targetPath)}\n`, "utf8");
    assert.throws(() => checkApiTypes({ root: tempDir, targetPath, cachePath }), /Python/);
  } finally {
    rmSync(tempDir, { recursive: true, force: true });
  }
});
