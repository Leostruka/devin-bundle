import subprocess
import sys


def c49(ctx):
    proc = subprocess.run(
        [sys.executable, "scripts/check-tool-categories.py"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    output = (proc.stdout + proc.stderr).strip()
    warning_lines = []
    for line in output.splitlines():
        print("  " + line)
        if line.startswith("WARN tool-category review due:"):
            warning_lines.append(line[5:].strip())
    if proc.returncode != 0:
        ctx.errors.append("tool-categories registry invalid")
    elif "OK tool-categories:" not in output:
        ctx.errors.append("tool-categories validator did not report success")
    for warning in warning_lines:
        ctx.warnings.append(warning)
