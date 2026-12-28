"""Talk to a locally installed agent CLI over ACP.

BuggyBot never logs in, stores or sees credentials.
"""
from __future__ import annotations

import asyncio
import base64
import mimetypes
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from acp import PROTOCOL_VERSION, RequestError, spawn_agent_process
from acp.schema import (AudioContentBlock, ClientCapabilities, DeniedOutcome, ImageContentBlock, Implementation, RequestPermissionResponse,
                        SystemPrompt, TextContentBlock)


class LLMError(Exception):
    pass


AGENTS: dict[str, dict] = {
    # session_kw: the adapter otherwise loads the user's CLAUDE.md, MCP servers, hooks and allow-rules
    "claude": dict(name="Claude", cmd=["claude-agent-acp"], cli="claude",
                   reads=True,  # opens the pictures it needs itself; Read outside its own folder needs permission, which we refuse
                   session_kw={"claudeCode": {"options": {"tools": ["Read"], "settingSources": [], "strictMcpConfig": True}}},
                   hint="install Claude Code, then run: npm i -g @agentclientprotocol/claude-agent-acp"),
    "agy": dict(name="Antigravity", cmd=["agy", "acp"], cli="agy", session_kw={}, hint="install Google Antigravity (agy)"),
}


def model_options(config_options) -> list[tuple[str, str, str]]:
    """(config_id, value, name) for every choice of the `category: "model"` option."""
    out = []
    for o in config_options or []:
        if getattr(o, "category", None) != "model":
            continue
        for c in getattr(o, "options", None) or []:
            for v in getattr(c, "options", None) or [c]:  # tolerate grouped choices
                out.append((o.id, v.value, v.name))
    return out


_ENV_KEEP = ("LANG", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "REQUESTS_CA_BUNDLE",
             "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY")
_ENV_PREFIX = ("XDG_", "LC_")


def agent_env(spec: dict) -> dict[str, str]:
    """Extras on top of acp's default_environment (HOME, PATH, ...). Never API keys (would switch billing)."""
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_KEEP or k.upper().startswith(_ENV_PREFIX)}
    if spec["cli"] == "claude":
        env["CLAUDE_CODE_EXECUTABLE"] = shutil.which("claude") or "claude"
    return env


class _Client:
    def __init__(self):
        self.text: list[str] = []

    async def session_update(self, session_id, update, **kw):
        if getattr(update, "session_update", None) == "tool_call":
            self.text.clear()  # what it said before looking at something is not the answer
        elif getattr(update, "session_update", None) == "agent_message_chunk" \
                and getattr(update.content, "type", None) == "text":
            self.text.append(update.content.text)

    async def request_permission(self, session_id, tool_call, options, **kw):
        return RequestPermissionResponse(outcome=DeniedOutcome())  # text-only: deny everything

    def __getattr__(self, name):  # fs/terminal are not advertised
        raise AttributeError(name)


@asynccontextmanager
async def _session(spec: dict, system: str | None = None):
    """Spawn the agent and open a session. Yields (conn, session, client, system_prompt_ok, prompt_capabilities, folder)."""
    cmd = spec["cmd"]
    exe = shutil.which(cmd[0])
    if not exe:
        raise LLMError(f"{spec['name']} is not installed. To use it, {spec['hint']}.")
    client, tail, drain = _Client(), bytearray(), None

    async def drain_stderr(stream):  # keep the pipe empty; remember the last 4 KB
        while chunk := await stream.read(4096):
            tail.extend(chunk)
            del tail[:-4096]

    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:  # empty: no project files
            async with spawn_agent_process(client, exe, *cmd[1:], env=agent_env(spec), cwd=cwd,
                                           transport_kwargs={"limit": 50 * 2**20}) as (conn, proc):
                drain = asyncio.create_task(drain_stderr(proc.stderr))
                init = await conn.initialize(protocol_version=PROTOCOL_VERSION,
                                             client_capabilities=ClientCapabilities(),
                                             client_info=Implementation(name="buggybot", version="0"))
                caps = init.agent_capabilities
                sp = bool(getattr(getattr(caps, "session_capabilities", None), "system_prompt", None))
                takes = getattr(caps, "prompt_capabilities", None)
                kw = {"system_prompt": SystemPrompt(mode="append", content=[TextContentBlock(text=system)])} \
                    if sp and system else {}
                try:
                    sess = await conn.new_session(cwd=cwd, mcp_servers=[], **kw, **spec["session_kw"])
                except RequestError as e:
                    if e.code == -32000:
                        raise LLMError(f"{spec['name']} is signed out. Run `{spec['cli']}` in a terminal and sign in.") from e
                    raise
                yield conn, sess, client, sp, takes, Path(cwd)
    except LLMError:
        raise
    except Exception as e:
        # the first line may be cut off; "[session/" lines are the adapter's normal start-up log
        lines = tail.decode(errors="replace").strip().splitlines()[1 if len(tail) == 4096 else 0:]
        err = "\n".join(x for x in lines if not x.startswith("[session/"))
        why = "the connection broke off" if isinstance(e, ConnectionError) else str(e) or type(e).__name__
        raise LLMError(f"{spec['name']} failed: {why}" + (f"\n{err[-500:]}" if err else "")) from e
    finally:
        if drain:
            drain.cancel()


