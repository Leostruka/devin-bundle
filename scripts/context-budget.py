#!/usr/bin/env python3
"""Context budget reporter.

Reports the estimated token cost of the rules/context that loads into every
conversation, so the user has transparency analogous to Claude Code's
`/context` command. Writes to STDERR only - it does NOT inject into the
context window, so it never adds bloat (the very thing it measures).

Runs as a SessionStart hook (configured in config.json / hooks.v1.json) and
can also be invoked manually:

  python3 context-budget.py                 # auto-locate AGENTS.md
  python3 context-budget.py AGENTS.md       # explicit file
  python3 context-budget.py --json AGENTS.md
  python3 context-budget.py --full --json   # sectioned fixed-cost estimate

Stdin (hook mode):
  {"hook_event_name": "SessionStart", "source": "..."}
  (stdin is optional; the script works with or without it)

Token estimate uses the chars/4 heuristic. This is an estimate, not an exact
count - exact counts require the model provider's tokenizer.
"""
import sys, os, json, argparse, re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind


_stamp, _dumps = bind("context-budget")


try:
    from _hookrun import emit_metric
except Exception:
    emit_metric = None


def devin_home():
    """Return the Devin user config home.

    Windows: %APPDATA%\\devin
    Unix: $XDG_CONFIG_HOME/devin or ~/.config/devin
    """
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin")
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg:
        return os.path.join(xdg, "devin")
    return os.path.join(os.path.expanduser("~"), ".config", "devin")


def find_bundle_root():
    """Find the devin-bundle root for data files."""
    candidates = []
    env = os.environ.get("DEVIN_PROJECT_DIR")
    if env:
        candidates.append(env)
    candidates.append(os.getcwd())
    candidates.append(devin_home())
    for c in candidates:
        if os.path.isfile(os.path.join(c, "data", "bundle-models.json")):
            return c
    return None


def load_bundle_data(root=None):
    """Load bundle configuration files."""
    root = root or find_bundle_root() or os.getcwd()
    bundle_models = {}
    context_budget = {}
    try:
        with open(os.path.join(root, "data", "bundle-models.json"), encoding="utf-8", errors="replace") as f:
            bundle_models = json.load(f)
    except (OSError, json.JSONDecodeError):
        pass
    try:
        with open(os.path.join(root, "data", "context-budget.json"), encoding="utf-8", errors="replace") as f:
            context_budget = json.load(f)
    except (OSError, json.JSONDecodeError):
        pass
    return bundle_models, context_budget


def get_default_models(bundle_models):
    """Return the default parent and subagent models from bundle-models.json."""
    parent, subagent = None, None
    for m in bundle_models.get("models", []):
        if m.get("is_default_parent"):
            parent = m
        if m.get("is_default_subagent"):
            subagent = m
    return parent, subagent


CHARS_PER_TOKEN = 4


def estimate_tokens(text):
    if not text:
        return 0
    chars = text if isinstance(text, int) else len(text)
    return chars // CHARS_PER_TOKEN


def find_agents_md():
    """Locate AGENTS.md: project dir, then the Devin user home."""
    candidates = []
    project = os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()
    candidates.append(os.path.join(project, "AGENTS.md"))
    candidates.append(os.path.join(devin_home(), "AGENTS.md"))
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def find_extra_rules(path):
    """Find additional rules files that load into context: .devin/global_rules.md
    and .devin/rules/*.md (project) and ~/.config/devin/rules/*.md (global).

    Returns a list of file paths. These are reported alongside AGENTS.md so the
    user has full transparency of context-window consumption (Rule 18).
    """
    extras = []
    project = os.environ.get("DEVIN_PROJECT_DIR") or os.path.dirname(path)
    # Project-level .devin/global_rules.md
    gr = os.path.join(project, ".devin", "global_rules.md")
    if os.path.isfile(gr):
        extras.append(gr)
    # Project-level .devin/rules/*.md
    rules_dir = os.path.join(project, ".devin", "rules")
    if os.path.isdir(rules_dir):
        for f in sorted(os.listdir(rules_dir)):
            if f.endswith(".md"):
                extras.append(os.path.join(rules_dir, f))
    # Global rules from the Devin user home
    global_rules = os.path.join(devin_home(), "rules")
    if os.path.isdir(global_rules):
        for f in sorted(os.listdir(global_rules)):
            if f.endswith(".md"):
                extras.append(os.path.join(global_rules, f))
    return extras





# --- --full fixed-cost model -------------------------------------------------
# The full report is offline and read-only. Every section reports whether its
# number is measured or unmeasured; unknown inputs are never represented as zero.


def _norm_path(path):
    return os.path.normcase(os.path.abspath(path))


def _read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(), None
    except (OSError, IOError) as e:
        return None, str(e)


