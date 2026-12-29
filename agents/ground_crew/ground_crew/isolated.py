"""One disposable Docker container per browser action, with narrow Unix socket relays."""

import asyncio
import base64
import ipaddress
import json
import os
import socket
import tempfile
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import h11
import httpx
from PIL import Image

from .resource_search import Candidates

IMAGE = "ground-crew-browser:local"
SEARCH_HOSTS = {"duckduckgo.com", "www.duckduckgo.com", "links.duckduckgo.com", "search.seznam.cz"}
MODEL = "qwen4-35b-a3b-local"


async def public_ipv4(host, port, search_only):
    if port not in (80, 443) or not host or "\0" in host:
        raise ValueError("Invalid web destination")
    if search_only and host.lower() not in SEARCH_HOSTS:
        raise ValueError("Outside search engines")
    records = await asyncio.get_running_loop().getaddrinfo(
        host, port, family=socket.AF_INET, type=socket.SOCK_STREAM,
    )
    ips = [ipaddress.IPv4Address(info[4][0]) for info in records]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("Non-public web destination")
    return str(ips[0])


async def copy_stream(source, dest):
    try:
        while chunk := await source.read(65536):
            dest.write(chunk)
            await dest.drain()
    finally:
        dest.close()


async def web_relay(reader, writer, search_only):
    """SOCKS5 CONNECT only. Resolve on the host and connect to the vetted numeric address."""
    remote = None
    try:
        async with asyncio.timeout(15):
            version, count = await reader.readexactly(2)
            if version != 5 or 0 not in await reader.readexactly(count):
                return
            writer.write(b"\x05\x00")
            if await reader.readexactly(3) != b"\x05\x01\x00":
                return
            kind = await reader.readexactly(1)
            if kind == b"\x03":
                size = (await reader.readexactly(1))[0]
                host = (await reader.readexactly(size)).decode("ascii")
            elif kind == b"\x01":
                host = socket.inet_ntoa(await reader.readexactly(4))
            else:
                return
            port = int.from_bytes(await reader.readexactly(2), "big")
            ip = await public_ipv4(host, port, search_only)
            upstream, remote = await asyncio.open_connection(ip, port, family=socket.AF_INET)
            writer.write(b"\x05\x00\x00\x01" + bytes(6))
        async with asyncio.timeout(120):
            await asyncio.gather(copy_stream(reader, remote), copy_stream(upstream, writer))
    except (OSError, EOFError, ValueError, TimeoutError):
        pass
    finally:
        if remote:
            remote.close()
        writer.close()


def model_payload(data):
    if data.get("model") != MODEL or not isinstance(data.get("messages"), list):
        raise ValueError("Unexpected model request")
    for message in data["messages"]:
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    continue
                if part.get("type") != "image_url" or not part["image_url"]["url"].startswith(
                    ("data:image/jpeg;base64,", "data:image/png;base64,")
                ):
                    raise ValueError("External media disabled")
        elif content is not None and not isinstance(content, str):
            raise ValueError("Unexpected message content")
    return {k: data[k] for k in (
        "model", "messages", "tools", "tool_choice", "stream", "stream_options", "temperature",
        "max_tokens", "max_completion_tokens", "response_format", "parallel_tool_calls", "top_p",
    ) if k in data}


async def model_relay(reader, writer):
    """Rebuild a single local inference request without passing through headers or URLs."""
    conn = h11.Connection(h11.SERVER)
    body = bytearray()
    try:
        async with asyncio.timeout(180):
            while True:
                event = conn.next_event()
                if event is h11.NEED_DATA:
                    conn.receive_data(await reader.read(65536))
                elif isinstance(event, h11.Request):
                    if event.method != b"POST" or event.target != b"/v1/chat/completions":
                        return
                elif isinstance(event, h11.Data):
                    body.extend(event.data)
                    if len(body) > 24 * 1024 * 1024:
                        return
                elif isinstance(event, h11.EndOfMessage):
                    break
                else:
                    return
            payload = model_payload(json.loads(body))
            async with httpx.AsyncClient(trust_env=False, timeout=160) as client:
                response = await client.post("http://127.0.0.1:11435/v1/chat/completions", json=payload)
            headers = [("Content-Type", response.headers.get("content-type", "application/json")),
                       ("Content-Length", str(len(response.content))), ("Connection", "close")]
            writer.write(conn.send(h11.Response(status_code=response.status_code, headers=headers)))
            writer.write(conn.send(h11.Data(data=response.content)))
            writer.write(conn.send(h11.EndOfMessage()))
            await writer.drain()
    except (OSError, ValueError, AttributeError, KeyError, TypeError, h11.ProtocolError, httpx.HTTPError):
        pass
    finally:
        writer.close()


