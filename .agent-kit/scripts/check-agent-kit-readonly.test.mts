import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import {
  ALLOW_EDIT_TRAILER,
  checkBaseGuard,
  checkStagedGuard,
  main,
} from "./check-agent-kit-readonly.mts";

interface TempRepo {
  root: string;
  git: (...args: string[]) => string;
}

/** 検証用の最小 Git リポジトリを用意する。 */
function initRepo(): TempRepo {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-guard-test-"));
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  git("init", "--quiet", "--initial-branch=main");
  git("config", "--local", "user.name", "Test");
  git("config", "--local", "user.email", "test@example.invalid");
  git("config", "--local", "commit.gpgsign", "false");
  return { root, git };
}

/** 許可環境変数を除去した状態で実行し、元の値を復元する。 */
function withCleanAllowEnv<T>(fn: () => T): T {
  const prev = process.env.ALLOW_AGENT_KIT_EDIT;
  delete process.env.ALLOW_AGENT_KIT_EDIT;
  try {
    return fn();
  } finally {
    if (prev === undefined) {
      delete process.env.ALLOW_AGENT_KIT_EDIT;
    } else {
      process.env.ALLOW_AGENT_KIT_EDIT = prev;
    }
  }
}

/** 一時リポジトリを用意し、終了後に削除する。 */
function withRepo(fn: (repo: TempRepo) => void): void {
  const repo = initRepo();
  try {
    withCleanAllowEnv(() => fn(repo));
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
}

/** ガード設定ファイルを書き込む。 */
function writeConfig(root: string, body: string): void {
  const dir = path.join(root, ".agents", "config");
  mkdirSync(dir, { recursive: true });
  writeFileSync(path.join(dir, "agent-kit.json"), body);
}

/** 差分検査の基底コミットを用意する。 */
function commitBase(repo: TempRepo): void {
  writeFileSync(path.join(repo.root, "README.md"), "base\n");
  repo.git("add", "README.md");
  repo.git("commit", "--quiet", "-m", "docs: 初期コミット");
}

test("ステージ済みの.agent-kit変更を拒否する（TC-01）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", ".agent-kit/note.txt");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("対象外の変更のみでは通過する（TC-01）", () => {
  withRepo(({ root, git }) => {
    writeFileSync(path.join(root, "README.md"), "本文\n");
    git("add", "README.md");

    assert.equal(main(["--staged"], root), 0);
  });
});

test("ALLOW_AGENT_KIT_EDIT=1 で通過する（TC-01）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "整備作業\n");
    git("add", ".agent-kit/note.txt");
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    try {
      assert.equal(main(["--staged"], root), 0);
    } finally {
      delete process.env.ALLOW_AGENT_KIT_EDIT;
    }
  });
});

test("subtree squash 進行中は通過する（TC-01）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "同期内容\n");
    git("add", ".agent-kit/note.txt");
    writeFileSync(
      path.join(root, ".git", "SQUASH_MSG"),
      "Squashed '.agent-kit/' content from commit 'abc123'\n",
    );

    assert.equal(main(["--staged"], root), 0);
  });
});

test("ステージ済みの.agent-kit削除を拒否する（TC-01・Green追記）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "old.txt"), "旧内容\n");
    git("add", ".agent-kit/old.txt");
    git("commit", "--quiet", "-m", "chore: 旧ファイルを追加");
    git("rm", "--quiet", ".agent-kit/old.txt");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("ステージ済みの.agent-kit外への改名を拒否する（レビュー指摘対応）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "内容\n");
    git("add", ".");
    git("commit", "--quiet", "-m", "chore: 準備コミット");
    git("mv", ".agent-kit/note.txt", "note.txt");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("ステージ済みの.agent-kit種別変更 (T) を拒否し、明示許可で通す（PR #684 Non-blocking対応）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "old.txt"), "内容\n");
    git("add", ".");
    git("commit", "--quiet", "-m", "chore: 準備コミット");

    // OS の symlink 権限に依存せず Git インデックス上で通常ファイル (100644) -> symlink (120000) の種別変更を作る
    const sha = execFileSync("git", ["-C", root, "hash-object", "-w", "--stdin"], {
      input: "target.txt",
      encoding: "utf8",
    }).trim();
    git("update-index", "--cacheinfo", `120000,${sha},.agent-kit/old.txt`);
    assert.match(git("diff", "--cached", "--name-status"), /^T\t\.agent-kit\/old\.txt$/m);

    assert.equal(main(["--staged"], root), 1);
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    try {
      assert.equal(main(["--staged"], root), 0);
    } finally {
      delete process.env.ALLOW_AGENT_KIT_EDIT;
    }
  });
});

test("subtree と無関係の squash メッセージでは拒否する（TC-01）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", ".agent-kit/note.txt");
    writeFileSync(path.join(root, ".git", "SQUASH_MSG"), "Squashed commit of the following:\n");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("直接編集コミットを拒否する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt");
    repo.git("commit", "--quiet", "-m", "chore: 汎用層を直接編集");

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("理由付きトレーラーと設定 true で通過する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeConfig(repo.root, JSON.stringify({ guard: { allowCommitTrailer: true } }));
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "整備作業\n");
    repo.git("add", ".agent-kit/note.txt", ".agents/config/agent-kit.json");
    repo.git(
      "commit",
      "--quiet",
      "-m",
      "chore: 汎用層を整備",
      "-m",
      `${ALLOW_EDIT_TRAILER}: subtree 切り出し前の整備`,
    );

    assert.equal(main(["--base", "main"], repo.root), 0);
  });
});