def _file_entry(path, scope, content):
    return {
        "file": path,
        "scope": scope,
        "chars": len(content),
        "tokens": estimate_tokens(content),
    }


def _measure_files(specs):
    """Measure (path, scope) pairs. Read errors make the section partial."""
    files = []
    errors = []
    seen = set()
    total = 0
    for path, scope in specs:
        key = _norm_path(path)
        if key in seen:
            continue
        seen.add(key)
        content, err = _read_text(path)
        if err:
            errors.append({"file": path, "scope": scope, "error": err})
            continue
        entry = _file_entry(path, scope, content)
        total += entry["tokens"]
        files.append(entry)
    if errors and files:
        status = "partial"
    elif errors:
        status = "unmeasured"
    else:
        status = "measured"
    return {
        "status": status,
        "estimated_tokens": total if status == "measured" else None,
        "measured_estimated_tokens": total,
        "files": files,
        "unmeasured_files": errors,
    }


def _split_frontmatter(text):
    """Return (simple key/value frontmatter, raw frontmatter, body)."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, "", text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, "", text
    data = {}
    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*?)\s*$", line)
        if m:
            value = m.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            data[m.group(1).lower()] = value
    return data, "".join(lines[:end + 1]), "".join(lines[end + 1:])


def _walk_files(root, predicate):
    if not os.path.isdir(root):
        return []
    out = []
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            if predicate(name):
                out.append(os.path.join(base, name))
    return out


def _agents_standard_enabled(project):
    """Read the agents_standard flag, with project config taking precedence."""
    def flag(path):
        content, err = _read_text(path)
        if err:
            return None
        try:
            cfg = json.loads(content)
        except json.JSONDecodeError:
            return None
        rc = cfg.get("read_config_from", {}) if isinstance(cfg, dict) else {}
        value = rc.get("agents_standard") if isinstance(rc, dict) else None
        return value if isinstance(value, bool) else None

    project_flag = flag(os.path.join(project, ".devin", "config.json"))
    if project_flag is not None:
        return project_flag
    user_flag = flag(os.path.join(devin_home(), "config.json"))
    return True if user_flag is None else user_flag


def measure_standard_rules(project, explicit_path=None):
    """Measure Devin's standard fixed rule files plus legacy user rules."""
    specs = []

    def add(path, scope):
        if os.path.isfile(path):
            specs.append((path, scope))

    standard_enabled = _agents_standard_enabled(project)
    if standard_enabled:
        for name in ("AGENTS.md", "AGENTS.local.md", "AGENT.md", ".windsurfrules"):
            add(os.path.join(project, name), "project")
        add(os.path.join(devin_home(), "AGENTS.md"), "user")
    user_rules = os.path.join(devin_home(), "rules")
    if os.path.isdir(user_rules):
        for name in sorted(os.listdir(user_rules)):
            if name.endswith(".md"):
                add(os.path.join(user_rules, name), "user")
    if explicit_path and os.path.isfile(explicit_path):
        add(explicit_path, "explicit")
    result = _measure_files(specs)
    result["agents_standard_enabled"] = standard_enabled
    result["basis"] = "standard fixed rule files; chars/4 estimate"
    return result


def _rule_trigger(content):
    frontmatter, _raw, _body = _split_frontmatter(content)
    trigger = (frontmatter.get("trigger") or "always_on").strip().lower()
    return trigger or "always_on"


def measure_project_rules(project):
    """Measure always-on project rules under .devin.

    Rules without trigger frontmatter are treated as always-on, matching the
    bundle's devin-config guidance. Conditional and manual rules are inventoried
    but excluded from fixed prompt cost.
    """
    fixed = []
    conditional = []
    excluded = []
    errors = []
    total = 0

    def consider(path, scope):
        nonlocal total
        content, err = _read_text(path)
        if err:
            errors.append({"file": path, "error": err})
            return
        entry = _file_entry(path, scope, content)
        trigger = _rule_trigger(content)
        entry["trigger"] = trigger
        if trigger in ("always_on", "always-on", "always"):
            fixed.append(entry)
            total += entry["tokens"]
        elif trigger == "manual":
            entry["reason"] = "manual rules are not fixed prompt cost"
            excluded.append(entry)
        else:
            entry["reason"] = "conditional trigger is not fixed prompt cost"
            conditional.append(entry)

    gr = os.path.join(project, ".devin", "global_rules.md")
    if os.path.isfile(gr):
        consider(gr, "project")
    for path in _walk_files(os.path.join(project, ".devin", "rules"),
                            lambda n: n.endswith(".md")):
        consider(path, "project")

    if errors and fixed:
        status = "partial"
    elif errors:
        status = "unmeasured"
    else:
        status = "measured"
    return {
        "status": status,
        "estimated_tokens": total if status == "measured" else None,
        "measured_estimated_tokens": total,
        "files": fixed,
        "conditional_files": conditional,
        "excluded_files": excluded,
        "unmeasured_files": errors,
        "basis": "always-on project rules only; conditional/manual rules excluded",
    }



