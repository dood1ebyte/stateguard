"""Run double-take's layer 1 with each toolkit behind ``stateguard relay stdio``.

The harness is not modified: this imports it, puts the relay in front of each toolkit's
command, and calls ``layer1.main()`` with the remaining arguments. Scoring is the harness's
own: money is counted in the fake provider's ledger, never from what a tool answered.

    DT_HARNESS=/path/to/double-take DT_NODE_DIR=/path/to/double-take/toolkits/node \\
      python3 sg_layer1.py --arm auto --sg "$(command -v stateguard)" -- \\
        --only square,adyen --out runs/auto --tag auto

Arms (``--arm``):

* ``shadow``: observe and log, never change a call.
* ``auto``: ``--retry auto``, the tools declared in ``effects.json``, ``--keys auto`` and
  ``--call-deadline 20`` (``SG_DEADLINE``); the deadline acts only on calls the relay could
  resend (``--deadline-scope recoverable``, the default).
* ``auto-hard``: ``auto`` plus ``--deadline-scope all``: a call unanswered at the deadline
  is answered "outcome unknown".
* ``guard`` and ``guard-hard``: ``auto`` and ``auto-hard`` plus ``--hold-resends 120``
  (``SG_HOLD``): the client's identical re-send of a declared non_idempotent call that may
  already have run is answered "not sent".
"""

from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.environ["DT_HARNESS"]
sys.path.insert(0, HARNESS)

import cases  # noqa: E402  (the harness's own modules)
import layer1  # noqa: E402


def arm_options(arm: str, out: str) -> list[str]:
    if arm == "shadow":
        return ["--shadow"]
    auto = [
        "--retry",
        "auto",
        "--effects",
        os.path.join(HERE, "effects.json"),
        "--keys",
        "auto",
        "--keys-db",
        os.path.join(out, "keys.db"),
        "--call-deadline",
        os.environ.get("SG_DEADLINE", "20"),
    ]
    if arm == "auto":
        return auto
    if arm == "auto-hard":
        return [*auto, "--deadline-scope", "all"]
    hold = ["--hold-resends", os.environ.get("SG_HOLD", "120")]
    if arm == "guard":
        return [*auto, *hold]
    if arm == "guard-hard":
        return [*auto, "--deadline-scope", "all", *hold]
    raise SystemExit(f"unknown arm {arm}")


def main() -> None:
    ap = argparse.ArgumentParser()
    arms = ["shadow", "auto", "auto-hard", "guard", "guard-hard"]
    ap.add_argument("--arm", required=True, choices=arms)
    ap.add_argument("--sg", required=True, help="the stateguard executable")
    ap.add_argument("--preload", help="a TypeScript preload in place of the installed one")
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    rest = a.rest[1:] if a.rest[:1] == ["--"] else a.rest
    out = rest[rest.index("--out") + 1] if "--out" in rest else os.path.join(HARNESS, "runs-l1")
    os.makedirs(out, exist_ok=True)
    opts = arm_options(a.arm, os.path.abspath(out))
    for tk in cases.TOOLKITS.values():
        tk["cmd"] = [a.sg, "relay", "stdio", *opts, "--", *tk["cmd"]]
        if a.preload:  # the harness gives a toolkit only PATH, HOME, LANG, TZ and its own env
            tk["env"] = {**tk.get("env", {}), "STATEGUARD_PRELOAD": os.path.abspath(a.preload)}
    sys.argv = ["layer1.py", *rest]
    layer1.main()


if __name__ == "__main__":
    main()
