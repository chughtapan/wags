"""Exercise fast-agent's real aggregation, skill verification and dispatch over stdio."""

import asyncio
import sys
from pathlib import Path

from fast_agent.config import MCPServerSettings, MCPSettings, Settings
from fast_agent.context import Context
from fast_agent.mcp.mcp_aggregator import MCPAggregator
from fast_agent.mcp_server_registry import ServerRegistry

SERVER = Path(__file__).resolve().parent.parent / "tests/benchmarks/appworld/mcp_server.py"


async def smoke(task_id: str):
    server = MCPServerSettings(
        name="appworld",
        transport="stdio",
        command=sys.executable,
        args=[str(SERVER), task_id],
        protocol_mode="modern",
        skills_v2=True,
        env={"APPWORLD_DISCLOSURE": "skills", "PYTHONWARNINGS": "ignore", "ALLOWED_APIS": ""},
    )
    config = Settings(mcp=MCPSettings(servers={"appworld": server}))
    context = Context(config=config, server_registry=ServerRegistry(config=config))
    async with MCPAggregator(server_names=["appworld"], connection_persistence=True, context=context) as a:
        base = (await a.list_tools()).tools
        print("top level", len(base))
        assert len(base) == 6
        [registry] = await a.list_mcp_skill_registries()
        assert len(registry.skills) == 10
        for skill in registry.skills:
            await a.mcp_skills.read_skill_or_file("appworld", uri=skill.uri)
        full = (await a.list_tools()).tools
        print("all", len(full))
        assert len(full) == len({t.name for t in full}) == 473
        result = await a.call_tool("appworld__api_docs__show_app_descriptions", {})
        assert not result.is_error, result.content
        a.mcp_skills.clear_active_windows()
        assert (await a.list_tools()).tools == base
        print("dispatch and reset passed")


if __name__ == "__main__":
    asyncio.run(smoke(sys.argv[1]))