def _mcp_config_specs(project):
    # mode "whole" measures the file bytes; mode "embedded" measures only the
    # serialized mcpServers object inside a broader .devin/config.json.
    specs = []
    embedded_project_cfg = os.path.join(project, ".devin", "config.json")
    if os.path.isfile(embedded_project_cfg):
        specs.append((embedded_project_cfg, "project", "embedded"))
    for rel in ("mcp_config.json", os.path.join(".devin", "mcp_config.json")):
        project_cfg = os.path.join(project, rel)
        if os.path.isfile(project_cfg):
            specs.append((project_cfg, "project", "whole"))
    user_cfg = os.path.join(devin_home(), "mcp_config.json")
    if os.path.isfile(user_cfg):
        specs.append((user_cfg, "user", "whole"))
    else:
        # In a bundle checkout without an installed user config, the bundle
        # default is the best local evidence of what install would write.
        root = find_bundle_root()
        if root:
            bundle_cfg = os.path.join(root, "mcp_config.json")
            if os.path.isfile(bundle_cfg):
                specs.append((bundle_cfg, "bundle_default", "whole"))
    for manifest, _scope in _plugin_manifests(project):
        plugin_root = os.path.dirname(os.path.dirname(manifest))
        for rel in ("mcp_config.json", os.path.join(".devin", "mcp_config.json")):
            path = os.path.join(plugin_root, rel)
            if os.path.isfile(path):
                specs.append((path, "plugin", "whole"))
    return specs


def measure_mcp_static(project):
    specs = _mcp_config_specs(project)
    if not specs:
        return ({
            "status": "unmeasured",
            "estimated_tokens": None,
            "measured_estimated_tokens": 0,
            "config_files": [],
            "unmeasured_files": [],
            "reason": "no local mcp_config.json found",
        }, [], ["no local mcp_config.json found"])

    files = []
    errors = []
    inventory_errors = []
    servers = {}
    total = 0
    seen = set()
    for path, scope, mode in specs:
        key = _norm_path(path)
        if key in seen:
            continue
        seen.add(key)
        content, err = _read_text(path)
        if err:
            errors.append({"file": path, "scope": scope, "error": err})
            inventory_errors.append(f"cannot read {path}: {err}")
            continue
        try:
            cfg = json.loads(content)
        except json.JSONDecodeError as e:
            cfg = None
            inventory_errors.append(f"cannot parse {path}: {e}")
        if (mode == "embedded" and isinstance(cfg, dict)
                and "mcpServers" not in cfg):
            continue
        server_value = cfg.get("mcpServers", {}) if isinstance(cfg, dict) else {}
        server_map = server_value if isinstance(server_value, dict) else {}
        if not isinstance(server_value, dict):
            inventory_errors.append(f"{path}: mcpServers is not an object")
        if mode == "embedded" and isinstance(cfg, dict):
            measured_text = json.dumps({"mcpServers": server_value},
                                       sort_keys=True, ensure_ascii=False)
        else:
            measured_text = content
        tokens = estimate_tokens(measured_text)
        total += tokens
        entry = {
            "file": path,
            "scope": scope,
            "chars": len(measured_text),
            "source_chars": len(content),
            "tokens": tokens,
            "server_count": len(server_map),
            "servers": sorted(server_map),
            "config_part": "mcpServers" if mode == "embedded" else "whole_file",
        }
        if cfg is None:
            entry["parse_error"] = "invalid JSON"
        files.append(entry)
        for name, scfg in server_map.items():
            if name not in servers:
                servers[name] = {
                    "name": name,
                    "config": scfg,
                    "file": path,
                    "configured_in": [scope],
                }
            else:
                servers[name]["configured_in"].append(scope)

    if errors and files:
        status = "partial"
    elif errors:
        status = "unmeasured"
    else:
        status = "measured"
    return ({
        "status": status,
        "estimated_tokens": total if status == "measured" else None,
        "measured_estimated_tokens": total,
        "config_files": files,
        "unmeasured_files": errors,
        "basis": "local MCP config bytes, or only the mcpServers object when embedded in .devin/config.json; chars/4 estimate",
    }, list(servers.values()), inventory_errors)


def _parse_tool_spec_values(values):
    explicit = {}
    errors = []
    for spec in values or []:
        name, sep, path = spec.partition("=")
        if not sep or not name or not path:
            errors.append(f"bad --mcp-tools spec (want server=path): {spec}")
            continue
        explicit[name] = os.path.expanduser(path)
    return explicit, errors


def _safe_server_filename(server):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", server)


