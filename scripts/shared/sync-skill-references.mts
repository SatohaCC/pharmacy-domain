import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const DEFAULT_SHARED_SKILL_MAPPING: Record<string, string[]> = {
  "verification-evidence.md": ["dev-workflow", "tdd-green-impl", "test-design", "e2e-testing"],
  "label-and-complexity.md": ["dev-workflow", "github-issue-workflow", "issue-refinement"],
  "review-eligibility-and-retrospective.md": ["dev-workflow", "code-review", "git-commit"],
};

export interface SyncOptions {
  rootDir?: string;
  mapping?: Record<string, string[]>;
  check?: boolean;
}

export interface SyncResult {
  updated: string[];
  unchanged: string[];
  drifted: string[];
}

export function buildGeneratedHeader(fileName: string): string {
  return `<!-- GENERATED FROM .agents/references/shared/${fileName} — DO NOT EDIT DIRECTLY -->\n\n`;
}

export function syncSkillReferences(options: SyncOptions = {}): SyncResult {
  const rootDir =
    options.rootDir ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
  const mapping = options.mapping ?? DEFAULT_SHARED_SKILL_MAPPING;
  const checkOnly = options.check ?? false;

  const sharedDir = path.join(rootDir, ".agents", "references", "shared");
  const skillsDir = path.join(rootDir, ".agents", "skills");

  const updated: string[] = [];
  const unchanged: string[] = [];
  const drifted: string[] = [];

  for (const [fileName, targetSkills] of Object.entries(mapping)) {
    const sourcePath = path.join(sharedDir, fileName);
    if (!existsSync(sourcePath)) {
      throw new Error(`Shared reference not found: ${sourcePath}`);
    }
    const sourceContent = readFileSync(sourcePath, "utf8").replace(/\r\n/g, "\n");
    const expectedContent = `${buildGeneratedHeader(fileName)}${sourceContent}`;

    for (const skillName of targetSkills) {
      const skillMdPath = path.join(skillsDir, skillName, "SKILL.md");
      if (!existsSync(skillMdPath)) {
        throw new Error(`Target skill not found: ${skillMdPath}`);
      }
      const targetDir = path.join(skillsDir, skillName, "references");
      const targetPath = path.join(targetDir, fileName);
      const currentContent = existsSync(targetPath)
        ? readFileSync(targetPath, "utf8").replace(/\r\n/g, "\n")
        : null;

      if (currentContent === expectedContent) {
        unchanged.push(targetPath);
        continue;
      }

      if (checkOnly) {
        drifted.push(targetPath);
        continue;
      }

      mkdirSync(targetDir, { recursive: true });
      writeFileSync(targetPath, expectedContent, "utf8");
      updated.push(targetPath);
    }
  }

  return { updated, unchanged, drifted };
}

function main(): void {
  const args = new Set(process.argv.slice(2));
  const checkOnly = args.has("--check");
  const result = syncSkillReferences({ check: checkOnly });

  if (checkOnly) {
    if (result.drifted.length > 0) {
      console.error(
        `Shared skill references drifted (${result.drifted.length}):\n${result.drifted.join("\n")}`,
      );
      process.exitCode = 1;
      return;
    }
    console.log(`Shared skill references are in sync (${result.unchanged.length} files).`);
    return;
  }

  console.log(
    `Synced skill references: ${result.updated.length} updated, ${result.unchanged.length} unchanged.`,
  );
}

const isMain =
  process.argv[1] !== undefined && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isMain) {
  main();
}
