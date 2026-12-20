"""Re-run the 2x2 key/seal matrix of examples/departments: each department's viewing key against each
department's seal transaction, with `python -m mor verify FILE --ufvk-file KEY --txid TX` (the light check:
the raw tx from the public explorer, opened on this machine by tools/mor-vk; set MOR_VK if it is not built
in tools/mor-vk).

    python examples/departments/check_matrix.py            # prints the four checks
    python examples/departments/check_matrix.py --write    # also rewrites disclosure.json from the results
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DEPTS = [("Registrar", "registrar", "registrar/grade-register-2026-fall.md"),
         ("Finance", "finance", "finance/payroll-summary-2026-12.md")]


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "mor", *args], cwd=ROOT, capture_output=True, text=True)


def main(write: bool) -> int:
    sys.path.insert(0, str(ROOT))
    from mor.verify import key_fingerprint, read_viewing_key
    depts = []
    for name, slug, doc in DEPTS:
        receipt = json.loads((HERE / (doc + ".mor.json")).read_text(encoding="utf-8"))
        key = HERE / f"{slug}.ufvk.txt"
        depts.append({"name": name, "ufvk_file": f"examples/departments/{slug}.ufvk.txt",
                      "key_fingerprint": key_fingerprint(read_viewing_key(key)),
                      "birthday": int((HERE / f"{slug}.birthday.txt").read_text().strip()),
                      "txid": receipt["txid"], "doc": f"examples/departments/{doc}", "memo": receipt["memo"]})
    matrix, ok = [], True
    for k in depts:
        for d in depts:
            args = ["verify", d["doc"], "--ufvk-file", k["ufvk_file"], "--txid", d["txid"]]
            text = run(args)
            js = run(args + ["--json"])
            r = json.loads(js.stdout)
            print(f"$ python -m mor {' '.join(args)}\n{text.stdout.rstrip()}\n[exit {text.returncode}]\n")
            if r.get("block") and k is d:
                d["height"] = r["block"]
            matrix.append({"key": k["name"], "key_fingerprint": k["key_fingerprint"], "txid": d["txid"],
                           "seal_of": d["name"], "result": "VALID" if r["valid"] else "NOT VALID",
                           "memo_seen": r["seal"] if r["valid"] else None,
                           "reason": None if r["valid"] else r["reason"], "exit": text.returncode})
            ok &= (k is d) == bool(r["valid"])
    if write:
        doc = {"format": "mor-departments/1", "network": "test",
               "institution": "Demo Institute of Records (fictional)",
               "command": "python -m mor verify DOC --ufvk-file KEY --txid TX",
               "departments": depts, "matrix": matrix}
        (HERE / "disclosure.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print("matrix as expected (each key opens only its own department's seal)" if ok else "MATRIX UNEXPECTED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main("--write" in sys.argv))