def _find_tool_dump(project, server, explicit):
    if server in explicit:
        path = explicit[server]
        if os.path.isfile(path):
            return path, None
        return None, f"explicit tool dump not found: {path}"
    safe = _safe_server_filename(server)
    names = [f"tools_{safe}.json", f"{safe}.tools.json"]
    dirs = [
        project,
        os.path.join(project, ".devin"),
        os.path.join(project, ".devin", "mcp-tools"),
        devin_home(),
        os.path.join(devin_home(), "mcp-tools"),
    ]
    for manifest, _scope in _plugin_manifests(project):
        plugin_root = os.path.dirname(os.path.dirname(manifest))
        dirs.extend([
            plugin_root,
            os.path.join(plugin_root, ".devin"),
            os.path.join(plugin_root, "mcp-tools"),
        ])
    seen = set()
    for directory in dirs:
        for name in names:
            path = os.path.join(directory, name)
            key = _norm_path(path)
            if key not in seen and os.path.isfile(path):
                return path, None
            seen.add(key)
    return None, "no local tool dump (expected tools_<server>.json or <server>.tools.json)"


def _coerce_tools(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("tools", "result", "data"):
            value = data.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict) and isinstance(value.get("tools"), list):
                return value["tools"]
        if "name" in data:
            return [data]
    return None


def measure_tool_dump(path):
    content, err = _read_text(path)
    if err:
        return None, f"cannot read tool dump: {err}"
    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        return None, f"cannot parse tool dump: {e}"
    tools = _coerce_tools(data)
    if tools is None:
        return None, "tool dump contains no tool list"
    total_chars = 0
    count = 0
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        name = tool.get("name", "") or ""
        desc = tool.get("description", "") or ""
        schema = tool.get("input_schema", "") or tool.get("inputSchema", "")
        if isinstance(schema, (dict, list)):
            schema = json.dumps(schema)
        total_chars += len(str(name)) + len(str(desc)) + len(str(schema))
        count += 1
    if count == 0 and tools:
        return None, "tool dump contains no tool objects"
    return {
        "tokens": estimate_tokens(total_chars),
        "chars": total_chars,
        "tool_count": count,
    }, None


def _server_enabled(scfg):
    # Only an explicit disabled flag is known-inactive. Malformed entries are
    # treated as active-but-unknown so their tool cost stays unmeasured rather
    # than silently disappearing.
    return not (isinstance(scfg, dict) and bool(scfg.get("disabled", False)))


def measure_mcp_tool_definitions(project, servers, inventory_errors, spec_values):
    explicit, spec_errors = _parse_tool_spec_values(spec_values)
    known_names = {s["name"] for s in servers}
    unknown_explicit = sorted(set(explicit) - known_names)
    errors = (list(inventory_errors) + spec_errors
              + [f"--mcp-tools dump for unknown server: {n}"
                 for n in unknown_explicit])
    active = [s for s in servers if _server_enabled(s.get("config"))]
    disabled = sorted(s["name"] for s in servers if not _server_enabled(s.get("config")))

    if inventory_errors:
        return {
            "status": "unmeasured",
            "estimated_tokens": None,
            "measured_estimated_tokens": 0,
            "servers": [],
            "measured_servers": 0,
            "unmeasured_servers": sorted(s["name"] for s in active),
            "disabled_servers": disabled,
            "complete": False,
            "reason": "MCP server inventory could not be parsed",
            "errors": errors,
        }
    if not active:
        if servers or _mcp_config_specs(project):
            return {
                "status": "measured",
                "estimated_tokens": 0,
                "measured_estimated_tokens": 0,
                "servers": [],
                "measured_servers": 0,
                "unmeasured_servers": [],
                "disabled_servers": disabled,
                "complete": not errors,
                "reason": "no active MCP servers in local config",
                "errors": errors,
            }
        return {
            "status": "unmeasured",
            "estimated_tokens": None,
            "measured_estimated_tokens": 0,
            "servers": [],
            "measured_servers": 0,
            "unmeasured_servers": [],
            "disabled_servers": disabled,
            "complete": False,
            "reason": "no local MCP config found",
            "errors": errors,
        }

    rows = []
    unmeasured = []
    total = 0
    measured_count = 0
    for server in sorted(active, key=lambda s: s["name"]):
        name = server["name"]
        dump, find_err = _find_tool_dump(project, name, explicit)
        row = {"server": name, "configured_in": server["configured_in"]}
        if find_err:
            row.update({"status": "unmeasured", "reason": find_err})
            unmeasured.append(name)
        else:
            measured, measure_err = measure_tool_dump(dump)
            if measure_err:
                row.update({"status": "unmeasured", "dump": dump,
                            "reason": measure_err})
                unmeasured.append(name)
            else:
                row.update({"status": "measured", "dump": dump, **measured})
                total += measured["tokens"]
                measured_count += 1
        rows.append(row)

    if measured_count == len(active):
        status = "measured"
    elif measured_count:
        status = "partial"
    else:
        status = "unmeasured"
    return {
        "status": status,
        "estimated_tokens": total if status == "measured" else None,
        "measured_estimated_tokens": total,
        "servers": rows,
        "measured_servers": measured_count,
        "unmeasured_servers": unmeasured,
        "disabled_servers": disabled,
        "complete": not unmeasured and not errors,
        "reason": None if not unmeasured else "missing or unreadable local MCP tool dumps",
        "errors": errors,
        "basis": "mcp_list_tools dump name+description+input_schema; chars/4 estimate",
    }


