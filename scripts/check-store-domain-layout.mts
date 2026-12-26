import { readdirSync } from "node:fs";
import path from "node:path";

const directory = "backend/app/domain/store";
const allowedFiles = new Set([
  "__init__.py",
  "identifiers.py",
  "exceptions.py",
  "primitives.py",
  "value_objects.py",
  "entities.py",
  "history.py",
  "repositories.py",
  "services.py",
]);

for (const entry of readdirSync(new URL(`../${directory}/`, import.meta.url), {
  recursive: true,
  withFileTypes: true,
})) {
  if (entry.isDirectory() || !entry.name.endsWith(".py")) continue;
  const parent = path.relative(
    path.resolve(import.meta.dirname, "..", directory),
    entry.parentPath,
  );
  if (!parent && allowedFiles.has(entry.name)) continue;

  const file = [directory, ...parent.split(path.sep).filter(Boolean), entry.name].join("/");
  console.error(`${file}: 店舗ドメインの配置規約で許可されていないファイルです。`);
  process.exitCode = 1;
}
