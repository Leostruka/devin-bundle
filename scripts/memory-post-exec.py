#!/usr/bin/env python3
"""PostToolUse hook: cue-anchored retrieval after exec based on cues.symbol/keyword.

Evidence:
- arXiv:2607.20972: deterministic retrieval works; voluntary recall does not.
- arXiv:2608.15008: keep retrieved context small.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun

TOP_K = 2


def get_memory_dir():
    """Resolve memory directory from env, falling back to project .devin/memory."""
    return os.environ.get('BUNDLE_MEMORY_DIR') or os.environ.get('DEVIN_MEMORY_DIR') or os.path.join(
        os.environ.get('DEVIN_PROJECT_DIR') or os.getcwd(), '.devin', 'memory'
    )


BASE = get_memory_dir()


def iter_markdown_paths(root):
    """Yield recursive .md paths in glob('**/*.md') order without glob/fnmatch."""
    def dirs_preorder(path):
        yield path
        try:
            entries = list(os.scandir(path))
        except OSError:
            return
        for entry in entries:
            try:
                is_dir = entry.is_dir()
            except OSError:
                is_dir = False
            if is_dir:
                yield from dirs_preorder(entry.path)

    for directory in dirs_preorder(root):
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if entry.name.endswith('.md'):
                yield entry.path


def load_note(path):
    with open(path, encoding='utf-8') as f:
        content = f.read()
    cues = []
    title = ''
    category = ''
    status = ''
    if content.startswith('---'):
        m = re.search(r'^---\n(.*?)\n---', content, re.S)
        if m:
            fm = m.group(1)
            for line in fm.splitlines():
                if line.startswith('title:'):
                    title = line.split(':', 1)[1].strip().strip('"')
                elif line.startswith('category:'):
                    category = line.split(':', 1)[1].strip()
                elif line.startswith('status:'):
                    status = line.split(':', 1)[1].strip()
                elif line.strip().startswith('- '):
                    kv = line.strip()[2:]
                    if ':' in kv:
                        k, v = kv.split(':', 1)
                        cues.append((k.strip(), v.strip().strip('"').lower()))
    body = re.sub(r'^---\n.*?\n---', '', content, flags=re.S, count=1).strip()
    return {
        'rel': path.replace(BASE + os.sep, '').replace('.md', '').replace(os.sep, '/'),
        'title': title,
        'category': category,
        'status': status,
        'cues': cues,
        'body': body,
    }


def score(note, command, output):
    if note['status'] != 'active':
        return 0
    text = (command or '') + ' ' + (output or '')
    text_l = text.lower()
    sc = 0
    for kind, val in note['cues']:
        # '' in text_l is always True - an empty cue value would score on
        # every exec and crowd out real matches.
        if val and val in text_l:
            if kind == 'symbol':
                sc += 5
            elif kind == 'keyword':
                sc += 3
            elif kind == 'path':
                sc += 1
    return sc


def main():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("payload not a dict")
    except (json.JSONDecodeError, EOFError, ValueError):
        sys.exit(0)

    if data.get('hookEventName') != 'PostToolUse' and data.get('hook_event_name') != 'PostToolUse':
        sys.exit(0)

    if data.get('tool_name') != 'exec':
        sys.exit(0)

    tool_input = data.get('tool_input') or {}
    if not isinstance(tool_input, dict):
        sys.exit(0)
    tool_response = data.get('tool_response') or {}
    command = tool_input.get('command', '')
    if not isinstance(command, str):
        command = ''
    output = ''
    if isinstance(tool_response, str):
        output = tool_response
    elif isinstance(tool_response, dict):
        output = tool_response.get('output', '') or tool_response.get('stdout', '')

    if not os.path.isdir(BASE):
        sys.exit(0)

    notes = []
    for p in iter_markdown_paths(BASE):
        if p.endswith('MOC.md'):
            continue
        try:
            notes.append(load_note(p))
        except (OSError, UnicodeDecodeError):
            continue

    scored = [(score(n, command, output), n) for n in notes]
    scored = [(s, n) for s, n in scored if s > 0]
    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        sys.exit(0)

    top = scored[:TOP_K]
    print(f'memory-post-exec: {len(top)} memory note(s) matched exec context', file=sys.stderr)
    lines = [f"> [!note] Memory after exec (`{command[:60]}{'...' if len(command) > 60 else ''}`) — {len(top)} match{'es' if len(top) > 1 else ''}\n"]
    for s, n in top:
        lines.append(f"> **[[{n['rel']}|{n['title']}]]** ({n['category']})\n")
        for bline in n['body'].splitlines():
            bline = bline.strip()
            if bline:
                lines.append(f"> {bline}\n")
                break
        lines.append(">\n")

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": ''.join(lines).rstrip()
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
