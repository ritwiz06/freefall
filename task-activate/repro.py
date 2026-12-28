"""A task the planner activates stays active after the run ends, with nothing
running it. Offline: scripted fake planner, Dry-run session, no real input.

    PYTHONPATH=src:tests .venv/bin/python repro.py
"""

import asyncio
import json

from freefall.providers.fake import FakeProvider
from test_server import ack, client, send


async def until_done(ws, title):
    """Ack commands and return the task.updated events until `title` is done."""
    seen = []
    while True:
        event = json.loads(await ws.recv())
        if event["type"] == "computer.commands":
            await ack(ws, event["data"]["cmds"][0])
        elif event["type"] == "task.updated":
            seen.append(event["data"])
            if event["data"]["title"] == title and event["data"]["state"] == "done":
                return seen


async def main():
    planner = FakeProvider(script='done "ok"\n')
    import freefall.server.session as session

    session.get_provider = lambda *_: planner
    async with client() as (ws, s):
        # 1. A run leaves a second task in the queue.
        planner.scripts = ['task add "file the receipts"\ndone "ok"\n']
        await send(ws, "input.text.append", text="note what is left")
        await until_done(ws, "note what is left")
        later = next(t for t in s.tasks.list() if t.title == "file the receipts")
        print("before:", later.title, "is", s.tasks.get(later.id).status)

        # 2. The user asks to switch to it; the planner writes `task activate ID`.
        planner.scripts = [f'task activate {later.id}\ndone "Switched to the receipts task"\n']
        await send(ws, "input.text.append", text="work on the receipts task instead")
        seen = await until_done(ws, "work on the receipts task instead")
        if s.job is not None:
            await asyncio.gather(s.job, return_exceptions=True)
        await asyncio.sleep(0.1)

        last = [d["state"] for d in seen if d["task_id"] == later.id][-1:]
        print("after the run ended:")
        print("  store:", s.tasks.get(later.id).status)
        print("  last task.updated the app got for it:", last)
        print("  MCP state:", s.describe_mcp(s.tasks.get(later.id))["state"])
        print("  a job is running:", s.job is not None and not s.job.done(), "| current task:", s.current)


asyncio.run(main())
