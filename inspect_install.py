"""Inspect the local install through Codex's own app-server protocol."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

BASE = Path(__file__).resolve().parent
PLUGIN = "autopilot@autopilot-local"
CLI = shutil.which("codex.exe")


def rpc(method, params, rid):
    req = {"method": method, "params": params}
    if rid:
        req["id"] = rid
    p.stdin.write(json.dumps(req) + "\n")
    p.stdin.flush()
    if rid:
        for line in p.stdout:
            res = json.loads(line)
            if res.get("id") == rid:
                if "error" in res:
                    raise RuntimeError(res["error"]["message"])
                return res["result"]
        raise RuntimeError("app-server stopped")


def main(reviewed=False, expected=None):
    rpc("initialize", {"clientInfo": {"name": "autopilot-local-check", "version": "1.0.0"},
                       "capabilities": {"experimentalApi": True}}, 1)
    rpc("initialized", {}, None)
    info = rpc("hooks/list", {"cwds": [os.getcwd()]}, 2)["data"][0]
    hooks = [h for h in info["hooks"] if h["pluginId"] == PLUGIN]
    for e in info["errors"]:
        print(e["path"], e["message"][:130])
    for h in hooks:
        print(h["eventName"], h["trustStatus"], "enabled" if h["enabled"] else "disabled")
    events = {"userPromptSubmit", "preToolUse", "postToolUse", "stop", "interrupt", "subagentStart"}
    if len(hooks) != len(events) or {h["eventName"] for h in hooks} != events:
        raise RuntimeError("Unexpected AutoPilot hooks")
    installed = Path(hooks[0]["sourcePath"]).parent.parent
    def read(root):
        return {f.relative_to(root):f.read_bytes() for f in root.rglob("*") if f.is_file()}
    if read(BASE / "plugin") != read(installed):
        raise RuntimeError("Plugin payload differs from source")
    print("All installed plugin files match the local source.")
    if expected is not None and not installed.samefile(expected):
        raise RuntimeError("Different source loaded")
    if not all(h["enabled"] for h in hooks):
        raise RuntimeError("A hook is disabled. Check Codex Settings > Hooks.")
    if reviewed and any(h["trustStatus"] != "trusted" for h in hooks):
        if not all(h["key"].startswith(PLUGIN + ":hooks/hooks.json:") and not h["isManaged"]
                   and Path(h["sourcePath"]).samefile(installed / "hooks/hooks.json") for h in hooks):
            raise RuntimeError("Unexpected hook source")
        edits = {h["key"]: {"trusted_hash": h["currentHash"]} for h in hooks}
        rpc("config/value/write", {"keyPath":"hooks.state", "value":edits, "mergeStrategy":"upsert"}, 3)
        return True
    if not all(h["trustStatus"] == "trusted" and h["enabled"] for h in hooks):
        sys.exit(2)
    if expected is not None:
        return False
    db = Path(os.environ["LOCALAPPDATA"], "OpenAI", "Codex", "AutoPilot", "state.sqlite3")
    if db.is_file():
        conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
        try:
            print("最近 8 次任务（本机时间、匿名任务号、事件、追加轮次、模型耗时）")
            for row in conn.execute("""
                SELECT datetime(min(time),'unixepoch','localtime'), substr(task,1,6),
                       group_concat(event,' / '), max(round), sum(ms)
                FROM (SELECT * FROM log ORDER BY rowid)
                GROUP BY task ORDER BY max(time) DESC LIMIT 8
            """):
                print(*row, "ms")
        finally:
            conn.close()


def inspect(reviewed=False, expected=None):
    global p
    p = subprocess.Popen([CLI, "app-server", "--stdio"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
    try:
        changed = main(reviewed, expected)
    finally:
        p.stdin.close()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()
    if changed:
        inspect(expected=expected)


if __name__ == "__main__":
    inspect()
