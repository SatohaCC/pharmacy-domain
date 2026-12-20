import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { resolvePythonExe, runCaptured } from "./check-layers.mts";

/** Red の実失敗を再確認する範囲。pre-push と必須ゲート（CI）で同一定義を使う。 */
export const RED_FAILURE_SCOPE = "suite" as const;

export interface RedProbe {
  nodeid: string;
  message: string;
}

/** 想定した失敗結果に求める最小文字数。短い断片は別ケースの失敗にも一致しうるため。 */
export const MIN_EXPECTED_MESSAGE_LENGTH = 8;

export function parseRedProbe(testName: string | null, expectedFailure: string | null): RedProbe | null {
  const nodeid = testName?.trim();
  const message = expectedFailure?.match(/^AssertionError:\s*(\S.*)$/)?.[1]?.trim();
  if (!nodeid || !/^tests\/(?:[\w-]+\/)*(?:test_[\w-]+|[\w-]+_test)\.py::\S/.test(nodeid) || !message) {
    return null;
  }
  if (message.length < MIN_EXPECTED_MESSAGE_LENGTH) {
    return null;
  }
  return { nodeid, message };
}

/** Red SHA の作業ツリーを一時領域に展開し、変更前の実装で失敗を再現する。 */
export function verifyRedResult(root: string, sha: string, probe: RedProbe, scope: "case" | "suite"): void {
  const python = resolvePythonExe(root);
  if (!python) throw new Error("Red を再現するための backend 仮想環境がありません");
  if (!/^[a-f0-9]{40}$/.test(sha)) throw new Error("Red SHA には完全なコミット SHA が必要です");
  const temp = mkdtempSync(join(tmpdir(), "verify-red-"));
  try {
    const archive = join(temp, "red.tar");
    const checkout = join(temp, "source");
    mkdirSync(checkout);
    execFileSync("git", ["archive", "--format=tar", "--output", archive, sha], { cwd: root });
    execFileSync("tar", ["-xf", "red.tar", "-C", "source"], { cwd: temp });
    const result = runCaptured(python, [
      "-B", "-X", "utf8", join(root, "scripts", "verify-red-pytest.py"), probe.nodeid, probe.message, scope,
    ], join(checkout, "backend"), {
      ...process.env,
      GH_TOKEN: undefined,
      GITHUB_TOKEN: undefined,
      RED_FREEZE_STATUS_TOKEN: undefined,
      PYTHONPATH: undefined,
      PYTEST_ADDOPTS: undefined,
      PYTEST_PLUGINS: undefined,
    });
    if (result.status !== 0) throw new Error(result.output.trim() || "Red の再現に失敗しました");
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

export interface RedCommand {
  kind: "scripts" | "frontend-vitest" | "frontend-playwright";
  testPath: string;
}

/**
 * frontend / scripts の Red 実行コマンドを許可リストで解釈する。
 * シェル連結や任意コマンドは受理せず、対象テストファイルまで特定できる形に限る。
 */
export function parseRedCommand(command: string | null | undefined): RedCommand | null {
  const text = command?.trim() ?? "";
  const scripts = /^node --test (scripts\/[\w./-]+\.test\.mts)$/.exec(text);
  if (scripts && !scripts[1]!.includes("..")) return { kind: "scripts", testPath: scripts[1]! };
  const vitest =
    /^pnpm (?:--filter frontend|-C frontend) exec vitest run ((?:frontend\/)?src\/[\w./-]+\.test\.tsx?)$/.exec(text);
  if (vitest && !vitest[1]!.includes("..")) {
    const rel = vitest[1]!.startsWith("frontend/") ? vitest[1]! : `frontend/${vitest[1]!}`;
    return { kind: "frontend-vitest", testPath: rel };
  }
  const playwright =
    /^pnpm (?:--filter frontend|-C frontend) exec playwright test ((?:frontend\/)?(?:e2e|storybook-tests)\/[\w./-]+\.spec\.ts)$/.exec(
      text,
    );
  if (playwright && !playwright[1]!.includes("..")) {
    const rel = playwright[1]!.startsWith("frontend/") ? playwright[1]! : `frontend/${playwright[1]!}`;
    return { kind: "frontend-playwright", testPath: rel };
  }
  return null;
}

export interface RedFailureEvidence {
  command: string | null;
  expectedFailure: string | null;
  testPath: string;
  probe?: RedProbe;
}

/**
 * 承認された Red の実失敗を Red SHA のツリーで再現する。
 * backend は suite 範囲の pytest、frontend / scripts は許可リストの
 * ランナーで対象テストを実行し、想定した失敗断片を含む非ゼロ終了を確認する。
 */
export function verifyRedFailure(root: string, sha: string, evidence: RedFailureEvidence): void {
  if (evidence.probe) {
    verifyRedResult(root, sha, evidence.probe, RED_FAILURE_SCOPE);
    return;
  }
  const parsed = parseRedCommand(evidence.command);
  if (!parsed || parsed.testPath !== evidence.testPath) {
    throw new Error("Red 承認記録の実行コマンドが対象テストファイルと一致しません");
  }
  const expected = (evidence.expectedFailure ?? "").replace(/^AssertionError:\s*/, "").trim();
  if (expected.length < MIN_EXPECTED_MESSAGE_LENGTH) {
    throw new Error("Red 承認記録の想定した失敗結果が短すぎます");
  }
  if (!/^[a-f0-9]{40}$/.test(sha)) throw new Error("Red SHA には完全なコミット SHA が必要です");
  const temp = mkdtempSync(join(tmpdir(), "verify-red-"));
  try {
    const checkout = join(temp, "source");
    mkdirSync(checkout);
    execFileSync("git", ["archive", "--format=tar", "--output", join(temp, "red.tar"), sha], { cwd: root });
    execFileSync("tar", ["-xf", "red.tar", "-C", "source"], { cwd: temp });
    if (!existsSync(join(checkout, evidence.testPath))) {
      throw new Error("承認されたテストが Red ツリーにありません");
    }
    // 依存は現在の環境のものを借り、コードは Red ツリーのものだけを実行する。
    for (const rel of ["node_modules", join("frontend", "node_modules")]) {
      const source = join(root, rel);
      const destination = join(checkout, rel);
      if (existsSync(source) && !existsSync(destination)) {
        symlinkSync(source, destination, process.platform === "win32" ? "junction" : "dir");
      }
    }
    const env = {
      ...process.env,
      GH_TOKEN: undefined,
      GITHUB_TOKEN: undefined,
      RED_FREEZE_STATUS_TOKEN: undefined,
    };
    const result =
      parsed.kind === "scripts"
        ? runCaptured(process.execPath, ["--test", parsed.testPath], checkout, env)
        : runCaptured(
            "pnpm",
            parsed.kind === "frontend-vitest"
              ? ["--filter", "frontend", "exec", "vitest", "run", parsed.testPath.slice("frontend/".length)]
              : ["--filter", "frontend", "exec", "playwright", "test", parsed.testPath.slice("frontend/".length)],
            checkout,
            env,
          );
    if (result.status === 0 || !result.output.includes(expected)) {
      throw new Error(
        `承認された Red の失敗を再現できませんでした: ${evidence.testPath}\n${result.output.trim().slice(-2000)}`,
      );
    }
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}
