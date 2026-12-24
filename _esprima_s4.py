"""Temp: validate the Stage 4 JS block in app.js with esprima."""
import traceback

out = []
try:
    import esprima

    with open("app.js", "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    # Stage 4 block: from the STAGE 4 banner to "window.cancelOrder = cancelOrder;"
    start = None
    end = None
    for idx, ln in enumerate(lines, start=1):
        if start is None and "STAGE 4 — INTERNAL PURCHASE WORKFLOW" in ln:
            start = idx - 1  # include banner comment line above? banner is at idx, use idx
            start = idx
        if end is None and "window.cancelOrder = cancelOrder;" in ln:
            end = idx
    out.append("block lines: start=%s end=%s" % (start, end))
    block = "".join(lines[start - 1:end])
    out.append("block chars: %d" % len(block))

    tree = esprima.parseScript(block, {"tolerant": False})
    out.append("SYNTAX OK")

    # count function declarations / assignments
    fcount = 0
    import re
    fcount = len(re.findall(r"\nfunction\s+\w+", block)) + len(re.findall(r"\w+\s*=\s*function", block))
    out.append("function defs (approx): %d" % fcount)

    # ES2020 token scan (outside strings is hard; just naive scan)
    for tok in ["?.", "??"]:
        if tok in block:
            out.append("WARNING: found token %s" % tok)
except Exception:
    out.append("ERROR")
    out.append(traceback.format_exc())

with open("_esprima_s4.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(out))

print("done")