def measure_loader_skill_surfaces(path):
    """Measure an exported `devin skills list --json` rows file.

    The SessionStart hook must not invoke the CLI recursively or pay its
    latency. This optional calibration input lets a user/agent export the
    loader surface out-of-band, then compare it with the conservative disk
    scan offline.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            rows = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "unmeasured", "estimated_tokens": None,
                "reason": "cannot read loader JSON: " + str(exc),
                "source": path}
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return {"status": "unmeasured", "estimated_tokens": None,
                "reason": "loader JSON must be a rows list",
                "source": path}
    if not all(isinstance(r.get("name"), str)
               and isinstance(r.get("description"), str) for r in rows):
        return {"status": "unmeasured", "estimated_tokens": None,
                "reason": "loader rows must carry string name and description",
                "source": path}
    serialized = "".join(
        "- **%s**: %s\n" % (r.get("name", ""), r.get("description", ""))
        for r in rows)
    trigger_counts = {}
    for row in rows:
        for trigger in row.get("triggers", []):
            if isinstance(trigger, str):
                trigger_counts[trigger] = trigger_counts.get(trigger, 0) + 1
    return {
        "status": "measured",
        "estimated_tokens": estimate_tokens(serialized),
        "chars": len(serialized),
        "rows": len(rows),
        "trigger_counts": trigger_counts,
        "warning_rows": sum(1 for r in rows if r.get("warnings")),
        "error_rows": sum(1 for r in rows if r.get("errors")),
        "basis": "exported CLI rows serialized as '- **name**: description'; chars/4 estimate",
        "source": path,
    }


def measure_skill_surfaces(project):
    """Measure locally discoverable skill metadata, not lazy skill bodies."""
    files = []
    errors = []
    total = 0
    roots = [
        (os.path.join(project, ".devin", "skills"), "project"),
        (os.path.join(devin_home(), "skills"), "user"),
    ]
    seen = set()
    for root, scope in roots:
        for path in _walk_files(root, lambda n: n.lower() == "skill.md"):
            key = _norm_path(path)
            if key in seen:
                continue
            seen.add(key)
            content, err = _read_text(path)
            if err:
                errors.append({"file": path, "scope": scope, "error": err})
                continue
            _fm, raw, _body = _split_frontmatter(content)
            if not raw:
                errors.append({"file": path, "scope": scope,
                               "error": "missing or unterminated frontmatter"})
                continue
            entry = {
                "file": path,
                "scope": scope,
                "chars": len(raw),
                "tokens": estimate_tokens(raw),
            }
            total += entry["tokens"]
            files.append(entry)
    if errors and files:
        status = "partial"
    elif errors:
        status = "unmeasured"
    else:
        status = "measured"
    return {
        "status": status,
        "estimated_tokens": total if status == "measured" else None,
        "measured_estimated_tokens": total,
        "files": files,
        "unmeasured_files": errors,
        "basis": "skill frontmatter metadata only; skill bodies are lazy",
    }


def _plugin_manifests(project):
    manifests = []

    def add(path, scope):
        if os.path.isfile(path):
            manifests.append((path, scope))

    add(os.path.join(project, ".devin-plugin", "plugin.json"), "project")
    try:
        children = sorted(os.listdir(project))
    except OSError:
        children = []
    for child in children:
        if child in (".git", "node_modules"):
            continue
        add(os.path.join(project, child, ".devin-plugin", "plugin.json"),
            "local_child")
    for root in (os.path.join(devin_home(), "plugins"),
                 os.path.join(devin_home(), ".devin", "plugins")):
        try:
            children = sorted(os.listdir(root))
        except OSError:
            continue
        for child in children:
            add(os.path.join(root, child, ".devin-plugin", "plugin.json"),
                "user_plugin")
    deduped = []
    seen = set()
    for path, scope in manifests:
        key = _norm_path(path)
        if key not in seen:
            seen.add(key)
            deduped.append((path, scope))
    return deduped


def measure_plugin_surfaces(project):
    """Measure always-on files in locally discoverable plugin directories."""
    manifests = _plugin_manifests(project)
    if not manifests:
        return {
            "status": "unmeasured",
            "estimated_tokens": None,
            "measured_estimated_tokens": 0,
            "plugins": [],
            "complete": False,
            "reason": "no local .devin-plugin/plugin.json manifests discovered; remote or org plugin state is not observable offline",
        }

    plugins = []
    total = 0
    errors = []
    for manifest, scope in manifests:
        root = os.path.dirname(os.path.dirname(manifest))
        entry = {"manifest": manifest, "root": root, "scope": scope,
                 "files": [], "tokens": 0}

        def add_content(path, kind, content, tokens):
            item = {"file": path, "kind": kind, "tokens": tokens,
                    "chars": len(content)}
            entry["files"].append(item)
            entry["tokens"] += tokens

        # When the project itself is the plugin source, its .devin rules are
        # already reported in project_rules. Count them once, not twice.
        project_plugin = _norm_path(root) == _norm_path(project)
        if not project_plugin:
            gr = os.path.join(root, ".devin", "global_rules.md")
            if os.path.isfile(gr):
                content, err = _read_text(gr)
                if err:
                    errors.append({"file": gr, "error": err})
                else:
                    add_content(gr, "rules", content, estimate_tokens(content))
            for path in _walk_files(os.path.join(root, ".devin", "rules"),
                                    lambda n: n.endswith(".md")):
                content, err = _read_text(path)
                if err:
                    errors.append({"file": path, "error": err})
                    continue
                trigger = _rule_trigger(content)
                if trigger in ("always_on", "always-on", "always"):
                    add_content(path, "rules", content, estimate_tokens(content))
        for path in _walk_files(os.path.join(root, "skills"),
                                lambda n: n.lower() == "skill.md"):
            content, err = _read_text(path)
            if err:
                errors.append({"file": path, "error": err})
                continue
            _fm, raw, _body = _split_frontmatter(content)
            if not raw:
                errors.append({"file": path,
                               "error": "missing or unterminated frontmatter"})
                continue
            add_content(path, "skill_metadata", raw, estimate_tokens(raw))
        plugins.append(entry)
        total += entry["tokens"]

    return {
        # Even with local plugins measured, remote/org-required plugin state is
        # not observable offline. The number is therefore a measured local part,
        # never a claim of complete plugin cost.
        "status": "partial",
        "estimated_tokens": None,
        "measured_estimated_tokens": total,
        "plugins": plugins,
        "unmeasured_files": errors,
        "complete": False,
        "reason": "only locally discoverable plugin files are measured; remote or org plugin state is not observable offline",
        "basis": "plugin always-on rules plus skill frontmatter; plugin MCP config and tool dumps are reported in the mcp sections",
    }


def combined_status(sections):
    statuses = [s["status"] for s in sections]
    if all(s == "measured" for s in statuses):
        return "measured"
    if all(s == "unmeasured" for s in statuses):
        return "unmeasured"
    return "partial"




def report_full(project, explicit_path=None, as_json=False, tool_specs=None,
                loader_json=None):
    bundle_models, context_budget = load_bundle_data()
    parent, subagent = get_default_models(bundle_models)
    smart_zone_tokens = context_budget.get("smart_zone_tokens", 100_000)

    rules = measure_standard_rules(project, explicit_path)
    project_rules = measure_project_rules(project)
    mcp_static, servers, inventory_errors = measure_mcp_static(project)
    mcp_tools = measure_mcp_tool_definitions(
        project, servers, inventory_errors, tool_specs)
    skills = measure_skill_surfaces(project)
    if loader_json:
        calibration = measure_loader_skill_surfaces(loader_json)
    else:
        calibration = {"status": "unmeasured", "estimated_tokens": None,
                       "reason": "no --skills-loader-json supplied"}
    if calibration.get("estimated_tokens") is not None:
        calibration["disk_minus_loader_tokens"] = (
            skills["measured_estimated_tokens"] - calibration["estimated_tokens"])
    skills["loader_calibration"] = calibration
    plugins = measure_plugin_surfaces(project)

    mcp_measured = (mcp_static["measured_estimated_tokens"]
                    + mcp_tools["measured_estimated_tokens"])
    mcp_status = combined_status([mcp_static, mcp_tools])
    mcp = {
        "status": mcp_status,
        "estimated_tokens": mcp_measured if mcp_status == "measured" else None,
        "measured_estimated_tokens": mcp_measured,
        "static_config": mcp_static,
        "tool_definitions": mcp_tools,
    }

    named_sections = [
        ("rules", rules),
        ("project_rules", project_rules),
        ("mcp", mcp),
        ("skills", skills),
        ("plugins", plugins),
    ]
    measured_total = sum(s["measured_estimated_tokens"] for _n, s in named_sections)
    incomplete = [n for n, s in named_sections if s["status"] != "measured"]
    total_status = "measured" if not incomplete else "partial"
    share_rows = []
    seen_models = set()
    for model in (parent, subagent):
        if isinstance(model, dict) and model.get("context_window"):
            key = (model.get("id"), model["context_window"])
            if key in seen_models:
                continue
            seen_models.add(key)
            share_rows.append({
                "model_id": model.get("id", "?"),
                "name": model.get("name", "?"),
                "share_pct": round(100.0 * measured_total / model["context_window"], 2),
            })
    smart_zone_share = (100.0 * measured_total / smart_zone_tokens
                        if smart_zone_tokens else 0.0)
    total = {
        "status": total_status,
        "estimated_tokens": measured_total,
        "measured_estimated_tokens": measured_total,
        "measured_only": bool(incomplete),
        "unmeasured_sections": incomplete,
        "complete": not incomplete,
        "note": "estimated_tokens is the measured subtotal; unmeasured sections are additive unknowns, not zero",
    }
    if calibration.get("estimated_tokens") is not None:
        calibrated_total = (measured_total
                            - skills["measured_estimated_tokens"]
                            + calibration["estimated_tokens"])
        total["loader_calibrated_estimated_tokens"] = calibrated_total
        total["loader_calibrated_basis"] = (
            "measured subtotal with the conservative skill disk scan replaced "
            "by the exported CLI loader serialization")
        if smart_zone_tokens:
            total["loader_calibrated_smart_zone_share_pct"] = round(
                100.0 * calibrated_total / smart_zone_tokens, 2)
    payload = {
        "ok": True,
        "mode": "full",
        "project": project,
        "measurement": {
            "offline": True,
            "read_only": True,
            "heuristic": "chars/4",
            "provider_exact": False,
        },
        "rules": rules,
        "project_rules": project_rules,
        "mcp": mcp,
        "skills": skills,
        "plugins": plugins,
        "total": total,
        "total_estimated_tokens": measured_total,
        "window_shares": share_rows,
        "smart_zone_tokens": smart_zone_tokens,
        "smart_zone_share_pct": round(smart_zone_share, 2),
    }


    if as_json:
        print(_dumps(payload))
        return 0

    def fmt_section(label, section, extra=""):
        tokens = section["measured_estimated_tokens"]
        detail = f" ({extra})" if extra else ""
        if section["status"] == "measured":
            return f"  {label}: measured ~{tokens} tokens{detail}"
        return (f"  {label}: {section['status']}; measured subtotal "
                f"~{tokens} tokens{detail}")

    lines = [
        "context-budget full: fixed prompt cost estimate (chars/4)",
        fmt_section("rules", rules, f"{len(rules['files'])} files"),
        fmt_section("project rules", project_rules,
                    f"{len(project_rules['files'])} always-on files"),
        fmt_section("mcp static config", mcp_static,
                    f"{len(mcp_static['config_files'])} configs"),
        fmt_section("mcp tool definitions", mcp_tools,
                    f"{mcp_tools['measured_servers']} measured servers"),
        fmt_section("skill surfaces", skills, f"{len(skills['files'])} skills"),
        fmt_section("plugin surfaces", plugins, f"{len(plugins['plugins'])} plugins"),
        f"  TOTAL measured subtotal: ~{measured_total} tokens",
        f"  completeness: {total_status}"
        + (f"; unmeasured sections: {', '.join(incomplete)}" if incomplete else ""),
        f"  smart-zone share (~{smart_zone_tokens:,}): {smart_zone_share:.2f}%",
    ]
    if "loader_calibrated_estimated_tokens" in total:
        lines.append(
            "  TOTAL loader-calibrated subtotal: ~"
            f"{total['loader_calibrated_estimated_tokens']} tokens")
    body = "\n".join(lines)
    print(body, file=sys.stderr)
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": body}}))
    return 0


def report(path, as_json=False, simulated_tokens=None):
    bundle_models, context_budget = load_bundle_data()
    parent, subagent = get_default_models(bundle_models)
    smart_zone_tokens = context_budget.get("smart_zone_tokens", 100_000)

    if simulated_tokens is not None:
        # Generate deterministic padding to test the smart-zone nudge without
        # needing a real rules file of that size.
        content = "x" * (simulated_tokens * CHARS_PER_TOKEN)
        extras = []
    else:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                content = f.read()
        except (OSError, IOError) as e:
            print(f"context-budget: cannot read {path}: {e}", file=sys.stderr)
            return 1
        extras = find_extra_rules(path)
    chars = len(content)
    tok = estimate_tokens(content)
    lines = content.count("\n") + 1

    # Also scan extra rules files for total context budget
    extra_total_tok = 0
    extra_details = []
    for ep in extras:
        try:
            with open(ep, encoding="utf-8", errors="replace") as f:
                ec = f.read()
            et = estimate_tokens(ec)
            extra_total_tok += et
            extra_details.append({"file": ep, "tokens": et})
        except (OSError, IOError):
            pass

    total_tok = tok + extra_total_tok
    if emit_metric is not None:
        emit_metric(
            "context-budget",
            file=path,
            estimated_tokens=tok,
            extra_rules_tokens=extra_total_tok,
            total_rules_tokens=total_tok,
        )
    smart_zone_share = (100.0 * total_tok / smart_zone_tokens
                        if smart_zone_tokens else 0.0)

    share_rows = []
    seen_models = set()
    for m in (parent, subagent):
        if isinstance(m, dict) and m.get("context_window"):
            key = (m.get("id"), m["context_window"])
            if key in seen_models:
                continue
            seen_models.add(key)
            share = 100.0 * total_tok / m["context_window"]
            share_rows.append({
                "model_id": m.get("id", "?"),
                "name": m.get("name", "?"),
                "share_pct": round(share, 2)})

    if as_json:
        print(_dumps({
            "file": path,
            "chars": chars,
            "estimated_tokens": tok,
            "lines": lines,
            "window_shares": share_rows,
            "extra_rules_files": extra_details,
            "extra_rules_tokens": extra_total_tok,
            "total_rules_tokens": total_tok,
            "smart_zone_tokens": smart_zone_tokens,
            "smart_zone_share_pct": round(smart_zone_share, 2),
        }))
        return 0

    lines = [
        f"context-budget: {path}",
        f"  chars:    {chars}",
        f"  lines:    {lines}",
        f"  tokens:   ~{tok} (chars/4 heuristic)",
    ]
    for row in share_rows:
        lines.append(f"  {row['model_id']} share ({row['name']}): {row['share_pct']:.2f}%")
    if extras:
        lines.append(f"  extra rules files: {len(extras)} (~{extra_total_tok} tokens)")
        for ed in extra_details:
            lines.append(f"    - {ed['file']}: ~{ed['tokens']} tokens")
        lines.append(f"  TOTAL rules tokens: ~{total_tok}")
        for row in share_rows:
            lines.append(f"  TOTAL {row['model_id']} share: {row['share_pct']:.2f}%")
    lines.append(f"  smart-zone share (~{smart_zone_tokens:,}): {smart_zone_share:.2f}%")
    if total_tok >= smart_zone_tokens:
        lines.append(f"  SMART ZONE NUDGE: loaded rules are at or above ~{smart_zone_tokens:,} tokens.")
        lines.append(f"    Prefer `/clear` (fresh thread) over `/compact`; compaction keeps lossy")
        lines.append(f"    sediment and still consumes attention. See `context-hygiene`.")
    elif share_rows and share_rows[0]["share_pct"] >= 10:
        lines.append(f"  WARN: total rules are >=10% of a {share_rows[0]['model_id']} window before the first")
        lines.append(f"        message. Consider compressing/modularizing (context-hygiene).")
    body = "\n".join(lines)
    print(body, file=sys.stderr)
    # session-start runner drops child stderr; additionalContext is what
    # actually surfaces the budget report to the agent (C80).
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": body}}))
    return 0


def main():
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    ap = argparse.ArgumentParser(description="Context budget reporter")
    ap.add_argument("path", nargs="?", help="path to AGENTS.md (auto-located if omitted)")
    ap.add_argument("--json", action="store_true", help="emit JSON to stdout")
    ap.add_argument("--full", action="store_true",
                    help="measure all locally discoverable fixed prompt-cost sections")
    ap.add_argument("--mcp-tools", action="append", metavar="SERVER=PATH",
                    help="use a local mcp_list_tools dump for SERVER; repeatable")
    ap.add_argument("--skills-loader-json", metavar="PATH",
                    help="calibrate skill surface against an exported `devin skills list --json` rows file")
    ap.add_argument("--simulate", type=int, metavar="TOKENS",
                    help="simulate a rules file of TOKENS tokens to test the smart-zone nudge")
    args = ap.parse_args()

    # Drain stdin if present (hook payload) so the hook shell doesn't block.
    try:
        if not sys.stdin.isatty():
            sys.stdin.read()
    except (OSError, ValueError):
        pass

    if args.full and args.simulate is not None:
        print("context-budget: --full and --simulate are mutually exclusive", file=sys.stderr)
        sys.exit(1)
    if args.skills_loader_json and not args.full:
        print("context-budget: --skills-loader-json requires --full", file=sys.stderr)
        sys.exit(1)
    if args.full:
        project = os.path.abspath(os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd())
        sys.exit(report_full(project, explicit_path=args.path,
                             as_json=args.json, tool_specs=args.mcp_tools,
                             loader_json=args.skills_loader_json))

    if args.simulate is not None:
        path = "<simulated>"
    else:
        path = args.path or find_agents_md()
    if not path:
        print("context-budget: no AGENTS.md found", file=sys.stderr)
        sys.exit(0)  # fail-open: not a blocking hook
    sys.exit(report(path, as_json=args.json, simulated_tokens=args.simulate))


if __name__ == "__main__":
    main()