async def exchange(proc, request, limit):
    proc.stdin.write(json.dumps(request).encode())
    await proc.stdin.drain()
    proc.stdin.close()
    output = bytearray()
    while chunk := await proc.stdout.read(65536):
        output.extend(chunk)
        if len(output) > limit:
            raise ValueError("Oversized worker response")
    await proc.wait()
    if proc.returncode:
        raise RuntimeError(f"Browser worker exited {proc.returncode}")
    return json.loads(output)


async def run(request):
    search_only = request["action"] == "search"
    name = "ground-crew-" + uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        servers = []
        tasks = set()

        def handler(func, limit):
            active = set()

            def start(reader, writer):
                if len(active) >= limit:
                    writer.close()
                    return
                task = asyncio.create_task(func(reader, writer))
                active.add(task)
                task.add_done_callback(active.discard)
                tasks.add(task)
                task.add_done_callback(tasks.discard)
            return start

        try:
            servers.append(await asyncio.start_unix_server(
                handler(lambda r, w: web_relay(r, w, search_only), 128), path=Path(tmp) / "web"))
            if search_only:
                servers.append(await asyncio.start_unix_server(handler(model_relay, 2), path=Path(tmp) / "model"))
            proc = await asyncio.create_subprocess_exec(
                "docker", "run", "--rm", "-i", "--init", "--pull=never", "--name", name,
                "--network=none", "--log-driver=none", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--user", f"{os.getuid()}:{os.getgid()}", "--read-only", "--pids-limit=384",
                "--memory=3g", "--cpus=3", "--shm-size=512m", "--tmpfs=/tmp:size=1g,mode=1777",
                "--mount", f"type=bind,src={tmp},dst=/run/bridge,readonly", IMAGE,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(420 if search_only else 90):
                    return await exchange(proc, request, 256 * 1024 if search_only else 12 * 1024**2)
            finally:
                if proc.returncode is None:
                    cleanup = await asyncio.create_subprocess_exec("docker", "rm", "-f", name,
                                                                   stdout=asyncio.subprocess.DEVNULL)
                    await cleanup.wait()
                    # Drain any buffered output so the subprocess transport can close.
                    while await proc.stdout.read(65536):
                        pass
                    await proc.wait()
        finally:
            for server in servers:
                server.close()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def capture(url):
    result = await run(dict(action="capture", url=url))
    page = result["page"]
    if page["url"] != url:
        raise ValueError("Unexpected capture")
    image = base64.b64decode(result["image"], validate=True)
    with Image.open(BytesIO(image), formats=["JPEG"]) as screenshot:
        if screenshot.size != (1200, 1800):
            raise ValueError("Unexpected screenshot dimensions")
    return page, image


async def search(site, feature, query):
    data = await run(dict(action="search", site=site, feature=feature, query=query))
    if type(data["steps"]) is not int or type(data["is_successful"]) is not bool:
        raise ValueError("Unexpected search result")
    if data["is_successful"]:
        data["structured_output"] = Candidates.model_validate(data["structured_output"]).model_dump()
    return dict(steps=data["steps"], is_successful=data["is_successful"],
                structured_output=data.get("structured_output") if data["is_successful"] else None)


async def preflight():
    if os.getuid() == 0:
        raise RuntimeError("Run isolated maintenance as a non-root user")
    proc = await asyncio.create_subprocess_exec("docker", "image", "inspect", IMAGE,
                                                stdout=asyncio.subprocess.DEVNULL)
    if await proc.wait():
        raise RuntimeError("Build the browser image first with worker/build")
