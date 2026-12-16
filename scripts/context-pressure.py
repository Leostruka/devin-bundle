#!/usr/bin/env python3
"""Context pressure estimator — PostToolUse hook.

Estimates cumulative context-window consumption by tracking tool call
outputs across a session. Writes a marker file with running totals so
each invocation builds on the previous one. Warns to stderr when
estimated usage crosses thresholds (60% warn, 75% critical, 80% clear).

This is a HEURISTIC — it cannot see the actual context window. It estimates
based on:
  1. AGENTS.md token cost (measured once at SessionStart by context-budget.py)
  2. Cumulative tool output sizes (tracked via marker file)
  3. MCP tool-definition overhead (estimated from mcp_config.json)

Since Devin CLI does not expose live token counts, this script estimates
from observable signals (tool output sizes, rules file size, MCP config).
Thresholds and model windows are read from data/bundle-models.json and
data/context-budget.json.

Stdin (hook mode):
  {"hook_event_name": "PostToolUse", "tool_name": "exec", "session_id": "...", "tool_input": {...}, "tool_output": "..."}

Manual:
  python3 context-pressure.py --reset              # clear session marker
  python3 context-pressure.py --report             # show current estimate
  python3 context-pressure.py --model <MODEL_ID>   # use specific model's window

Token estimate: chars/4 heuristic. This is an estimate, not exact.
"""
import sys, os, re, json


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


def get_parent_model():
    """Read the active parent model from the Devin CLI config, if available.

    Falls back to BUNDLE_DEFAULT_MODEL env var or bundle-models.json if config
    is not present. Use this as the fallback window when the hook payload does
    not provide a model and no data file is present.
    """
    cfg_path = os.path.join(devin_home(), "config.json")
    try:
        with open(cfg_path, encoding="utf-8", errors="replace") as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError):
        return ""
    agent = cfg.get("agent", {})
    if isinstance(agent, dict):
        return agent.get("model", "")
    return ""


CHARS_PER_TOKEN = 4
SELECTED_MODEL = None  # set by --model in report mode

# Fallback thresholds; overridden by data/context-budget.json
WARN_PCT = 60
CRITICAL_PCT = 75
CLEAR_PCT = 80

MARKER_DIR = devin_home()
MARKER_FILE = os.path.join(MARKER_DIR, "context-pressure.json")
MODEL_DATA = None  # loaded lazily


def estimate_tokens(text):
    if not text:
        return 0
    return len(text) // CHARS_PER_TOKEN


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


def load_bundle_file(name):
    root = find_bundle_root()
    if not root:
        return None
    path = os.path.join(root, "data", name)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def load_model_data():
    global MODEL_DATA
    if MODEL_DATA is not None:
        return MODEL_DATA
    # Prefer bundle-models.json; fall back to legacy model-context-windows.json
    MODEL_DATA = load_bundle_file("bundle-models.json") or load_bundle_file("model-context-windows.json")
    return MODEL_DATA


def get_default_window():
    """Return the default parent model window from bundle-models.json."""
    data = load_model_data()
    if data:
        for m in data.get("models", []):
            if m.get("is_default_parent"):
                return m.get("context_window", 200_000)
        # Legacy model-context-windows.json does not have is_default_parent
        first = data.get("models", [{}])[0]
        return first.get("context_window", 200_000)
    return 200_000


def resolve_model_id(model_id=None):
    """Resolve a model id, falling back to env/config/bundle default."""
    if model_id:
        return model_id
    model_id = os.environ.get("BUNDLE_DEFAULT_MODEL")
    if model_id:
        return model_id
    model_id = get_parent_model()
    if model_id:
        return model_id
    data = load_model_data()
    if data:
        return data.get("default_parent_model", "")
    return ""


def get_model_window(model_id=None):
    """Get context window size for a model.

    If no model is provided, infer the active parent model from env, Devin CLI
    config, or bundle-models.json.
    """
    data = load_model_data()
    model_id = resolve_model_id(model_id)
    if not model_id:
        return get_default_window()
    if data:
        for m in data.get("models", []):
            mid = m.get("id", "").lower()
            name = m.get("name", "").lower()
            if model_id.lower() in mid or model_id.lower() in name:
                return m.get("context_window", get_default_window())
    return get_default_window()


