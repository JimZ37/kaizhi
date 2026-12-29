"""Install from a persistent, reviewed checkout. Only use the Codex CLI and app-server."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

import inspect_install as check


def cli(*args):
    result = subprocess.run([check.CLI, "plugin", *args, "--json"], cwd=check.BASE,
                            stdout=subprocess.PIPE, timeout=90, check=True)
    return json.loads(result.stdout)


def install(reviewed):
    if os.name != "nt" or not check.CLI or not shutil.which("py"):
        raise SystemExit("Requires Windows, Codex CLI and the Python launcher.")
    subprocess.run(["py", "-3.12", "-I", "-B", "-c", "import sqlite3,tomllib"], check=True)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    config = home / "config.toml"
    market = check.PLUGIN.split("@")[1]
    if config.exists():
        entry = tomllib.loads(config.read_text(encoding="utf-8-sig")).get("marketplaces", {}).get(market)
        if entry and (entry.get("source_type") != "local" or not Path(entry["source"]).samefile(check.BASE)):
            raise SystemExit("Marketplace name already in use. Keep the existing checkout and inspect it first.")
    if any(p.is_symlink() or p.is_junction() for p in check.BASE.rglob("*") if ".git" not in p.parts):
        raise SystemExit("Use an ordinary checkout without linked files.")
    manifest = json.loads((check.BASE / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
    if manifest["name"] != market or len(manifest["plugins"]) != 1 or manifest["plugins"][0]["source"] != {"source":"local","path":"./plugin"}:
        raise RuntimeError("Unexpected plugin source")
    if cli("marketplace", "add", str(check.BASE))["marketplaceName"] != market:
        raise RuntimeError("Unexpected marketplace")
    installed = cli("add", check.PLUGIN)
    expected = home / "plugins" / "cache" / market / "autopilot" / installed["version"]
    if installed["pluginId"] != check.PLUGIN or not expected.samefile(installed["installedPath"]):
        raise RuntimeError("Unexpected plugin installation path")
    print("Installed Kaizhi", installed["version"])
    check.inspect(reviewed=reviewed, expected=expected)
    print("READY: all six hooks are enabled and trusted. Reopen the conversation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trust-reviewed-hooks", action="store_true",
                        help="Only after explicit permission and review of this checkout's six hooks")
    options = parser.parse_args()
    os.chdir(check.BASE)
    try:
        install(options.trust_reviewed_hooks)
    except SystemExit as exc:
        if exc.code == 2:
            print("PENDING: review Kaizhi in Codex Settings > Hooks, then run inspect_install.py.")
        raise
