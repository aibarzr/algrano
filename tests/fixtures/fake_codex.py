"""Imita `codex exec` para pruebas: lee stdin y escribe una respuesta enlatada en -o."""

import json
import os
import sys


def main() -> int:
    args = sys.argv[1:]
    out = args[args.index("-o") + 1] if "-o" in args else None
    schema = args[args.index("--output-schema") + 1] if "--output-schema" in args else None
    prompt = sys.stdin.read()
    code = int(os.environ.get("FAKE_CODEX_EXIT", "0"))
    if code:
        sys.stderr.write(os.environ.get("FAKE_CODEX_STDERR", "error"))
        return code
    if schema is None or not os.path.exists(schema):
        sys.stderr.write("missing schema")
        return 2
    json.load(open(schema, encoding="utf-8"))
    if out is None or not prompt:
        sys.stderr.write("missing -o or prompt")
        return 2
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(os.environ.get("FAKE_CODEX_RESPONSE", "{}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
