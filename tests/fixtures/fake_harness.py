"""Imita el CLI de un harness para pruebas.

Detecta el harness por argv (`exec` -> codex, `-p` -> claude, `--print=` -> agy)
o por FAKE_HARNESS. Controlado por variables:
FAKE_HARNESS_RESPONSE (JSON de la respuesta), FAKE_HARNESS_EXIT y FAKE_HARNESS_STDERR.
"""

import json
import os
import sys


def fake_codex(args: list[str]) -> int:
    out = args[args.index("-o") + 1] if "-o" in args else None
    schema = args[args.index("--output-schema") + 1] if "--output-schema" in args else None
    prompt = sys.stdin.read()
    if schema is None or not os.path.exists(schema):
        sys.stderr.write("missing schema")
        return 2
    json.load(open(schema, encoding="utf-8"))
    if out is None or not prompt:
        sys.stderr.write("missing -o or prompt")
        return 2
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(os.environ.get("FAKE_HARNESS_RESPONSE", "{}"))
    return 0


def fake_claude(args: list[str]) -> int:
    prompt = sys.stdin.read()
    if "--json-schema" not in args or not prompt:
        sys.stderr.write("missing --json-schema or prompt")
        return 2
    json.loads(args[args.index("--json-schema") + 1])
    structured = json.loads(os.environ.get("FAKE_HARNESS_RESPONSE", "{}"))
    out = {"is_error": False, "result": json.dumps(structured), "structured_output": structured}
    sys.stdout.write(json.dumps(out))
    return 0


def fake_antigravity(args: list[str]) -> int:
    prompt = next((a[len("--print=") :] for a in args if a.startswith("--print=")), "")
    schema = args[args.index("--json-schema") + 1] if "--json-schema" in args else None
    if not prompt or schema is None or not os.path.exists(schema):
        sys.stderr.write("missing --print= or schema")
        return 2
    structured = json.loads(os.environ.get("FAKE_HARNESS_RESPONSE", "{}"))
    out = {
        "status": "SUCCESS",
        "response": json.dumps(structured),
        "structured_output": structured,
    }
    sys.stdout.write(json.dumps(out))
    return 0


FAKES = {"codex": fake_codex, "claude": fake_claude, "antigravity": fake_antigravity}


def detect(args: list[str]) -> str:
    if os.environ.get("FAKE_HARNESS"):
        return os.environ["FAKE_HARNESS"]
    if args and args[0] == "exec":
        return "codex"
    if any(a.startswith("--print=") for a in args):
        return "antigravity"
    if args and args[0] == "-p":
        return "claude"
    return "unknown"


def main() -> int:
    args = sys.argv[1:]
    code = int(os.environ.get("FAKE_HARNESS_EXIT", "0"))
    if code:
        sys.stderr.write(os.environ.get("FAKE_HARNESS_STDERR", "error"))
        return code
    fake = FAKES.get(detect(args))
    if fake is None:
        sys.stderr.write("harness no soportado por el fake")
        return 2
    return fake(args)


if __name__ == "__main__":
    sys.exit(main())
