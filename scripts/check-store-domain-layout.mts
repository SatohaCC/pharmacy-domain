import { spawnSync } from "node:child_process";
import { readdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { pathToFileURL } from "node:url";
import { resolvePythonExe } from "./tool-runner.mts";

const DOMAIN_ROOT = "backend/app/domain";
const DEFAULT_REPO_ROOT = path.resolve(import.meta.dirname, "..");

export const ALLOWED_DOMAIN_FILES = new Set([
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

/**
 * 既存標準外 19 件の一時免除リスト（理由・追跡 Issue 必須）。
 * 新規ファイルの追加は許可せず、段階的是正（#837 / #843 / #844 / #845）でゼロにする。
 */
export const TEMPORARY_EXEMPTIONS: Readonly<Record<string, string>> = {
  "backend/app/domain/corporate/reimbursement_master.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/corporate/retention_export.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/corporate/succession.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/facility_compliance/periodic.py": "#843 で標準8ファイルへ移設予定",
  "backend/app/domain/facility_compliance/standards.py": "#843 で標準8ファイルへ移設予定",
  "backend/app/domain/medication_history/model.py":
    "#837 の方針決定後に再配置予定（公開ID移設は #836 で完了）",
  "backend/app/domain/medication_history/revisions.py": "#837 の方針決定後に再配置予定",
  "backend/app/domain/medication_history/text_search.py": "#837 の方針決定後に再配置予定",
  "backend/app/domain/staff/appointment_assessment.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/appointments.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/attendance.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/family_pharmacist_assessment.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/leave.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/professional_development.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/qualifications.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/regulatory_notices.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/relations.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/statutory_posts.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/work_fte.py": "#845 で責務仕分け後に段階移設予定",
};

/**
 * `identifiers.py` 以外に定義されている既存 EntityId サブクラスの一時免除リスト。
 * 新規追加は許可せず、#844 で `identifiers.py` へ移設してゼロにする。
 */
export const TEMPORARY_ID_EXEMPTIONS: Readonly<Record<string, string>> = {
  "backend/app/domain/corporate/reimbursement_master.py:ReimbursementMasterRolloutId":
    "#844 で corporate/identifiers.py へ移設予定",
  "backend/app/domain/corporate/reimbursement_master.py:StoreMasterApplicationId":
    "#844 で corporate/identifiers.py へ移設予定",
  "backend/app/domain/corporate/retention_export.py:RetentionExportId":
    "#844 で corporate/identifiers.py へ移設予定",
};

/** 免除理由に必須の追跡 Issue 番号（`#0`・番号なし・`#123abc` 等の英数字続きは不可）。 */
const ISSUE_REF_PATTERN = /#[1-9]\d*(?![0-9A-Za-z_])/;
/** 公開 ID 免除キーのクラス名部分の形式（修飾名も可）。 */
const ID_CLASS_KEY_PATTERN = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/;

export interface DomainLayoutViolation {
  file: string;
  reason: string;
}

/** AST スキャナが返す公開 ID クラスの情報。 */
interface AstPublicId {
  shortName: string;
  qualifiedName: string;
}

/** AST スキャナが返すファイル単位の解析結果。 */
interface AstFileResult {
  syntaxError: string | null;
  publicIds: AstPublicId[];
}

/** AST スキャナ全体の解析結果。 */
interface AstScanResult {
  files: Record<string, AstFileResult>;
  syntaxErrors: { file: string; message: string }[];
}

/** `backend/app/domain` 配下の Python ファイル情報。 */
interface DomainPyFile {
  /** リポジトリ相対パス（POSIX 区切り）。 */
  repoRel: string;
  /** `backend/app/domain` 起点の相対パス（POSIX 区切り）。 */
  domainRel: string;
  name: string;
  /** `backend/app/domain` からの階層の深さ（domain 直下は 1）。 */
  depth: number;
}

/**
 * Python 標準ライブラリ `ast` による公開 ID スキャナ。
 * 引数で受け取ったドメイン直下を再帰走査し、JSON で結果を返す。
 * `EntityId` の直接・間接サブクラスを不動点伝播で特定する。
 */
const PYTHON_AST_SCANNER = `import ast
import json
import os
import sys

# ドメイン直下を起点に論理モジュール名を復元する（backend/app/domain）。
LOGICAL_ROOT = "app.domain"
FOUNDATION_MODULE = "app.domain.foundation.identifiers"
ROOT_FILE = "foundation/identifiers.py"
ROOT_CLASS = "EntityId"


def module_of(rel):
    # ファイルの相対パスから論理モジュール名を求める。
    parts = rel[:-3].split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return LOGICAL_ROOT
    return LOGICAL_ROOT + "." + ".".join(parts)


def package_of(rel, module):
    # 相対 import の解決に使うパッケージ名を求める。
    parts = rel[:-3].split("/")
    if parts and parts[-1] == "__init__":
        return module
    return module.rsplit(".", 1)[0] if "." in module else module


def expr_to_name(node):
    # 基底式をドット区切りの名前に潰す（EntityId[str] 等の添字は剥がす）。
    if isinstance(node, ast.Subscript):
        return expr_to_name(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = expr_to_name(node.value)
        if base is None:
            return node.attr
        return base + "." + node.attr
    return None


def snapshot_scopes(scopes):
    # スコープ連鎖の写しを取る（後続の束縛変更が影響しないようにする）。
    return [dict(scope) for scope, _ in scopes]


def clone_scopes(scopes):
    # 排他分岐を個別走査するため、フレーム配列と辞書を複製する。
    return [(dict(scope), is_cls) for scope, is_cls in scopes]


def flatten_union(bound):
    # union 束縛を入れ子ごと平坦化して返す。
    if bound[0] == "union":
        items = []
        for item in bound[1]:
            items.extend(flatten_union(item))
        return items
    return [bound]


def merge_bindings(bindings):
    # 排他分岐の候補束縛を重複除去して統合する（辞書を含むため線形比較）。
    unique = []
    for binding in bindings:
        for item in flatten_union(binding):
            if item not in unique:
                unique.append(item)
    if len(unique) == 1:
        return unique[0]
    return ("union", tuple(unique))


def merge_branch_scopes(base_scopes, branch_scopes_list):
    # 各分岐のトップスコープを base_scopes のトップスコープへ統合する。
    base_top = base_scopes[-1][0]
    keys = []
    for branch in branch_scopes_list:
        for key in branch[-1][0]:
            if key not in keys:
                keys.append(key)
    for key in keys:
        candidates = []
        for branch in branch_scopes_list:
            top = branch[-1][0]
            if key in top:
                candidates.append(top[key])
            elif key in base_top:
                candidates.append(base_top[key])
        if candidates:
            base_top[key] = merge_bindings(candidates)


def binding_contains_class(bound, def_id):
    # 束縛（union を含む）が指定のクラス定義を参照し得るか判定する。
    if bound is None:
        return False
    if bound[0] == "class":
        return bound[1] == def_id
    if bound[0] == "union":
        return any(binding_contains_class(item, def_id) for item in bound[1])
    return False


def make_alias(value, scopes, ctx):
    # 代入エイリアスは代入時点のスコープ連鎖と一意 ID を保持する。
    alias_id = (ctx["rel"], ctx["next_alias_id"])
    ctx["next_alias_id"] += 1
    return ("alias", alias_id, value, snapshot_scopes(scopes))


def expr_to_binding(value_node, scopes, ctx):
    # 代入右辺（条件式を含む）から束縛を作る。
    if isinstance(value_node, ast.IfExp):
        return merge_bindings([
            expr_to_binding(value_node.body, scopes, ctx),
            expr_to_binding(value_node.orelse, scopes, ctx),
        ])
    value = expr_to_name(value_node)
    if value is not None:
        return make_alias(value, scopes, ctx)
    return ("other",)


TRY_NODES = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)


def bind_targets(target, scopes):
    # 代入・制御構文の対象名を現在のスコープへ「その他」として束縛する。
    for node in ast.walk(target):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            scopes[-1][0][node.id] = ("other",)


def from_target_module(node, package):
    # relative import の解決先モジュール名を求める。
    level = node.level
    mod = node.module
    if level > 0:
        ancestors = package.split(".") if package else []
        up = level - 1
        base = ".".join(ancestors[: len(ancestors) - up]) if up < len(ancestors) else ""
        if base and mod:
            return base + "." + mod
        return base or mod or ""
    return mod or ""


def visit_children(node, scopes, qual_stack, ctx):
    # ノードの子ノードを順に辿り、文は visit_stmt へ、それ以外は再帰する。
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.NamedExpr) and isinstance(child.target, ast.Name):
            value = expr_to_name(child.value)
            if value is not None:
                scopes[-1][0][child.target.id] = make_alias(value, scopes, ctx)
            else:
                scopes[-1][0][child.target.id] = ("other",)
            visit_children(child, scopes, qual_stack, ctx)
        elif isinstance(child, ast.stmt):
            visit_stmt(child, scopes, qual_stack, ctx)
        else:
            visit_children(child, scopes, qual_stack, ctx)


def visit_stmt(node, scopes, qual_stack, ctx):
    # 1 文を出現順に処理し、スコープと修飾名スタックを維持する。
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.asname:
                scopes[-1][0][alias.asname] = ("module", alias.name)
            else:
                first = alias.name.split(".")[0]
                scopes[-1][0][first] = ("module", first)
        return
    if isinstance(node, ast.ImportFrom):
        target = from_target_module(node, ctx["package"])
        for alias in node.names:
            if alias.name == "*":
                continue
            scopes[-1][0][alias.asname or alias.name] = ("symbol", target, alias.name)
        return
    if isinstance(node, ast.ClassDef):
        qualified = ".".join(qual_stack + [node.name])
        def_id = (ctx["rel"], len(ctx["classes"]))
        # 基底式の解決はクラス名を束縛する前のスコープ連鎖で行う。
        cls_info = {
            "defId": def_id,
            "name": node.name,
            "qualified": qualified,
            "bases": [expr_to_name(base) for base in node.bases],
            "snapshot": snapshot_scopes(scopes),
            "members": {},
        }
        ctx["classes"].append(cls_info)
        scopes[-1][0][node.name] = ("class", def_id)
        class_scope = {}
        # Python の LEGB 規則に従い、ネストクラス本体からも外側のクラススコープを参照しない。
        class_body_scopes = [(d, False) for d, is_cls in scopes if not is_cls] + [
            (class_scope, True)
        ]
        visit_stmts(node.body, class_body_scopes, qual_stack + [node.name], ctx)
        cls_info["members"] = dict(class_scope)
        return
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        scopes[-1][0][node.name] = ("other",)
        func_scope = {}
        params = (
            list(getattr(node.args, "posonlyargs", []))
            + list(node.args.args)
            + list(node.args.kwonlyargs)
        )
        if node.args.vararg is not None:
            params.append(node.args.vararg)
        if node.args.kwarg is not None:
            params.append(node.args.kwarg)
        for param in params:
            func_scope[param.arg] = ("other",)
        # Python の LEGB 規則に従い、関数・メソッド内からは外側のクラススコープを参照しない。
        func_scopes = [(d, False) for d, is_cls in scopes if not is_cls] + [(func_scope, False)]
        visit_stmts(node.body, func_scopes, qual_stack + [node.name], ctx)
        return
    if isinstance(node, ast.Assign):
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            scopes[-1][0][node.targets[0].id] = expr_to_binding(node.value, scopes, ctx)
            return
        if (
            len(node.targets) == 1
            and isinstance(node.targets[0], ast.Tuple)
            and isinstance(node.value, ast.Tuple)
            and len(node.targets[0].elts) == len(node.value.elts)
            and all(isinstance(elt, ast.Name) for elt in node.targets[0].elts)
        ):
            rhs_bindings = [expr_to_binding(val, scopes, ctx) for val in node.value.elts]
            for tgt, bnd in zip(node.targets[0].elts, rhs_bindings):
                scopes[-1][0][tgt.id] = bnd
            return
        for target in node.targets:
            bind_targets(target, scopes)
        return
    if isinstance(node, ast.AnnAssign):
        if isinstance(node.target, ast.Name) and node.value is not None:
            scopes[-1][0][node.target.id] = expr_to_binding(node.value, scopes, ctx)
        return
    if isinstance(node, ast.If):
        visit_children(node.test, scopes, qual_stack, ctx)
        body_scopes = clone_scopes(scopes)
        visit_stmts(node.body, body_scopes, qual_stack, ctx)
        else_scopes = clone_scopes(scopes)
        visit_stmts(node.orelse, else_scopes, qual_stack, ctx)
        merge_branch_scopes(scopes, [body_scopes, else_scopes])
        return
    if isinstance(node, TRY_NODES):
        try_scopes = clone_scopes(scopes)
        visit_stmts(node.body, try_scopes, qual_stack, ctx)
        success_scopes = clone_scopes(try_scopes)
        visit_stmts(node.orelse, success_scopes, qual_stack, ctx)
        handler_scopes_list = []
        for handler in node.handlers:
            handler_scopes = clone_scopes(scopes)
            # try 途中の例外を想定し、try 前と try 後の両方の束縛を候補に含めて開始する。
            merge_branch_scopes(handler_scopes, [clone_scopes(scopes), clone_scopes(try_scopes)])
            if handler.name:
                handler_scopes[-1][0][handler.name] = ("other",)
            visit_stmts(handler.body, handler_scopes, qual_stack, ctx)
            handler_scopes_list.append(handler_scopes)
        merge_branch_scopes(scopes, [success_scopes, *handler_scopes_list])
        visit_stmts(node.finalbody, scopes, qual_stack, ctx)
        return
    if isinstance(node, (ast.For, ast.AsyncFor)):
        bind_targets(node.target, scopes)
        visit_stmts(node.body, scopes, qual_stack, ctx)
        visit_stmts(node.orelse, scopes, qual_stack, ctx)
        return
    if isinstance(node, (ast.With, ast.AsyncWith)):
        for item in node.items:
            if item.optional_vars is not None:
                bind_targets(item.optional_vars, scopes)
        visit_stmts(node.body, scopes, qual_stack, ctx)
        return
    visit_children(node, scopes, qual_stack, ctx)


def visit_stmts(stmts, scopes, qual_stack, ctx):
    # 文列を出現順に走査する。
    for stmt in stmts:
        visit_stmt(stmt, scopes, qual_stack, ctx)


def parse_file(path, rel):
    # 1 ファイルを解析する（バイト列を渡し BOM / PEP 263 を標準処理に委ねる）。
    module = module_of(rel)
    info = {"module": module, "syntaxError": None, "classes": [], "public": {}}
    try:
        with open(path, "rb") as handle:
            source = handle.read()
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        info["syntaxError"] = str(exc)
        return info
    except UnicodeDecodeError as exc:
        info["syntaxError"] = str(exc)
        return info
    ctx = {
        "rel": rel,
        "package": package_of(rel, module),
        "classes": info["classes"],
        "next_alias_id": 0,
    }
    scopes = [({}, False)]
    visit_stmts(tree.body, scopes, [], ctx)
    # モジュールスコープの最終状態が公開束縛テーブルになる。
    info["public"] = dict(scopes[0][0])
    return info


def main():
    root = sys.argv[1]
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name != "__pycache__")
        for filename in sorted(filenames):
            if not filename.endswith(".py"):
                continue
            full = os.path.join(dirpath, filename)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            files[rel] = parse_file(full, rel)

    by_def_id = {}
    by_module_file = {}
    parsed_modules = set()
    for rel in sorted(files):
        info = files[rel]
        parsed_modules.add(info["module"])
        by_module_file.setdefault(info["module"], rel)
        for cls in info["classes"]:
            by_def_id[cls["defId"]] = cls

    # EntityId の直接・間接サブクラスを定義単位（defId）の不動点伝播で特定する。
    id_set = set()
    root_def_ids = {
        cls["defId"]
        for cls in files.get(ROOT_FILE, {}).get("classes", [])
        if cls["qualified"] == ROOT_CLASS
    }
    id_set.update(root_def_ids)
    known_short = {ROOT_CLASS}

    def resolve_class_member(def_id, rest, visiting):
        owner = by_def_id.get(def_id)
        if owner is None:
            return "nonid"
        first, _, tail = rest.partition(".")
        bound = owner["members"].get(first)
        if bound is None:
            return "nonid"
        return resolve_binding(def_id[0], bound, tail, visiting)

    def resolve_binding(rel, bound, rest, visiting):
        kind = bound[0]
        if kind == "class":
            if not rest:
                return "id" if bound[1] in id_set else "nonid"
            return resolve_class_member(bound[1], rest, visiting)
        if kind == "symbol":
            if not rest:
                return resolve_symbol(bound[1], bound[2], visiting)
            return resolve_full_explicit(bound[1] + "." + bound[2] + "." + rest, visiting)
        if kind == "module":
            if not rest:
                return "nonid"
            return resolve_full_explicit(bound[1] + "." + rest, visiting)
        if kind == "alias":
            alias_key = ("alias", bound[1])
            if alias_key in visiting:
                return "unknown"
            expr = bound[2] + (("." + rest) if rest else "")
            return resolve_expr(rel, expr, bound[3], visiting | {alias_key})
        if kind == "union":
            saw_unknown = False
            for option in bound[1]:
                result = resolve_binding(rel, option, rest, visiting)
                if result == "id":
                    return "id"
                if result == "unknown":
                    saw_unknown = True
            return "unknown" if saw_unknown else "nonid"
        return "nonid"

    def resolve_symbol(module, qual, visiting):
        # 明示的なモジュール＋修飾名を公開束縛のみで解決する。
        # 短名フォールバックは一切行わず、循環は visiting で停止する。
        if (module, qual) in visiting:
            return "unknown"
        visiting = visiting | {(module, qual)}
        if module == FOUNDATION_MODULE and qual == ROOT_CLASS:
            return "id"
        if module not in parsed_modules:
            return "unknown"
        rel2 = by_module_file.get(module)
        if rel2 is None:
            return "unknown"
        public = files[rel2].get("public", {})
        first, _, rest = qual.partition(".")
        bound = public.get(first)
        if bound is None:
            return "unknown"
        return resolve_binding(rel2, bound, rest, visiting)

    def resolve_full_explicit(full, visiting):
        # 明示束縛由来のフル修飾名をモジュール境界をずらして解決する。
        parts = full.split(".")
        for split in range(len(parts) - 1, 0, -1):
            result = resolve_symbol(".".join(parts[:split]), ".".join(parts[split:]), visiting)
            if result != "unknown":
                return result
        return "nonid"

    def lookup_name(scopes, name):
        # スコープ連鎖を内側から辿って束縛を探す。
        for scope in reversed(scopes):
            if name in scope:
                return scope[name], True
        return None, False

    def resolve_expr(rel, expr, scopes, visiting):
        # 基底式を保持されたスコープ連鎖の文脈で解決して分類する。
        if not expr:
            return "unknown"
        parts = expr.split(".")
        if len(parts) == 1:
            name = parts[0]
            bound, found = lookup_name(scopes, name)
            if not found:
                # 真の未束縛名にのみ短名フォールバックを適用する。
                if name == ROOT_CLASS or name in known_short:
                    return "id"
                return "unknown"
            return resolve_binding(rel, bound, "", visiting)
        first = parts[0]
        rest = ".".join(parts[1:])
        bound, found = lookup_name(scopes, first)
        if not found:
            # 未束縛の修飾名はフルパス解決を試し、最後に短名フォールバックする。
            for split in range(len(parts) - 1, 0, -1):
                result = resolve_symbol(".".join(parts[:split]), ".".join(parts[split:]), visiting)
                if result != "unknown":
                    return result
            if parts[-1] == ROOT_CLASS or parts[-1] in known_short:
                return "id"
            return "unknown"
        return resolve_binding(rel, bound, rest, visiting)

    changed = True
    while changed:
        changed = False
        for rel in sorted(files):
            for cls in files[rel]["classes"]:
                def_id = cls["defId"]
                if def_id in id_set:
                    continue
                for base in cls["bases"]:
                    if resolve_expr(rel, base, cls["snapshot"], set()) == "id":
                        id_set.add(def_id)
                        if (
                            "." not in cls["qualified"]
                            and binding_contains_class(files[rel]["public"].get(cls["name"]), def_id)
                        ):
                            known_short.add(cls["name"])
                        changed = True
                        break

    result = {"files": {}, "syntaxErrors": []}
    for rel in sorted(files):
        info = files[rel]
        public_ids = []
        for cls in info["classes"]:
            def_id = cls["defId"]
            if def_id in id_set and def_id not in root_def_ids:
                public_ids.append({"shortName": cls["name"], "qualifiedName": cls["qualified"]})
        result["files"][rel] = {"syntaxError": info["syntaxError"], "publicIds": public_ids}
        if info["syntaxError"]:
            result["syntaxErrors"].append({"file": rel, "message": info["syntaxError"]})
    sys.stdout.write(json.dumps(result, ensure_ascii=False))


main()`;

/** `backend/app/domain` 配下の全 `.py` ファイルを集める。 */
function collectDomainPyFiles(domainDir: string): DomainPyFile[] {
  const files: DomainPyFile[] = [];
  const walk = (dir: string, rel: string): void => {
    const entries = readdirSync(dir, { withFileTypes: true }).sort((a, b) =>
      a.name.localeCompare(b.name),
    );
    for (const entry of entries) {
      if (entry.name === "__pycache__" || entry.isSymbolicLink()) continue;
      const childRel = rel ? `${rel}/${entry.name}` : entry.name;
      if (entry.isDirectory()) {
        walk(path.join(dir, entry.name), childRel);
      } else if (entry.name.endsWith(".py")) {
        files.push({
          repoRel: `${DOMAIN_ROOT}/${childRel}`,
          domainRel: childRel,
          name: entry.name,
          depth: childRel.split("/").length,
        });
      }
    }
  };
  walk(domainDir, "");
  return files;
}

/** Python AST スキャナを 1 回だけ起動して解析結果を受け取る。 */
function scanDomainWithAst(python: string, domainDir: string): AstScanResult {
  const result = spawnSync(python, ["-B", "-X", "utf8", "-c", PYTHON_AST_SCANNER, domainDir], {
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
  });
  if (result.error) {
    throw new Error(`Python AST スキャナの起動に失敗しました: ${result.error.message}`);
  }
  if (result.status !== 0) {
    const detail = (result.stderr ?? "").trim() || `終了コード ${result.status}`;
    throw new Error(`Python AST スキャナの実行に失敗しました: ${detail}`);
  }
  try {
    return JSON.parse(result.stdout) as AstScanResult;
  } catch {
    throw new Error("Python AST スキャナの出力 JSON を解析できませんでした。");
  }
}

/** コンテキスト直下の `identifiers.py` かどうか。 */
function isAllowedIdentifiersFile(file: DomainPyFile): boolean {
  return file.depth === 2 && file.name === "identifiers.py";
}

/**
 * backend/app/domain 配下の全コンテキストを検査し、標準 8 ファイル以外の配置違反と
 * identifiers.py 以外の公開 ID（EntityId サブクラス）定義を返す。
 */
export function checkDomainLayout(
  repoRoot: string,
  exemptions: Readonly<Record<string, string>> = TEMPORARY_EXEMPTIONS,
  idExemptions: Readonly<Record<string, string>> = TEMPORARY_ID_EXEMPTIONS,
): DomainLayoutViolation[] {
  const violations: DomainLayoutViolation[] = [];
  const domainDir = path.join(repoRoot, DOMAIN_ROOT);
  const pyFiles = collectDomainPyFiles(domainDir);
  const existingFiles = new Set(pyFiles.map((file) => file.repoRel));
  const fileByRepoRel = new Map(pyFiles.map((file) => [file.repoRel, file]));

  // 標準構成で許可されないファイル（配置違反の対象）を求める。
  const nonStandardFiles = new Set<string>();
  for (const file of pyFiles) {
    const standard =
      file.depth === 1
        ? file.name === "__init__.py"
        : file.depth === 2 && ALLOWED_DOMAIN_FILES.has(file.name);
    if (!standard) {
      nonStandardFiles.add(file.repoRel);
    }
  }

  // 公開 ID を AST で一括解析する（.py が無い場合は起動しない）。
  let scan: AstScanResult = { files: {}, syntaxErrors: [] };
  if (pyFiles.length > 0) {
    const python = resolvePythonExe(repoRoot) ?? resolvePythonExe(DEFAULT_REPO_ROOT);
    if (!python) {
      throw new Error(
        "backend/.venv の Python 実行ファイルが見つかりません。pnpm install を実行してください。",
      );
    }
    scan = scanDomainWithAst(python, domainDir);
  }

  // 配置違反（免除キーがある場合は理由・陳腐化の検証側で扱うため抑止する）。
  for (const file of pyFiles) {
    if (!nonStandardFiles.has(file.repoRel)) continue;
    if (Object.hasOwn(exemptions, file.repoRel)) continue;
    violations.push({
      file: file.repoRel,
      reason:
        file.depth === 1
          ? "ドメイン層直下には __init__.py 以外の .py ファイルを配置できません。"
          : "ドメイン層の標準ファイル構成（#833 正本）で許可されていないファイルです。",
    });
  }

  // 構文エラーは握りつぶさず明示違反にする。
  for (const syntaxError of scan.syntaxErrors) {
    violations.push({
      file: `${DOMAIN_ROOT}/${syntaxError.file}`,
      reason: `Python構文エラーでAST解析できませんでした: ${syntaxError.message}`,
    });
  }

  // 公開 ID 違反（コンテキスト直下の identifiers.py のみ許可する）。
  for (const file of pyFiles) {
    if (isAllowedIdentifiersFile(file)) continue;
    const result = scan.files[file.domainRel];
    if (!result) continue;
    for (const publicId of result.publicIds) {
      // 免除は修飾名でのみ一致させる（ネストクラスを短名では免除しない）。
      const qualifiedKey = `${file.repoRel}:${publicId.qualifiedName}`;
      if (Object.hasOwn(idExemptions, qualifiedKey)) {
        continue;
      }
      violations.push({
        file: file.repoRel,
        reason:
          publicId.qualifiedName === publicId.shortName
            ? `公開ID (${publicId.shortName}) は identifiers.py にのみ定義できます（AC-03）。`
            : `公開ID (${publicId.shortName}) は identifiers.py にのみ定義できます（AC-03）。定義名: ${publicId.qualifiedName}`,
      });
    }
  }

  // 配置免除の検証: 理由不備は 1 件、stale exemption は 1 件だけ返す。
  for (const [file, reason] of Object.entries(exemptions)) {
    if (!ISSUE_REF_PATTERN.test(reason)) {
      violations.push({
        file,
        reason: "一時免除リストに理由・追跡 Issue 番号（#<番号>）が記載されていません。",
      });
      continue;
    }
    if (!existingFiles.has(file) || !nonStandardFiles.has(file)) {
      violations.push({
        file,
        reason:
          "一時免除が実在しないファイル、または標準構成で許可されるファイルを指しています（stale exemption）。",
      });
    }
  }

  // 公開 ID 免除の検証: 理由不備は 1 件、stale exemption は 1 件だけ返す。
  for (const [key, reason] of Object.entries(idExemptions)) {
    if (!ISSUE_REF_PATTERN.test(reason)) {
      violations.push({
        file: key,
        reason: "公開ID一時免除リストに理由・追跡 Issue 番号（#<番号>）が記載されていません。",
      });
      continue;
    }
    const separator = key.lastIndexOf(":");
    const file = separator > 0 ? key.slice(0, separator) : "";
    const className = separator > 0 ? key.slice(separator + 1) : "";
    if (!file.endsWith(".py") || !ID_CLASS_KEY_PATTERN.test(className)) {
      violations.push({
        file: key,
        reason: "公開ID一時免除のキーが file:ClassName 形式になっていません（stale exemption）。",
      });
      continue;
    }
    const targetFile = fileByRepoRel.get(file);
    const publicIds =
      targetFile && !isAllowedIdentifiersFile(targetFile)
        ? (scan.files[targetFile.domainRel]?.publicIds ?? [])
        : [];
    const found = publicIds.some((publicId) => publicId.qualifiedName === className);
    if (!targetFile || !found) {
      violations.push({
        file: key,
        reason:
          "公開ID一時免除が実在しないファイル、または違反対象の公開IDクラスを指していません（stale exemption）。",
      });
    }
  }

  return violations;
}

const isMain =
  process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href;

if (isMain) {
  const repoRoot = path.resolve(import.meta.dirname, "..");
  const violations = checkDomainLayout(repoRoot);
  for (const violation of violations) {
    console.error(`${violation.file}: ${violation.reason}`);
  }
  if (violations.length > 0) {
    process.exitCode = 1;
  }
}
