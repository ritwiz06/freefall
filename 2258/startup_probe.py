"""Probe a cold `freefall serve` with local speech on throwaway loopback ports.

From TCP readiness, open /v1/freefall-probe every 80 ms for 2.5 s and time
each WebSocket answer (the app gives this check one second). Creates no task
and captures no data.
"""
import sys,os,time,asyncio,socket,statistics,json
from pathlib import Path
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosedError

def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]
async def tryit(model):
    p=port()
    args=[sys.executable,'-m','freefall.cli','serve','--host','127.0.0.1','--port',str(p),'--app-provider','fake:demo','--stt',model]
    env={k:v for k,v in os.environ.items() if not k.endswith('_API_KEY') and k not in ('FREEFALL_OWNER_TOKEN','FREEFALL_EXIT_WITH_APP')}
    env['HF_HUB_OFFLINE']='1'
    start=time.monotonic()
    child=await asyncio.create_subprocess_exec(*args,env=env,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
    try:
        for _ in range(240):
            if child.returncode is not None:
                output=(await child.stdout.read()).decode()
                raise RuntimeError(output[-160:])
            try:
                reader,writer=await asyncio.open_connection('127.0.0.1',p)
                writer.close();await writer.wait_closed()
                break
            except OSError:await asyncio.sleep(.04)
        ready=time.monotonic()
        lat=[]
        while time.monotonic()-ready<2.5:
            t=time.monotonic()
            try:
                async with connect(f'ws://127.0.0.1:{p}/v1/freefall-probe',open_timeout=6,proxy=None) as ws:
                    await ws.recv()
            except ConnectionClosedError as error:
                assert error.rcvd is not None and error.rcvd.code==1008 and error.rcvd.reason=='expected /v1/session'
            except TimeoutError:
                pass  # no handshake within 6 s: recorded as the full wait
            lat.append(round(time.monotonic()-t,4))
            await asyncio.sleep(.08)
        return dict(model=model,bind=round(ready-start,3),first=lat[0],maximum=max(lat),median=statistics.median(lat),above1=sum(v>1 for v in lat),count=len(lat))
    finally:
        if child.returncode is None:child.terminate()
        try:await asyncio.wait_for(child.wait(),4)
        except TimeoutError:child.kill();await child.wait()

async def main():
    # usage: startup_probe.py RUNS MODEL TREE_SRC...   alternates trees each run
    runs, model, trees = int(sys.argv[1]), sys.argv[2], sys.argv[3:]
    for j in range(runs):
        for tree in trees:
            os.environ["PYTHONPATH"] = tree
            row = await tryit(model)
            row["tree"] = tree.split("/")[-2]
            print(json.dumps(row), flush=True)
asyncio.run(main())
