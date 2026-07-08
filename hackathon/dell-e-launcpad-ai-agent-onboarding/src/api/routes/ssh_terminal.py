"""WebSocket-based SSH terminal proxy.

Provides a ``/ws/ssh`` WebSocket endpoint that:
1. Accepts connection params (host, username, password) via the first
   text message.
2. Opens a paramiko SSH channel to the target VM.
3. Relays stdin/stdout between the WebSocket and the SSH PTY in
   real-time.

The frontend connects with xterm.js → WebSocket → this proxy → SSH.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Any

import paramiko
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ssh-terminal"])

# Reasonable limits
_SSH_CONNECT_TIMEOUT = 15  # seconds
_READ_BUF_SIZE = 4096


@router.websocket("/ws/ssh")
async def ssh_terminal(ws: WebSocket):
    """WebSocket SSH terminal proxy.

    Protocol:
      1. Client sends a JSON text message with ``host``, ``username``,
         ``password``, and optionally ``port`` (default 22).
      2. Server responds with ``{"type": "connected"}`` on success or
         ``{"type": "error", "message": "..."}`` on failure.
      3. After connection:
         - Client sends **text** frames with terminal input (keystrokes).
         - Server sends **text** frames with terminal output.
         - Client can send JSON ``{"type": "resize", "cols": N, "rows": N}``
           to resize the PTY.
      4. Connection is closed when either side disconnects.
    """
    await ws.accept()

    # --- Step 1: receive connection params --------------------------------
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=30)
        params: dict[str, Any] = json.loads(raw)
    except (asyncio.TimeoutError, json.JSONDecodeError, WebSocketDisconnect) as exc:
        await _send_error(ws, f"Expected JSON connection params: {exc}")
        return

    host = params.get("host", "").strip()
    username = params.get("username", "root").strip()
    password = params.get("password", "").strip()
    port = int(params.get("port", 22))
    cols = int(params.get("cols", 80))
    rows = int(params.get("rows", 24))

    if not host:
        await _send_error(ws, "Missing 'host' parameter")
        return

    # --- Step 2: establish SSH connection ----------------------------------
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        # Run the blocking SSH connect in a thread so we don't block the
        # event loop.
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: ssh.connect(
                hostname=host,
                port=port,
                username=username,
                password=password,
                timeout=_SSH_CONNECT_TIMEOUT,
                look_for_keys=False,
                allow_agent=False,
            ),
        )
    except Exception as exc:
        logger.warning("SSH connect to %s@%s:%d failed: %s", username, host, port, exc)
        await _send_error(ws, f"SSH connection failed: {exc}")
        return

    # Open an interactive PTY channel
    try:
        transport = ssh.get_transport()
        if transport is None:
            await _send_error(ws, "SSH transport not available")
            return
        channel = transport.open_session()
        channel.get_pty(term="xterm-256color", width=cols, height=rows)
        channel.invoke_shell()
    except Exception as exc:
        logger.warning("SSH shell on %s failed: %s", host, exc)
        ssh.close()
        await _send_error(ws, f"Failed to open SSH shell: {exc}")
        return

    await ws.send_text(json.dumps({"type": "connected"}))
    logger.info("SSH terminal opened: %s@%s:%d", username, host, port)

    # --- Step 3: bidirectional relay --------------------------------------
    # We use a background thread to read from the SSH channel (blocking I/O)
    # and push data into an asyncio queue consumed by the WebSocket sender.

    ssh_output_queue: asyncio.Queue[bytes | None] = asyncio.Queue()
    stop_event = threading.Event()

    def _ssh_reader():
        """Blocking reader thread: SSH channel → queue."""
        try:
            while not stop_event.is_set():
                if channel.recv_ready():
                    data = channel.recv(_READ_BUF_SIZE)
                    if not data:
                        break
                    ssh_output_queue.put_nowait(data)
                elif channel.exit_status_ready():
                    break
                else:
                    stop_event.wait(0.02)
        except Exception:
            pass
        finally:
            ssh_output_queue.put_nowait(None)  # sentinel

    reader_thread = threading.Thread(target=_ssh_reader, daemon=True)
    reader_thread.start()

    async def _ws_to_ssh():
        """Forward WebSocket input → SSH channel."""
        try:
            while True:
                msg = await ws.receive_text()
                # Check for JSON control messages
                if msg.startswith("{"):
                    try:
                        ctrl = json.loads(msg)
                        if ctrl.get("type") == "resize":
                            channel.resize_pty(
                                width=int(ctrl.get("cols", 80)),
                                height=int(ctrl.get("rows", 24)),
                            )
                            continue
                    except (json.JSONDecodeError, ValueError):
                        pass  # not a control message, send as input
                channel.sendall(msg.encode("utf-8"))
        except (WebSocketDisconnect, Exception):
            pass

    async def _ssh_to_ws():
        """Forward SSH output → WebSocket."""
        try:
            while True:
                data = await ssh_output_queue.get()
                if data is None:
                    # Channel closed
                    break
                await ws.send_text(data.decode("utf-8", errors="replace"))
        except (WebSocketDisconnect, Exception):
            pass

    try:
        # Run both directions concurrently; when one finishes, cancel the other.
        done, pending = await asyncio.wait(
            [
                asyncio.create_task(_ws_to_ssh()),
                asyncio.create_task(_ssh_to_ws()),
            ],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    finally:
        stop_event.set()
        channel.close()
        ssh.close()
        reader_thread.join(timeout=2)
        try:
            await ws.close()
        except Exception:
            pass
        logger.info("SSH terminal closed: %s@%s:%d", username, host, port)


async def _send_error(ws: WebSocket, message: str):
    """Send an error message and close the WebSocket."""
    try:
        await ws.send_text(json.dumps({"type": "error", "message": message}))
        await ws.close()
    except Exception:
        pass
