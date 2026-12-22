"""One fresh process per AppWorld task, model and disclosure condition."""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import yaml
from appworld.task import Task
from fast_agent import FastAgent
from fast_agent.llm.request_params import RequestParams
from fast_agent.ptc.search import _document, rank
from fast_agent.ptc.stubs import build_functions
from modes import DEFAULT_MODE, MODES, add_mode
from smoke import SERVER


def add_workflow_config(cfg, folder):
    plan = folder / "plan.json"
    plan.write_bytes(Path(os.environ["WORKFLOW_PLAN"]).read_bytes())
    cfg["mcp"]["servers"]["appworld"]["env"]["WORKFLOW_PLAN"] = str(plan.resolve())


async def episode(model, mode, arm, task_id, folder):
    task = Task.load(task_id=task_id, load_ground_truth=False)
    exp = folder.as_posix()
    ptc = mode == "ptc"
    direct_search = arm == "search" and not ptc
    trace = folder / "calls.jsonl"
    cfg = {
        "ptc": {
            "enabled": ptc,
            "search": arm == "search",
            "function_names": "canonical",
            "direct_tools": ["appworld__supervisor__*"] if ptc else [],
        },
        "mcp": {
            "servers": {
                "appworld": {
                    "transport": "stdio",
                    "command": sys.executable,
                    "args": [str(SERVER), task_id, "--experiment-name", exp],
                    "protocol_mode": "modern",
                    "skills_v2": arm in {"skills", "workflow"},
                    "definition_cache": False,
                    "env": {
                        "ALLOWED_APIS": "",
                        "APPWORLD_DISCLOSURE": arm,
                        "APPWORLD_TRACE": str(trace.resolve()),
                        "PYTHONWARNINGS": "ignore",
                    },
                }
            }
        },
        "logger": {
            "type": "console",
            "level": "error",
            "show_chat": False,
            "show_tools": False,
            "progress_display": False,
        },
    }
    if arm == "workflow":
        add_workflow_config(cfg, folder)
    config = folder / "config.yaml"
    config.write_text(yaml.safe_dump(cfg))
    app = FastAgent("AppWorld", config_path=str(config.resolve()), parse_cli_args=False, quiet=True, no_home=True)
    from appworld.common.text import render_template

    instruction = render_template(
        (SERVER.parent / "system_instruction.txt")
        .read_text()
        .split("Next, I will show")[0]
        .replace("{app_descriptions}", "{{ app_descriptions }}"),
        main_user=task.supervisor,
        app_descriptions=yaml.safe_dump(task.app_descriptions),
    )
    if arm == "skills":
        instruction += " Load the relevant app via read_mcp_skill to make its functions available on your next step."
    if arm == "workflow":
        instruction += (
            " Load relevant workflows via read_mcp_skill to make their functions available on your next step."
        )
    if arm == "search":
        instruction += " Use search_tools to discover relevant app functions."
    if ptc:
        instruction += " Use exec_sandbox for application functions. {{ptcInstructions}}"
    searches = []
    docs = []

    async def search_tools(query: str) -> list[str]:
        """Find individual tools by keywords. Up to five matches become callable on your next step."""
        names = [m.document.function.tool_name for m in rank(docs, query)[:5]]
        searches.append(names)
        agent.config.tools["appworld"].extend(n.removeprefix("appworld__") for n in names)
        return names

    @app.agent(
        name="worker",
        servers=["appworld"],
        model="codexresponses." + model + "?reasoning=medium",
        instruction=instruction,
        tools={"appworld": ["supervisor__*"]} if direct_search else None,
        function_tools=[search_tools] if direct_search else None,
        request_params=RequestParams(max_iterations=50),
    )
    async def run():
        nonlocal agent
        async with app.run() as client:
            agent = client._agent("worker")
            if direct_search:
                tools = (await agent._aggregator.list_tools()).tools
                table = {t.name: t for t in tools if not t.name.startswith("appworld__supervisor__")}
                docs.extend(
                    _document(f, table[f.tool_name], "appworld") for f in build_functions(list(table.values())).values()
                )
            initial = await agent.list_tools()
            print("INITIAL", len(initial.tools), [t.name for t in initial.tools[:9]], flush=True)
            start = time.monotonic()
            answer = await client.send(task.instruction)
            elapsed = time.monotonic() - start
            usage = agent.usage_accumulator
            if not usage or not usage.turns:
                raise RuntimeError("No provider usage: " + str(answer)[:220])
            history = [m.model_dump(mode="json", exclude_none=True) for m in agent.message_history]
            (folder / "history.json").write_text(json.dumps(history))
            calls = [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
            (folder / "attempts.json").write_text(json.dumps([turn.model_dump(mode="json") for turn in usage.turns]))
            costs = [t.cost_usd for t in usage.turns]
            return {
                "seconds": elapsed,
                "usage": usage.summary.model_dump(mode="json"),
                "cost": sum(costs) if None not in costs else None,
                "initial": len(initial.tools),
                "final": len((await agent.list_tools()).tools),
                "searches": len(searches),
                "active": len(agent._aggregator.mcp_skills.active_mcp_skills()),
                "api_calls": len(calls),
                "errors": sum(c["error"] for c in calls),
            }

    agent = None
    return await run()


def main(model, mode, arm, task_id, root):
    folder = Path(root) / model / mode / arm / task_id
    folder.mkdir(parents=True, exist_ok=False)
    metrics = asyncio.run(episode(model, mode, arm, task_id, folder))
    (folder / "usage.json").write_text(json.dumps(metrics, indent=2))
    from score import score

    db = Path("experiments/outputs") / folder / "tasks" / task_id / "dbs"
    metrics["success"] = db.exists() and score(task_id, folder)
    (folder / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(metrics)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("legacy_mode", nargs="?", choices=MODES, help="Optional positional mode for existing scripts")
    parser.add_argument("arm", choices=["flat", "skills", "workflow", "search"])
    parser.add_argument("task")
    parser.add_argument("root")
    add_mode(parser)
    parser.set_defaults(mode=None)
    args = parser.parse_args(argv)
    if args.legacy_mode and args.mode:
        parser.error("Specify the calling mode only once")
    args.mode = args.mode or args.legacy_mode or DEFAULT_MODE
    return args


if __name__ == "__main__":
    args = parse_args()
    main(args.model, args.mode, args.arm, args.task, args.root)
