"""One disposable browser action. No host files, credentials or network interface."""

import asyncio
import base64
import json
import os
import socket
import sys
from pathlib import Path


async def pump(reader, writer):
    try:
        while chunk := await reader.read(65536):
            writer.write(chunk)
            await writer.drain()
    finally:
        writer.close()


async def relay(reader, writer, name):
    try:
        upstream, output = await asyncio.open_unix_connection("/run/bridge/" + name)
        await asyncio.gather(pump(reader, output), pump(upstream, writer))
    except OSError:
        writer.close()


async def main():
    request = json.load(sys.stdin)
    expected = {"web", "model"} if request["action"] == "search" else {"web"}
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    if (not os.getuid() or int(status["CapEff"], 16) or not int(status["NoNewPrivs"])
            or {name for _, name in socket.if_nameindex()} != {"lo"}
            or not os.statvfs("/").f_flag & os.ST_RDONLY
            or set(os.listdir("/run/bridge")) != expected):
        raise RuntimeError("Unexpected worker isolation settings")
    Path(os.environ["HOME"]).mkdir(mode=0o700)
    Path("/tmp/.X11-unix").mkdir(mode=0o700)
    display = await asyncio.create_subprocess_exec(
        "Xvfb", ":97", "-screen", "0", "1440x990x24", "-nolisten", "tcp",
        stdout=sys.stderr,
    )
    servers = []
    try:
        servers.append(await asyncio.start_server(lambda r, w: relay(r, w, "web"), "127.0.0.1", 1080))
        if request["action"] == "search":
            servers.append(await asyncio.start_server(lambda r, w: relay(r, w, "model"), "127.0.0.1", 11435))
            from ground_crew.resource_search import search
            return await search(request["site"], request["feature"], request["query"])
        if request["action"] == "capture":
            from ground_crew.agent_runner.judges import capture
            page, image = await capture(request["url"])
            return dict(page=page, image=base64.b64encode(image).decode())
        raise ValueError("Invalid browser action")
    finally:
        for server in servers:
            server.close()
        display.terminate()
        await display.wait()


if __name__ == "__main__":
    output = sys.stdout
    sys.stdout = sys.stderr
    result = asyncio.run(main())
    print(json.dumps(result), file=output)
