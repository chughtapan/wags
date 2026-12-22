# Local AppWorld disclosure runner

Check out the Skills v2 branches of fast-agent and progressive-disclosure-wg beside WAGS. Run these commands here with Git LFS, an independently installed AppWorld dataset and configured fast-agent credentials. Supply MODEL and TASK_ID from your local setup.

```sh
UV_GIT_LFS=1 uv sync --locked --python 3.13
uv run --frozen appworld install
uv run --frozen pytest -q --confcutdir=. test_modes.py
uv run --frozen python smoke.py "$TASK_ID"
uv run --frozen python run.py "$MODEL" search "$TASK_ID" results/local
uv run --frozen python run.py "$MODEL" flat "$TASK_ID" results/local
WORKFLOW_PLAN="$PLAN_PATH" uv run --frozen python run.py "$MODEL" workflow "$TASK_ID" results/local
```

Programmatic calling is the default. Append `--mode direct` for direct calls. Use `skills` for per-app groups. Workflow mode reads a local plan with an always array and a groups mapping. Each group supplies tools, description and instructions. Keep every allowed API reachable. A tool can belong to multiple groups or remain directly visible.

Use a fresh relative output root for repeat runs. Histories, usage records, database snapshots and plans stay local. Review AppWorld changed-model checks against saved state before interpreting scores when model counters are empty.