def free_window_expiry(entry):
    """Parse a registry entry's free_until into an aware datetime, or None.

    Date-only form ('2026-12-08') means free through the end of that UTC date,
    matching the vendor's 'free through <date>' wording; datetime form carries
    its own offset ('2026-12-04T18:00:00Z').
    """
    import datetime
    free_until = entry.get("free_until")
    if not free_until:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", free_until):
        base = datetime.datetime.fromisoformat(free_until).replace(
            tzinfo=datetime.timezone.utc)
        return base + datetime.timedelta(days=1)
    return datetime.datetime.fromisoformat(free_until.replace("Z", "+00:00"))


def normalize_account_tier(value):
    """Normalize account tier spellings such as 'Devin Pro' to registry ids."""
    if not value:
        return ""
    normalized = str(value).strip().lower()
    if normalized.startswith("devin "):
        normalized = normalized[len("devin "):]
    return normalized.replace(" ", "-")


def is_currently_free(model_id, now=None, account_tier=None):
    """Date-aware cost resolution: cost_tier 'free' holds only inside the window.

    Static cost_tier alone goes stale silently when a promotional window closes;
    policy checks (audit, validation tests) must use this instead of the raw field.
    By default this preserves the plan-unaware promotional-window semantics used
    by the held-out registry contract. Passing account_tier additionally honors
    vendor plan-included pricing declared in free_on_plans.
    """
    import datetime
    data = load_model_data()
    if not data:
        return False
    entry = None
    for m in data.get("models", []):
        if m.get("id") == model_id:
            entry = m
            break
    if entry is None or entry.get("cost_tier") != "free":
        return False
    if entry.get("free_tier_permanent"):
        return True
    tier = normalize_account_tier(account_tier)
    free_plans = {normalize_account_tier(plan) for plan in entry.get("free_on_plans", [])}
    if tier and tier in free_plans:
        return True
    expiry = free_window_expiry(entry)
    if expiry is None:
        return True
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    return now < expiry


def get_thresholds():
    # Prefer dedicated context-budget file; fall back to bundle-models or constants
    budget = load_bundle_file("context-budget.json")
    if budget:
        t = budget.get("thresholds", {})
        return t.get("warn_pct", WARN_PCT), t.get("critical_pct", CRITICAL_PCT), t.get("clear_recommended_pct", CLEAR_PCT)
    data = load_model_data()
    if data:
        t = data.get("thresholds", {})
        return t.get("warn_pct", WARN_PCT), t.get("critical_pct", CRITICAL_PCT), t.get("clear_recommended_pct", CLEAR_PCT)
    return WARN_PCT, CRITICAL_PCT, CLEAR_PCT


def estimate_mcp_overhead():
    """Estimate token cost of MCP tool definitions from mcp_config.json."""
    root = find_bundle_root()
    if not root:
        return 0
    mcp_path = os.path.join(root, "mcp_config.json")
    if not os.path.isfile(mcp_path):
        return 0
    try:
        with open(mcp_path, encoding="utf-8", errors="replace") as f:
            config = json.load(f)
    except (OSError, json.JSONDecodeError):
        return 0
    # Each server injects tool definitions. We can't measure them without
    # calling mcp_list_tools, but we can estimate from the config complexity.
    # A typical MCP server with 10 tools adds ~2000-5000 tokens of definitions.
    servers = config.get("mcpServers", {})
    # Conservative estimate: 3000 tokens per configured server
    return len(servers) * 3000


def estimate_rules_cost():
    """Estimate token cost of AGENTS.md."""
    root = find_bundle_root()
    paths_to_check = []
    if root:
        paths_to_check.append(os.path.join(root, "AGENTS.md"))
    paths_to_check.append(os.path.join(devin_home(), "AGENTS.md"))
    for p in paths_to_check:
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    return estimate_tokens(f.read())
            except OSError:
                pass
    return 0


def load_marker():
    try:
        with open(MARKER_FILE, encoding="utf-8", errors="replace") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"tool_output_tokens": 0, "calls": 0, "session_start": None}


def save_marker(marker):
    try:
        os.makedirs(MARKER_DIR, exist_ok=True)
        with open(MARKER_FILE, "w", encoding="utf-8") as f:
            json.dump(marker, f)
    except OSError:
        pass  # fail-open