def _image(path: Path) -> ImageContentBlock:
    return ImageContentBlock(data=base64.b64encode(path.read_bytes()).decode(),
                             mime_type=mimetypes.guess_type(path.name)[0] or "image/png")


async def _complete(agent: str, model: str, system: str, parts: list[str | Path], timeout: float) -> str:
    spec = AGENTS[agent]
    try:
        async with asyncio.timeout(timeout):
            async with _session(spec, system) as (conn, sess, client, sp, takes, folder):
                if model:
                    for cid, value, _ in model_options(sess.config_options):
                        if value == model:
                            await conn.set_config_option(config_id=cid, session_id=sess.session_id, value=value)
                            break
                    else:
                        raise LLMError(f"{spec['name']} no longer offers the model {model!r}. Pick another in Settings.")
                blocks = [] if sp else [TextContentBlock(text=system)]
                for p in parts:
                    if isinstance(p, str):
                        blocks.append(TextContentBlock(text=p))
                    elif p.suffix == ".mp3":
                        if not getattr(takes, "audio", None):  # never let it guess what was said
                            raise LLMError(f"This version of {spec['name']} does not accept sound. Update it and try again.")
                        blocks.append(AudioContentBlock(type="audio", data=base64.b64encode(p.read_bytes()).decode(), mime_type="audio/mpeg"))
                    elif spec.get("reads"):
                        shutil.copy(p, folder / p.name)
                        blocks.append(TextContentBlock(text=f"Picture file: {folder / p.name}"))
                    elif getattr(takes, "image", None):
                        blocks.append(_image(p))
                if spec.get("reads") and any(isinstance(p, Path) for p in parts):
                    blocks.append(TextContentBlock(text="Before you answer, open the picture files that help with names, unclear words or what is "
                                                        "wrong, with the Read tool. Skip those you do not need."))
                resp = await conn.prompt(session_id=sess.session_id, prompt=blocks)
                if resp.stop_reason != "end_turn":
                    raise LLMError(f"{spec['name']} stopped early ({resp.stop_reason})")
                return "".join(client.text)
    except TimeoutError as e:
        raise LLMError(f"{spec['name']} did not answer within {timeout / 60:.0f} minutes") from e


def complete(agent: str, model: str, system: str, parts: list[str | Path], timeout: float = 600) -> str:
    """One stateless request. `parts` mixes text with paths of pictures and MP3s. File names must differ."""
    return asyncio.run(_complete(agent, model, system, parts, timeout))


async def _probe(agent: str) -> list[dict]:
    try:
        async with asyncio.timeout(40):
            async with _session(AGENTS[agent]) as (_, sess, *_rest):
                return [{"id": v, "name": n} for _, v, n in model_options(sess.config_options)]
    except TimeoutError as e:
        raise LLMError(f"{AGENTS[agent]['name']} did not answer") from e


def models(agent: str) -> list[dict]:
    """Models the signed-in agent offers. Raises LLMError with a readable reason."""
    return asyncio.run(_probe(agent))
