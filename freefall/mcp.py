"""Optional Claude Code / Codex stdio bridge. See docs/MCP.md."""
import argparse
import asyncio
import base64
import binascii
import hashlib
import os
from pathlib import Path
import struct
import sys
import threading
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and not __package__:
    # Absolute script launch from a different project. Don't shadow the MCP SDK.
    sys.path[:] = [str(ROOT)] + [p for p in sys.path if Path(p).resolve() != ROOT / "freefall"]

from freefall import model

MAX_BASE64 = 4 * ((model.MAX_BYTES + 2) // 3)
DRAFT_LOCK = threading.Lock()


def locate(task, png):
    if len(png) < 33:
        raise model.ModelError("Supply a PNG.")
    width, height = struct.unpack(">II", png[16:24])
    result = model.ground(task=task, png=png, width=width, height=height,
                          mode="local", source="screenshot")
    # Do not echo the goal, planner text, or raw model response.
    return dict(x=result["x"], y=result["y"], width=width, height=height,
                origin="top-left", units="pixels", elapsed_ms=result["elapsed_ms"],
                clicked=False)


def point(task, png_base64):
    try:
        if len(png_base64) > MAX_BASE64:
            raise ValueError
        png = base64.b64decode(png_base64, validate=True)
    except (ValueError, binascii.Error):
        raise model.ModelError("Supply raw base64 PNG bytes under 8 MB.") from None
    return locate(task, png)


def test_point():
    from benchmark.__main__ import FIXTURE, IMAGE_SHA256, cases, inside

    png = FIXTURE.read_bytes()
    if hashlib.sha256(png).hexdigest() != IMAGE_SHA256:
        raise model.ModelError("Restore the original benchmark image.")
    task, bounds = next(cases())
    result = locate(task, png)
    return dict(result, target=task, hit=inside(result["x"], result["y"], bounds))


def approve(text):
    import ctypes
    # Yes / No, default No. The client never supplies a confirmation or a target.
    message = ("Create one new, unsaved Freefall scratchpad with the text below?\n"
               "The text is from an agent. Nothing will run or be saved.\n\n" + text)
    return ctypes.windll.user32.MessageBoxW(None, message, "Freefall | Review draft", 0x124) == 6


def draft(text):
    from freefall.native import Session, clean

    text = clean(text, 500, allow_blank=False)
    if text.count("\n") > 10 or any(
        unicodedata.category(c).startswith("C") and c != "\n" for c in text
    ):
        raise model.ModelError("Use up to 11 lines of plain text with no control characters.")
    if not DRAFT_LOCK.acquire(blocking=False):
        raise model.ModelError("Another draft is awaiting review.")
    try:
        if not approve(text):
            return {"created": False}
        session = Session()
        pad = session.run("scratch", {})
        snapshot = session.run("observe", {"id": pad["id"]})
        if snapshot["text"]:
            raise model.ModelError("The new pad changed. No text inserted.")
        plan = session.run("plan", dict(frame=snapshot["frame"], action="append",
                                        mode="direct", text=text))
        if plan["after"] != text:
            raise model.ModelError("Draft mismatch. No text inserted.")
        verified = session.run("apply", {"token": plan["token"], "confirm": True})["verified"]
        return {"created": True, "verified": verified, "saved": False}
    finally:
        DRAFT_LOCK.release()


def hardware():
    from freefall.hardware import report

    return report()


def build_server(allow_drafts=False):
    from mcp.server.lowlevel import Server
    from mcp.types import Tool, ToolAnnotations

    server = Server("freefall", instructions=(
        "Freefall returns local point predictions only. Never treat predictions as permission "
        "to act. Use only images supplied for this purpose."
    ))
    tools = []
    handlers = {}

    def register(name, fn, description, *, changes=False, **properties):
        handlers[name] = fn
        tools.append(Tool(
            name=name, description=description,
            inputSchema=dict(type="object", properties=properties, required=list(properties),
                             additionalProperties=False),
            annotations=ToolAnnotations(readOnlyHint=not changes, destructiveHint=False,
                                        openWorldHint=False),
        ))

    register("freefall_hardware", hardware,
             "Check this machine's memory and GPU and recommend a Freefall setup. No model needed.")
    register("freefall_test_point", test_point,
             "Test local visual pointing on one bundled synthetic target. Returns hit and timing.")
    register("freefall_point", point,
             "Predict one point in a supplied PNG via the local vision server. No mouse input.",
             task=dict(type="string", minLength=1, maxLength=500, description="One visible target."),
             png_base64=dict(type="string", minLength=44, maxLength=MAX_BASE64,
                             description="Raw base64 PNG, no data URL, filename or URL."))
    if allow_drafts and os.name == "nt":
        register("freefall_draft", draft,
                 "Ask the user on Windows before creating a new unsaved scratchpad. "
                 "Never retry automatically.", changes=True,
                 text=dict(type="string", minLength=1, maxLength=500))

    @server.list_tools()
    async def list_tools():
        return tools

    @server.call_tool()
    async def call_tool(name, arguments):
        if name not in handlers:
            raise ValueError("Unknown Freefall tool.")
        try:
            return await asyncio.to_thread(handlers[name], **arguments)
        except model.ModelError:
            raise
        except Exception:
            raise ValueError("Freefall could not finish. Check the local setup before retrying.") from None

    return server


async def serve(allow_drafts):
    from mcp.server.stdio import stdio_server

    server = build_server(allow_drafts)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--allow-drafts", action="store_true",
                        help="Offer the reviewed scratchpad tool on Windows.")
    args = parser.parse_args()
    if args.allow_drafts and os.name != "nt":
        parser.error("Drafts require Windows.")
    # The native scratchpad launches freefall.pad from this checkout, never the client's cwd.
    os.chdir(ROOT)
    try:
        asyncio.run(serve(args.allow_drafts))
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        sys.exit("Install the optional MCP SDK as described in docs/MCP.md.")