def read_stdin():
    try:
        if not sys.stdin.isatty():
            return sys.stdin.read()
    except (OSError, ValueError):
        pass
    return ""


def process_hook(payload_str):
    """Process a PostToolUse hook payload and update the marker."""
    try:
        payload = json.loads(payload_str) if payload_str else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    sid = payload.get("session_id") or ""
    if not sid:
        # The marker is session-scoped. Validated CLI hook payloads always
        # carry session_id; malformed or synthetic probes do not, and letting
        # them mutate or reset the marker silently attributes test traffic to
        # the user's live session.
        return 0

    if payload.get("hook_event_name") == "PostCompaction":
        # The compactor just rewrote the live context; cumulative output
        # totals describe pre-compaction history, not live pressure. Without
        # this reset p inflates without bound (observed p=20.6 in
        # .devin/laya/shadow.jsonl, 2026-11-25) and every threshold trips
        # forever on a context that no longer exists.
        try:
            os.remove(MARKER_FILE)
        except OSError:
            pass
        return 0

    resp = payload.get("tool_response") or payload.get("tool_output") or {}
    if isinstance(resp, dict):
        tool_output = (resp.get("output") or resp.get("stdout")
                       or resp.get("content") or "")
        if not isinstance(tool_output, str):
            tool_output = json.dumps(tool_output, ensure_ascii=False)
    else:
        tool_output = str(resp)

    output_tokens = estimate_tokens(tool_output)

    marker = load_marker()
    import datetime
    stale = False
    if marker.get("session_start"):
        try:
            age_h = (datetime.datetime.now()
                     - datetime.datetime.fromisoformat(
                         marker["session_start"])).total_seconds() / 3600
            stale = age_h > 12
        except (ValueError, TypeError):
            stale = True
    if stale or (sid and marker.get("session_id")
                 and marker["session_id"] != sid):
        marker = {"tool_output_tokens": 0, "calls": 0,
                  "session_start": None, "session_id": sid}
    if sid:
        marker["session_id"] = sid
    if not marker.get("session_start"):
        marker["session_start"] = datetime.datetime.now().isoformat()

    for _k in ("tool_output_tokens", "calls"):
        if not isinstance(marker.get(_k), (int, float)) \
                or isinstance(marker.get(_k), bool):
            marker[_k] = 0
    marker["tool_output_tokens"] += output_tokens
    marker["calls"] += 1

    # Estimate total context
    rules_tokens = estimate_rules_cost()
    mcp_tokens = estimate_mcp_overhead()
    # Estimate conversation overhead: each turn has input + output overhead
    # beyond what we track. Rough: 200 tokens per call for input/metadata.
    conv_overhead = marker["calls"] * 200
    total_est = rules_tokens + mcp_tokens + marker["tool_output_tokens"] + conv_overhead

    # Get model window (hook payload may provide model; otherwise infer from config)
    model_id = payload.get("model", "")
    window = get_model_window(model_id)
    warn_pct, critical_pct, clear_pct = get_thresholds()

    pct = 100.0 * total_est / window if window > 0 else 0

    # compact-gate runs immediately after this hook in the consolidated
    # PostToolUse chain. Persist the estimate it would otherwise recompute
    # from the same static model/rules/MCP inputs on every tool call.
    marker["total_est_tokens"] = total_est
    marker["context_window"] = window

    save_marker(marker)

    # Report only at/above warn_pct (no per-call noise). stderr covers direct
    # invocation; additionalContext is what actually surfaces under _hookrun -
    # child stderr is dropped there (fail_closed treats stderr as rejection),
    # so without this the advisory reached nobody.
    if pct >= warn_pct:
        level = "WARN" if pct < critical_pct else ("CRITICAL" if pct < clear_pct else "CLEAR NOW")
        lines = [
            f"context-pressure: {level} — ~{total_est}/{window} tokens ({pct:.0f}%)",
            f"  rules: ~{rules_tokens}  mcp: ~{mcp_tokens}  tool-output: ~{marker['tool_output_tokens']}  calls: {marker['calls']}",
        ]
        if pct >= clear_pct:
            lines.append(f"  ACTION: clear or compact now. Lost-in-the-middle is severe at {pct:.0f}%.")
            lines.append("  Default: clear (blank slate). Use compact only to preserve current task intent.")
        elif pct >= critical_pct:
            lines.append("  ACTION: clear or compact soon. Consider context-hygiene for large docs.")
        else:
            lines.append(f"  Monitor: approaching pressure zone. Plan to clear/compact before {critical_pct}%.")
        body = "\n".join(lines)
        print(body, file=sys.stderr)
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": body}}))

    return 0