test("理由なしトレーラーを拒否する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeConfig(repo.root, JSON.stringify({ guard: { allowCommitTrailer: true } }));
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt", ".agents/config/agent-kit.json");
    repo.git("commit", "--quiet", "-m", "chore: 汎用層を直接編集", "-m", `${ALLOW_EDIT_TRAILER}:`);

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("次行に理由を書いた空トレーラーを拒否する（TC-02・Green追記）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeConfig(repo.root, JSON.stringify({ guard: { allowCommitTrailer: true } }));
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt", ".agents/config/agent-kit.json");
    repo.git(
      "commit",
      "--quiet",
      "-m",
      "chore: 汎用層を直接編集",
      "-m",
      `${ALLOW_EDIT_TRAILER}:`,
      "-m",
      "次行に理由を記載",
    );

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("拒否時は違反として報告しエラーと区別する（staged・Green追記）", () => {
  withRepo(({ root, git }) => {
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", ".agent-kit/note.txt");

    const result = checkStagedGuard(root);
    assert.equal(result.ok, false);
    assert.equal(result.violations.length, 1);
    assert.deepEqual(result.errors, []);
  });
});

test("拒否時は違反として報告しエラーと区別する（base・Green追記）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt");
    repo.git("commit", "--quiet", "-m", "chore: 汎用層を直接編集");

    const result = checkBaseGuard(repo.root, "main");
    assert.equal(result.ok, false);
    assert.equal(result.violations.length, 1);
    assert.deepEqual(result.errors, []);
  });
});

test("設定 false 時は理由付きでも拒否する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeConfig(repo.root, JSON.stringify({ guard: { allowCommitTrailer: false } }));
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt", ".agents/config/agent-kit.json");
    repo.git(
      "commit",
      "--quiet",
      "-m",
      "chore: 汎用層を直接編集",
      "-m",
      `${ALLOW_EDIT_TRAILER}: 切り出し前の整備`,
    );

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("subtree 由来コミットを通過する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "同期内容\n");
    repo.git("add", ".agent-kit/note.txt");
    repo.git(
      "commit",
      "--quiet",
      "-m",
      "Squashed '.agent-kit/' content from commit 'abc123'",
      "-m",
      "git-subtree-dir: .agent-kit",
    );

    assert.equal(main(["--base", "main"], repo.root), 0);
  });
});

test("マージコミットを除外する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeFileSync(path.join(repo.root, "work.txt"), "作業\n");
    repo.git("add", "work.txt");
    repo.git("commit", "--quiet", "-m", "chore: 作業ブランチの更新");
    repo.git("switch", "--quiet", "main");
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "merged.txt"), "先行反映\n");
    repo.git("add", ".agent-kit/merged.txt");
    repo.git("commit", "--quiet", "-m", "chore: 先行層の反映");
    repo.git("switch", "--quiet", "work");
    repo.git("merge", "--no-ff", "--no-commit", "main");
    repo.git("commit", "--quiet", "-m", "Merge branch 'main' into work");

    assert.equal(main(["--base", "main"], repo.root), 0);
  });
});

test("差分なしは通過する（TC-02）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    writeFileSync(path.join(repo.root, "work.txt"), "作業\n");
    repo.git("add", "work.txt");
    repo.git("commit", "--quiet", "-m", "chore: 作業ブランチの更新");

    assert.equal(main(["--base", "main"], repo.root), 0);
  });
});

test("改名で持ち出したコミットを検査対象にする（レビュー指摘対応）", () => {
  withRepo((repo) => {
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "内容\n");
    repo.git("add", ".");
    repo.git("commit", "--quiet", "-m", "chore: 準備コミット");
    repo.git("switch", "--quiet", "-c", "work");
    repo.git("mv", ".agent-kit/note.txt", "note.txt");
    repo.git("commit", "--quiet", "-m", "chore: 汎用層ファイルを移動");

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("設定欠落時は厳格既定で判定する（TC-03）", () => {
  withRepo((repo) => {
    commitBase(repo);
    repo.git("switch", "--quiet", "-c", "work");
    mkdirSync(path.join(repo.root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(repo.root, ".agent-kit", "note.txt"), "直接編集\n");
    repo.git("add", ".agent-kit/note.txt");
    repo.git(
      "commit",
      "--quiet",
      "-m",
      "chore: 汎用層を直接編集",
      "-m",
      `${ALLOW_EDIT_TRAILER}: 切り出し前の整備`,
    );

    assert.equal(main(["--base", "main"], repo.root), 1);
  });
});

test("不正 JSON の設定で非ゼロ終了する（TC-03）", () => {
  withRepo(({ root, git }) => {
    writeConfig(root, "{不正なJSON");
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", ".agent-kit/note.txt");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("非真偽値の設定で非ゼロ終了する（TC-03）", () => {
  withRepo(({ root, git }) => {
    writeConfig(root, JSON.stringify({ guard: { allowCommitTrailer: "yes" } }));
    mkdirSync(path.join(root, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", ".agent-kit/note.txt");

    assert.equal(main(["--staged"], root), 1);
  });
});

test("ルート外の設定パスを拒否する（TC-03・Green追記）", () => {
  withRepo(({ root }) => {
    assert.equal(main(["--staged", "--config", "/tmp/outside.json"], root), 1);
    assert.equal(main(["--staged", "--config", "../outside.json"], root), 1);
  });
});

test("検査モード未指定や重複指定は使い方エラーにする", () => {
  withRepo(({ root }) => {
    assert.equal(main([], root), 2);
    assert.equal(main(["--staged", "--base", "main"], root), 2);
    assert.equal(main(["--base"], root), 2);
  });
});
