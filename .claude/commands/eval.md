---
description: Run the behavior eval and compare with the last baseline
argument-hint: "[split=dev] [runs=3] [extra run_eval.py flags]"
---
Arguments given: "$ARGUMENTS" (split, then runs, then any extra run_eval.py flags; defaults: split dev, runs 3).

Run the eval: `uv run python eval/run_eval.py --split <split> --runs <runs> --baseline eval/out/baseline.json <extra>`
(leave out `--baseline` if that file does not exist).

Then report, short:
1. The summary block (pass rates per stage, consistency, latency) and the delta against the baseline.
2. Every regressed or failing turn: case id, turn, the failing checks, and the cause read from its trace
   (plan, search candidates, selection, verify). Group turns with the same cause.
3. A proposal for the next single change, with the metric it should move. Do not change anything yet.

Never set a new baseline yourself; ask me first (copy results.json to eval/out/baseline.json only after my yes).