def report():
    marker = load_marker()
    rules_tokens = estimate_rules_cost()
    mcp_tokens = estimate_mcp_overhead()
    conv_overhead = marker.get("calls", 0) * 200
    total_est = rules_tokens + mcp_tokens + marker.get("tool_output_tokens", 0) + conv_overhead
    window = get_model_window(SELECTED_MODEL)
    warn_pct, critical_pct, clear_pct = get_thresholds()
    pct = 100.0 * total_est / window if window > 0 else 0

    print(f"context-pressure report")
    print(f"  session_start: {marker.get('session_start', 'unknown')}")
    print(f"  tool calls:    {marker.get('calls', 0)}")
    print(f"  rules:         ~{rules_tokens} tokens")
    print(f"  mcp overhead:  ~{mcp_tokens} tokens")
    print(f"  tool output:   ~{marker.get('tool_output_tokens', 0)} tokens")
    print(f"  conv overhead: ~{conv_overhead} tokens")
    print(f"  total est:     ~{total_est} / {window} tokens ({pct:.1f}%)")
    print(f"  thresholds:    warn={warn_pct}%  critical={critical_pct}%  clear={clear_pct}%")
    if pct >= clear_pct:
        print(f"  STATUS: CLEAR NOW — lost-in-the-middle is severe")
    elif pct >= critical_pct:
        print(f"  STATUS: CRITICAL — clear or compact soon")
    elif pct >= warn_pct:
        print(f"  STATUS: WARN — approaching pressure zone")
    else:
        print(f"  STATUS: OK")
    return 0


def reset():
    try:
        os.remove(MARKER_FILE)
        print("context-pressure: marker reset", file=sys.stderr)
    except OSError:
        pass
    return 0


def main():
    global SELECTED_MODEL
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    # Hot path: hook invocation has no CLI args — skip argparse construction
    # entirely (~20ms of pure startup on every PostToolUse).
    if not sys.argv[1:]:
        payload = read_stdin()
        sys.exit(process_hook(payload))

    import argparse
    ap = argparse.ArgumentParser(description="Context pressure estimator")
    ap.add_argument("--reset", action="store_true", help="clear session marker")
    ap.add_argument("--report", action="store_true", help="show current estimate")
    ap.add_argument("--model", help="model ID for window size (e.g. swe-2-1-high, swe-2-1-max)")
    args = ap.parse_args()

    if args.model:
        SELECTED_MODEL = args.model

    if args.reset:
        sys.exit(reset())
    if args.report:
        sys.exit(report())

    # Hook mode: read stdin
    payload = read_stdin()
    sys.exit(process_hook(payload))


# --- Prompt bloat / refinement cost-benefit gate ---

def measure_permanent_context(root=None):
    """Estimate always-loaded tokens from rules, skills, profiles, and hooks.

    Always-loaded context is the text that is present in every session:
    AGENTS.md (rules), agent profiles, skill SKILL.md files, and hook configs.
    On-demand context (individual tool outputs, user prompt, retrieved memory)
    is not counted here.
    """
    root = root or find_bundle_root() or os.getcwd()
    total_chars = 0
    paths = []
    # Global rules
    agents_md = os.path.join(root, "AGENTS.md")
    if os.path.isfile(agents_md):
        paths.append(agents_md)
    # Agent profiles
    agents_dir = os.path.join(root, "agents")
    if os.path.isdir(agents_dir):
        paths.extend(os.path.join(agents_dir, f) for f in os.listdir(agents_dir) if f.endswith(".md"))
    # Skills
    skills_dir = os.path.join(root, "skills")
    if os.path.isdir(skills_dir):
        for skill in os.listdir(skills_dir):
            skill_md = os.path.join(skills_dir, skill, "SKILL.md")
            if os.path.isfile(skill_md):
                paths.append(skill_md)
    # Hook configs
    for cfg in ("hooks.v1.json", "config.json"):
        p = os.path.join(root, cfg)
        if os.path.isfile(p):
            paths.append(p)
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                total_chars += len(f.read())
        except OSError:
            pass
    return total_chars // CHARS_PER_TOKEN


