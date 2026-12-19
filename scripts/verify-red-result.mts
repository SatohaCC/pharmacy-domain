import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { resolvePythonExe, runCaptured } from "./check-layers.mts";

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
      PYTHONPATH: undefined,
      PYTEST_ADDOPTS: undefined,
      PYTEST_PLUGINS: undefined,
    });
    if (result.status !== 0) throw new Error(result.output.trim() || "Red の再現に失敗しました");
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}
