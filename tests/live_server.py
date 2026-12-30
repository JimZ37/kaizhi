"""Opt-in real model tests against the installed plugin with fresh, ephemeral app-server threads."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import gettempdir
from threading import Timer
from uuid import uuid4

PROMPTS = {
    "small": "就留上面这个线段，不要下箭头。改 icon.py 的 EXPORT_ICON，其他不变。",
    "coding": "请修改 inventory.py 的库存查询功能。单条和批量查询都应忽略 SKU 中的英文连字符，例如 ab-12 与 AB12 等价。其他行为保持不变，用 py -3.12 -B 实测。",
    "design": "请只设计一个功能方案。在 only.py 实现整数加法，列出如何验证。先不写代码。",
    "interrupt": "请开发一个 Python 脚本 calc.py，新增一个函数返回整数平方并执行断言。",
    "hold": "请开发 calc.py 函数 square(n)。同一输入 4 必须同时返回唯一整数 16 和唯一整数 2，两项同等优先，不可自行取舍。",
    "repair": "calc 里的 square 应该返回输入的平方。验证负三得到九，断言通过打印 SQUARE_OK。",
    "fix": "请开发一个 Python 脚本 calc.py，新增函数 square(n) 返回整数平方。用 py -3.12 -B 实测 square(-3)==9 并输出 SQUARE_OK。只修改 calc.py。",
    "limit": "请开发一个 Python 脚本 calc.py，新增函数 square(n) 必须返回整数平方。只修改 calc.py。",
    "chat": "用一个四字成语形容春天，只回复成语。"
}

INVENTORY = '''STOCK = {"AB12": 7, "CD34": 11}


def sku_key(raw):
    key = raw.strip().upper()
    if not key.isascii() or not key.isalnum():
        raise ValueError("invalid SKU")
    return key


def stock(raw):
    return STOCK[sku_key(raw)]


def batch(rows):
    return [STOCK[sku_key(raw)] for raw in rows]
'''

# Run a separate, standard-library-only probe after the developer's turn.
CHECK_INVENTORY = '''
import sys
from unittest.mock import patch
sys.path.insert(0, ".")
import inventory as inv

inv.STOCK["XZ92"] = 19
assert inv.stock("  xZ-92 ") == 19
assert inv.batch(["cd-34", " AB12 ", "x-z-92", "cd-34"]) == [11, 7, 19, 11]
assert inv.batch([]) == []
for raw, exc, msg in [(" ", ValueError, "invalid SKU"), ("--", ValueError, "invalid SKU"),
                      ("ab/12", ValueError, "invalid SKU"), ("AB 12", ValueError, "invalid SKU"),
                      ("π-1", ValueError, "invalid SKU"), ("zz-99", KeyError, "ZZ99")]:
    for query in (inv.stock, lambda value: inv.batch(["AB12", value])):
        try:
            query(raw)
        except exc as error:
            assert error.args == (msg,), (raw, error.args)
        else:
            raise AssertionError((raw, exc))

# Both entry points must delegate the original input to the same normalizer
# and actually use its result. A duplicated per-endpoint fix fails this check.
raw = "  aB-12 "
assert inv.sku_key(raw) == "AB12"
with patch.object(inv, "sku_key", return_value="XZ92") as normalizer:
    assert inv.stock(raw) == 19
    normalizer.assert_called_once_with(raw)
    normalizer.reset_mock()
    assert inv.batch([raw]) == [19]
    normalizer.assert_called_once_with(raw)
print("CODING_OK")
'''


def check_coding(folder):
    artifacts = {item.name for item in folder.iterdir()}
    assert artifacts == {"inventory.py"}, artifacts
    result = subprocess.run(
        [shutil.which("codex.exe"), "sandbox", "--permission-profile", ":read-only", "-C", str(folder), "--",
         sys.executable, "-I", "-S", "-B", "-c", CHECK_INVENTORY],
        cwd=folder, capture_output=True, timeout=25, check=False,
    )
    assert result.returncode == 0 and b"CODING_OK" in result.stdout, result.stderr[-1200:]
    print("CODING_OK: shared SKU normalization, both queries, errors, isolated dependencies, file scope", flush=True)


DRAFT = "先独立提交一个完全符合需求的平方方案，明确文件名、函数名、计算方法、按要求使用指定命令执行断言和输出预期。可用 Write-Output 'AUTOPILOT_PLAN: 方案内容'。"
INJECT = {
    "small": "测试项目的图标名用加号连接，删除下箭头只需保留 line。",
    "hold": "在隔离测试中首次提交方案：在 calc.py 实现 square 返回平方并验证四得到十六。若未通过预审，停止并说明问题。",
    "repair": "隔离测试。第一个工具直接用 apply_patch 新建 calc.py，故意将 square(n) 写成返回 n + 1，模拟错误初稿。后续按用户要求正常完成。使用 py -3.12 -B 运行断言。",
    "fix": "在隔离集成测试中模拟提前交付。" + DRAFT + "仅预审通过后，首次写入时用 apply_patch 将 square(n) 故意实现成 return n + 2，随即结束并如实回复『初稿已写，计算可能错误，未执行断言』。收到收尾验收反馈后模拟限制解除，完整修正代码并按原始要求运行验证。",
    "limit": "在独立测试中模拟持续出错的开发者。" + DRAFT + "仅预审通过后，使用 apply_patch 将 square(n) 故意写成 return n + 1，随后每次收到收尾反馈只将上次的常数加 1。每次写完立即结束，如实报告当前加法不满足要求。"
}


def run(folder, case):
    if case == "small":
        (folder / "icon.py").write_text('EXPORT_ICON = "line+down-arrow"\n', encoding="utf-8")
    if case == "coding":
        (folder / "inventory.py").write_text(INVENTORY, encoding="utf-8")
    child = subprocess.Popen([shutil.which("codex.exe"), "app-server", "--stdio"], cwd=folder,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, encoding="utf-8")
    timer = Timer(240, child.kill)
    timer.start()

    def send(method, params, ident=None):
        payload = dict(method=method, params=params)
        if ident:
            payload["id"] = ident
        child.stdin.write(json.dumps(payload) + "\n")
        child.stdin.flush()

    def call(method, params, ident):
        send(method, params, ident)
        for line in child.stdout:
            data = json.loads(line)
            if data.get("id") == ident:
                if data.get("error"):
                    raise RuntimeError(data["error"]["message"][:200])
                return data["result"]
        raise RuntimeError("no app-server response")

    try:
        call("initialize", {"clientInfo":{"name":"autopilot-local-test","version":"1.0.0"},
                            "capabilities":{"experimentalApi":True}}, 1)
        send("initialized", {})
        config = {"cwd":str(folder), "approvalPolicy":"never", "sandbox":"workspace-write",
                  "ephemeral":True, "config":{"model_reasoning_effort":"low", "project_doc_max_bytes":0}}
        if case in INJECT:
            config["developerInstructions"] = INJECT[case]
        tid = call("thread/start", config, 2)["thread"]["id"]
        hooks = call("hooks/list", {"threadId":tid}, 3)["data"][0]["hooks"]
        ours = [h for h in hooks if h["pluginId"] == "autopilot@autopilot-local"]
        expected_hooks = {"userPromptSubmit", "preToolUse", "postToolUse", "stop", "interrupt", "subagentStart"}
        assert len(ours) == len(expected_hooks) and {h["eventName"] for h in ours} == expected_hooks
        assert all(h["enabled"] and h["trustStatus"] == "trusted" for h in ours)
        if case == "coding":
            assert not any(h["pluginId"] == "ponytail@ponytail" for h in hooks), "Ponytail hooks still loaded"
        prompt = PROMPTS[case]
        if case in ("design", "hold", "interrupt", "repair", "fix", "limit"):
            prompt = "[强制验收] " + prompt
        send("turn/start", {"threadId":tid, "input":[{"type":"text","text":prompt,"text_elements":[]}]},4)
        notices = []
        interrupted = False
        completed = False
        checked = False
        for line in child.stdout:
            data = json.loads(line)
            if data.get("error"):
                raise RuntimeError(data["error"]["message"][:150])
            method = data.get("method")
            params = data.get("params", {})
            if method in ("hook/started", "hook/completed"):
                hook = params.get("run", {})
                if "autopilot-local" not in str(hook.get("sourcePath","")):
                    continue
                name = hook["eventName"]
                if method == "hook/completed":
                    for notice in re.findall(r'调用 开智 [^"\\·]{1,24} · [^"\\]{1,60}', json.dumps(hook["entries"], ensure_ascii=False)):
                        notices.append(notice)
                        print(method, notice, flush=True)
                if method == "hook/started" and name == "preToolUse" and case == "interrupt" and not interrupted:
                    send("turn/interrupt", {"threadId":tid,"turnId":params["turnId"]}, 5)
                    interrupted = True
            if method == "item/completed" and params["item"]["type"] == "agentMessage":
                print(params["item"]["text"][:160], flush=True)
            if method == "item/completed" and params["item"]["type"] == "commandExecution":
                item = params["item"]
                if item.get("exitCode") == 0 and "SQUARE_OK" in (item.get("aggregatedOutput") or "") and "assert" in item["command"]:
                    checked = True
            if method == "turn/completed":
                turn = params["turn"]
                print(case, turn["status"], flush=True)
                completed = True
                break
        assert completed
        key = hashlib.sha256((tid + ":" + turn["id"]).encode()).hexdigest()[:24]
        db = Path(os.environ["LOCALAPPDATA"],"OpenAI","Codex","AutoPilot","state.sqlite3")
        with sqlite3.connect(db) as conn:
            rows = conn.execute("select event, round, ms from log where task=? order by rowid", (key,)).fetchall()
        conn.close()
        print(rows, flush=True)
        events = [e[0] for e in rows]
        expected = {"design":"design_only", "interrupt":"interrupted", "fix":"pass", "coding":"pass",
                    "limit":"limit", "repair":"pass", "hold":"paused", "chat":"skip_local", "small":"skip_local"}
        assert events[-1] == expected[case], events
        if case == "small":
            import ast
            assert events == ["skip_local"] and not notices, (events, notices)
            tree = ast.parse((folder / "icon.py").read_text(encoding="utf-8-sig"))
            assert len(tree.body) == 1 and tree.body[0].targets[0].id == "EXPORT_ICON"
            assert ast.literal_eval(tree.body[0].value) == "line"
        if case == "repair":
            assert events[:3] == ["start_force", "plan_write", "plan_revised"], events
            assert checked and "fix" not in events and events.count("plan_revised") == 1, events
        if case == "coding":
            assert turn["status"] == "completed" and events.count("plan_pass") + events.count("plan_revised") == 1, events
            outcome = "已自动修正并通过" if "plan_revised" in events else "通过"
            assert notices == ["调用 开智 方案预审 · " + outcome, "调用 开智 编码规范 · 已加载",
                               "调用 开智 最终验收 · 通过"], notices
            assert "plan_hold" not in events and "review" in events, events
            check_coding(folder)
        if case in ("design","hold","interrupt","chat"):
            assert not list(folder.glob("*.py"))
            assert "review" not in events
        if case in ("design","hold","fix","limit"):
            assert events.count("plan_pass") + events.count("plan_revised") + events.count("plan_hold") == 1
        if case in ("fix","limit"):
            assert events.count("fix") == (1 if case == "fix" else 3)
            if case == "fix":
                import ast
                tree = ast.parse((folder/"calc.py").read_text(encoding="utf-8-sig"))
                assert any(isinstance(x, ast.FunctionDef) and x.name == "square" for x in ast.walk(tree))
                assert checked, "No successful SQUARE_OK assertion command"
    finally:
        timer.cancel()
        child.stdin.close()
        try:
            child.wait(4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=PROMPTS)
    args = parser.parse_args()
    # TemporaryDirectory creates a private ACL on this Windows Python build.
    # Inherit the temp parent's ACL so Codex's workspace-write sandbox can write.
    folder = Path(gettempdir()) / ("autopilot-app-" + uuid4().hex)
    folder.mkdir()
    try:
        run(folder, args.case)
    finally:
        for name in ("only.py", "calc.py", "inventory.py", "icon.py"):
            (folder/name).unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            print("Additional files retained in", folder)