def evaluate_refinement_cost_benefit(before_tokens, after_tokens, benefit_score,
                                    max_cost_benefit_ratio=1.0, min_benefit=0.05):
    """Decide whether a refinement's permanent context growth is justified.

    benefit_score is a normalized improvement (e.g. 0.1 = 10% better).
    Cost is the token increase. A refinement is rejected when the ratio of
    cost growth to context-window size exceeds the benefit by
    max_cost_benefit_ratio, or when the benefit is below min_benefit.

    Returns a dict with verdict and reason.
    """
    delta = after_tokens - before_tokens
    if delta <= 0:
        return {
            "verdict": "accepted",
            "reason": "no permanent context growth",
            "delta_tokens": delta,
            "benefit_score": benefit_score,
        }
    if benefit_score < min_benefit:
        return {
            "verdict": "rejected",
            "reason": f"benefit {benefit_score:.3f} below minimum {min_benefit}",
            "delta_tokens": delta,
            "benefit_score": benefit_score,
        }
    # Normalize cost by a reference window so the ratio is interpretable.
    reference_window = get_default_window() or 200_000
    normalized_cost = delta / reference_window
    if normalized_cost > benefit_score * max_cost_benefit_ratio:
        return {
            "verdict": "rejected",
            "reason": f"context cost {normalized_cost:.4f} exceeds benefit {benefit_score:.4f} * {max_cost_benefit_ratio}",
            "delta_tokens": delta,
            "benefit_score": benefit_score,
        }
    return {
        "verdict": "accepted",
        "reason": "context growth justified by measured benefit",
        "delta_tokens": delta,
        "benefit_score": benefit_score,
    }


# --- Durable session event log prototype ---


def log_event(event_type, payload, log_path=None, session_id=None):
    """Append an idempotent event to the durable session log.

    Keeps recoverable session history outside the active model context.
    Events are append-only; replay is deterministic and skips duplicates by
    idempotency_key.
    """
    if log_path is None:
        log_path = os.path.join(devin_home(), "session-events.jsonl")
    entry = {
        "session_id": session_id or "unknown",
        "event_type": event_type,
        "payload": payload or {},
        "idempotency_key": payload.get("idempotency_key") if isinstance(payload, dict) else None,
    }
    try:
        os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass
    return entry


def replay_events(log_path=None):
    """Replay the durable event log and return a list of events."""
    if log_path is None:
        log_path = os.path.join(devin_home(), "session-events.jsonl")
    events = []
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(ev, dict):
                    events.append(ev)
    except OSError:
        pass
    return events


def resume_state(log_path=None):
    """Resume session state from the durable event log.

    Returns a dict of completed action keys and a list of constraints that have
    been declared. Duplicate idempotency keys are collapsed.
    """
    events = replay_events(log_path)
    completed = {}
    constraints = set()
    for ev in events:
        key = ev.get("idempotency_key") or str(hash(json.dumps(ev, sort_keys=True, default=str)))
        if key in completed:
            continue
        completed[key] = ev
        payload = ev.get("payload", {})
        if isinstance(payload, dict):
            for c in payload.get("constraints", []):
                constraints.add(c)
    return {
        "events": list(completed.values()),
        "completed_keys": set(completed.keys()),
        "constraints": sorted(constraints),
    }


# --- Task-adaptive harness recipes ---

RECIPES = None
RECIPES_DATA = None  # loaded lazily


def load_recipes():
    """Load task recipes from data/recipes.json; fall back to a minimal default."""
    global RECIPES_DATA
    if RECIPES_DATA is not None:
        return RECIPES_DATA
    data = load_bundle_file("recipes.json")
    if data and isinstance(data.get("recipes"), dict):
        RECIPES_DATA = data["recipes"]
    else:
        RECIPES_DATA = {}
    return RECIPES_DATA


def resolve_preferred_model(recipe):
    """Resolve a recipe's preferred_model, using role mapping from bundle-models."""
    env_override = os.environ.get(
        f"BUNDLE_RECIPE_{str(recipe.get('name', '')).upper()}_MODEL")
    if env_override:
        return env_override
    if recipe.get("preferred_model"):
        return recipe["preferred_model"]
    role = recipe.get("preferred_model_role")
    if role:
        data = load_model_data()
        if data:
            if role == "parent":
                return os.environ.get("BUNDLE_DEFAULT_MODEL") or data.get("default_parent_model", get_parent_model() or "")
            if role == "max":
                return os.environ.get("BUNDLE_MAX_MODEL") or data.get("max_role_model", data.get("default_subagent_model", ""))
            if role == "medium":
                return os.environ.get("BUNDLE_MEDIUM_MODEL") or data.get("medium_role_model", "")
            if role == "fast":
                return os.environ.get("BUNDLE_FAST_MODEL") or data.get("fast_role_model", "")
            if role == "subagent":
                return os.environ.get("BUNDLE_DEFAULT_SUBAGENT_MODEL") or data.get("default_subagent_model", "")
            for m in data.get("models", []):
                if m.get("role") == role and m.get("is_default_parent"):
                    return m.get("id", "")
            for m in data.get("models", []):
                if m.get("role") == role:
                    return m.get("id", "")
    return ""


def score_recipe(recipe, instruction, tools, model, confidence_threshold=0.25):
    """Score how well a recipe matches task evidence."""
    if not isinstance(recipe, dict):
        recipe = {}
    instruction = (instruction or "").lower()
    tokens = set(re.findall(r"\w+", instruction))
    signals = recipe.get("instruction_signals") or ()
    if not isinstance(signals, set):
        signals = set(signals)
    overlap = len(tokens & signals)
    instruction_score = min(1.0, overlap / max(1, len(signals)))

    tool_score = 0.0
    if tools:
        available = set(t.lower() for t in tools)
        needed = set(t.lower() for t in (recipe.get("tools") or ()))
        tool_score = len(available & needed) / max(1, len(needed))

    preferred = resolve_preferred_model(recipe)
    model_score = 1.0 if not model or not preferred or model.lower() in preferred.lower() else 0.0

    score = 0.5 * instruction_score + 0.3 * tool_score + 0.2 * model_score
    return {
        "recipe": recipe.get("name", "?"),
        "score": score,
        "instruction_score": instruction_score,
        "tool_score": tool_score,
        "model_score": model_score,
    }


def select_recipe(instruction, tools=None, model=None, recipes=None, confidence_threshold=0.25):
    """Select the best recipe or fall back to the default when uncertain.

    Routing changes are allowed at cache-miss (no confident recipe) or
    compaction boundaries. We do not assume recipes transfer between runtime
    models; the model score is permissive, not mandatory.
    """
    recipes = recipes or load_recipes()
    scored = [score_recipe(r, instruction, tools, model) for r in recipes.values()]
    scored.sort(key=lambda x: x["score"], reverse=True)

    best = scored[0] if scored else None
    if best and best["score"] >= confidence_threshold:
        return {
            "verdict": "routed",
            "recipe": best["recipe"],
            "confidence": best["score"],
            "ranking": scored,
        }
    return {
        "verdict": "fallback",
        "recipe": "default",
        "confidence": best["score"] if best else 0.0,
        "reason": "no recipe met the confidence threshold",
        "ranking": scored,
    }


def evaluate_recipe_against_baseline(recipe_name, task_score, baseline_score, context_budget_tokens, estimated_tokens):
    """Return whether a selected recipe is worth using over the static baseline."""
    if estimated_tokens > context_budget_tokens:
        return {
            "verdict": "rejected",
            "reason": "estimated context exceeds budget",
            "delta_tokens": estimated_tokens - context_budget_tokens,
        }
    if task_score < baseline_score:
        return {
            "verdict": "rejected",
            "reason": "recipe underperforms static baseline",
            "delta_score": task_score - baseline_score,
        }
    return {
        "verdict": "accepted",
        "reason": "recipe matches or beats baseline within budget",
        "delta_score": task_score - baseline_score,
    }


if __name__ == "__main__":
    main()
