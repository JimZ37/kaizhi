"""Replay planning hooks with isolated state and no real model calls."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin" / "scripts"))
import autopilot
import reviewer


TASK = "请新增库存导出功能，确保页面与导出顺序一致"
PLAN = [{"step": "核对库存查询字段", "status": "in_progress"},
        {"step": "增加导出按钮", "status": "pending"}]
PATCH = "*** Begin Patch\n*** Add File: export.py\n+def export(rows): return rows\n*** End Patch"
PASS = {"verdict": "pass", "reason": "已覆盖", "actions": []}
FIX = {"verdict": "fix", "reason": "缺少导出验证", "actions": ["核对导出文件与库存查询的行数。"]}
APPROVED = dict(PASS, plan="按筛选条件导出库存，并验证导出内容。")
IMPROVED = dict(APPROVED, actions=["核对导出文件与库存查询的行数。"])
HOLD = {"verdict": "hold", "reason": "导出范围尚未确定", "actions": ["确认导出范围。"],
        "plan": "确定库存数据范围后再导出。"}


class PlanTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.review = Mock(return_value=PASS)
        self.planner = Mock(return_value=IMPROVED)
        self.enterContext(patch.dict(os.environ, CODEX_AUTOPILOT_REVIEW=""))

    def emit(self, name, turn="t1", **fields):
        event = dict(session_id="s1", turn_id=turn, cwd=str(self.folder),
                     hook_event_name=name, transcript_path=None, **fields)
        return autopilot.handle(event, folder=self.folder, reviewer=self.review, planner=self.planner)

    def plan(self, turn="t1"):
        return self.emit("PreToolUse", turn, tool_name="update_plan", tool_input={"plan": PLAN})

    def write(self, turn="t1"):
        return self.emit("PreToolUse", turn, tool_name="apply_patch", tool_input={"command": PATCH})

    def assert_held_until_stop(self):
        # A rejected patch must not become writable by retrying it or switching tools.
        self.plan()
        for name, data in (("apply_patch", {"command": PATCH}),
                           ("Bash", {"command": "Set-Content -Path export.py -Value 1"}),
                           ("Write", {"file_path": "export.py", "content": "pass"})):
            with self.subTest(tool=name):
                result = self.emit("PreToolUse", tool_name=name, tool_input=data)
                output = result["hookSpecificOutput"]
                self.assertEqual(output["permissionDecision"], "deny")
                self.assertTrue(output["permissionDecisionReason"])
        self.review.return_value = FIX
        result = self.emit("Stop", stop_hook_active=False, last_assistant_message="已暂停开发。")
        self.assertNotEqual(result.get("decision"), "block")
        self.planner.assert_called_once()
        self.review.assert_not_called()

    def test_plan_feedback_precedes_first_edit_and_is_sent_once(self):
        start = self.emit("UserPromptSubmit", prompt=TASK)
        self.assertTrue(start["hookSpecificOutput"]["additionalContext"])
        self.emit("PreToolUse", tool_name="Bash", tool_input={"command": "Get-Content inventory.py"})
        self.planner.assert_not_called()
        output = self.plan()["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertIn(IMPROVED["actions"][0], output["additionalContext"])
        self.assertNotEqual(output.get("permissionDecision"), "deny")
        self.assertEqual(self.plan(), {})
        self.assertEqual(self.write(), {})
        self.planner.assert_called_once()
        self.review.assert_not_called()

    def test_revised_first_patch_is_replaced_and_final_review_sees_new_plan(self):
        self.emit("UserPromptSubmit", prompt="左右裁剪时实时显示原素材帧，快速往返拖动不能闪回。")
        plan = "复用预览时间映射补帧，丢弃过期请求，验证两端往返和松手后画面。"
        self.planner.return_value = reviewer._validate_plan(dict(APPROVED, verdict="revised", plan=plan))
        patch = {"command": "*** Begin Patch\n*** Update File: timeline.ts\n+const frame_token = 1\n*** End Patch"}
        first = self.emit("PreToolUse", tool_name="apply_patch", tool_input=patch)
        self.assertIn("省略内容", self.planner.call_args.args[0]["answer"])
        self.assertIn("已自动修正并通过", first["systemMessage"])
        self.assertEqual(first["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(plan, first["hookSpecificOutput"]["permissionDecisionReason"])
        new = {"command": "*** Begin Patch\n*** Update File: timeline.ts\n+refreshVisibleFrames()\n*** End Patch"}
        self.assertEqual(self.emit("PreToolUse", tool_name="apply_patch", tool_input=new), {})
        self.emit("PostToolUse", tool_name="apply_patch", tool_input=new)
        self.emit("Stop", last_assistant_message="已修复并核对左右裁剪")
        self.assertEqual(self.review.call_args.args[0]["approved_plan"], plan)
        self.planner.assert_called_once()

    def test_deferred_patch_can_resume_once_without_spending_a_fix(self):
        self.emit("UserPromptSubmit", prompt=TASK)
        self.planner.return_value = dict(APPROVED, verdict="revised")
        self.write()
        resume = self.emit("Stop", last_assistant_message="等待确认")
        self.assertEqual(resume["decision"], "block")
        self.assertIn(APPROVED["plan"], resume["reason"])
        self.review.assert_not_called()
        self.review.return_value = FIX
        followup = self.emit("Stop", last_assistant_message="尚未写入", stop_hook_active=True)
        self.assertIn("1/3", followup["reason"])
        self.planner.assert_called_once()

    def test_revised_design_still_forbids_edits(self):
        self.emit("UserPromptSubmit", prompt="只设计库存导出功能方案，要求跨模块联动，先不写代码。")
        self.planner.return_value = dict(APPROVED, verdict="revised")
        result = self.plan()
        self.assertIn(APPROVED["plan"], result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.write()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.emit("Stop", last_assistant_message="方案已补齐"), {})
        self.review.assert_not_called()

    def test_windows_marker_and_design_only(self):
        self.emit("UserPromptSubmit", prompt="请只设计一个库存导出功能方案，要求跨模块联动，先不写代码。")
        marker = {"command": "Write-Output 'AUTOPILOT_PLAN: 按当前筛选导出并核对行数'"}
        result = self.emit("PreToolUse", tool_name="Bash", tool_input=marker)
        self.assertIn(IMPROVED["plan"], result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.write()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.emit("Stop", last_assistant_message="已给出方案")
        self.planner.assert_called_once()
        self.review.assert_not_called()

    def test_rules_reach_implementation_and_review_without_a_second_loop(self):
        self.emit("UserPromptSubmit", prompt=TASK)
        worker = dict(agent_type="worker", agent_id="worker-1")
        self.assertEqual(self.emit("SubagentStart", **worker), {})
        result = self.plan()
        self.assertIn("方案预审 · 通过", result["systemMessage"])
        self.assertIn("编码规范 · 已加载", result["systemMessage"])
        context = result["hookSpecificOutput"]["additionalContext"]
        guide = autopilot.coding_rules()
        self.assertIn(guide, context)
        self.assertIn(guide, self.planner.call_args.args[0]["policy"])
        scope = self.emit("SubagentStart", **worker)["hookSpecificOutput"]
        self.assertEqual(scope["hookEventName"], "SubagentStart")
        self.assertIn(guide, scope["additionalContext"])
        self.assertEqual(self.emit("SubagentStart", turn="other", **worker), {})
        self.assertEqual(self.emit("Stop", last_assistant_message="子任务完成", **worker), {})
        self.review.assert_not_called()
        self.assertEqual(self.write(), {})
        self.assertIn("最终验收 · 通过", self.emit("Stop", last_assistant_message="完成并核对导出")["systemMessage"])
        self.assertIn(guide, self.review.call_args.args[0]["policy"])
        self.review.assert_called_once()
        self.planner.assert_called_once()

    def test_skip_preflight_still_receives_rules_without_polluting_chat(self):
        start = self.emit("UserPromptSubmit", prompt="[跳过方案预审] " + TASK)
        self.assertIn(autopilot.coding_rules(), start["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.write(), {})
        self.planner.assert_not_called()
        self.assertEqual(self.emit("UserPromptSubmit", turn="chat", prompt="今天吃什么？"), {})
        self.assertEqual(self.emit("SubagentStart", turn="chat", agent_type="worker"), {})

    def test_simple_edits_stay_silent_through_write_and_stop(self):
        for i, prompt in enumerate((
                "就留上面这个线段，不要下箭头", "就照这个来", "01", "按上面的方案继续",
                "把导出按钮放到裁剪右边，图标改成线段，不要箭头，其他样式保持不变。",
                "修改库存接口的超时时间为 30 秒", "把开智插件改名", "修复 app.py 的拼写错误",
                "给登录页面增加一个导出按钮的图标", "把数据迁移按钮的文案改成迁移数据",
                "Change the export button label in app.tsx", "跑一下测试", "把版本号改成1.4.0")):
            turn = str(i)
            with self.subTest(prompt=prompt):
                result = self.emit("UserPromptSubmit", turn, prompt=prompt)
                self.assertNotIn("systemMessage", result)
                self.assertNotIn("AUTOPILOT_PLAN", str(result))
                self.assertEqual(self.plan(turn), {})
                self.assertEqual(self.write(turn), {})
                self.emit("PostToolUse", turn, tool_name="apply_patch", tool_input={"command": PATCH})
                self.assertEqual(self.emit("Stop", turn, last_assistant_message="已修改 export.py"), {})
        self.planner.assert_not_called()
        self.review.assert_not_called()

    def test_old_chat_cannot_restart_review_for_a_small_icon_edit(self):
        self.emit("UserPromptSubmit", prompt=TASK)
        self.plan()
        self.emit("Stop", last_assistant_message="已验收")
        prompt = "这两个地方只要留图标就行，不要文字了"
        result = self.emit("UserPromptSubmit", "next", prompt=prompt)
        self.assertNotIn("systemMessage", result)
        self.assertIn("不手动运行", result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.write("next"), {})
        self.assertEqual(self.emit("Stop", "next", last_assistant_message="已经修改图标"), {})
        self.planner.assert_called_once()
        self.review.assert_called_once()
        with patch.object(reviewer, "_run") as run:
            for check in (reviewer.plan_review, reviewer.review):
                self.assertEqual(check({"prompt": prompt}, "", 1)["verdict"], "skip")
            run.assert_not_called()
            run.return_value = APPROVED
            reviewer.plan_review({"prompt": "[强制验收] " + prompt}, "", 1)
            run.assert_called_once()

    def test_local_plan_does_not_cancel_delivery(self):
        self.emit("UserPromptSubmit", prompt=TASK + "，验证通过后发布到已授权的测试站。")
        feedback = self.plan()["hookSpecificOutput"]["additionalContext"]
        self.assertIn("核对实际版本", feedback)
        self.review.return_value = dict(FIX, actions=["完成约定的测试站交付"])
        retry = self.emit("Stop", last_assistant_message="本地验证完成，尚未发布。")
        self.assertIn("已授权的测试站", self.review.call_args.args[0]["prompt"])
        self.assertIn("核对实际版本", retry["reason"])

    def test_same_chat_large_then_small_then_complex(self):
        for turn, prompt, count in (
                ("build", "从零搭建一个库存管理平台", 1),
                ("small", "修改库存接口", 1),
                ("choice", "就按你推荐的做吧", 1),
                ("change", "重构库存服务，处理并发写入冲突", 2),
                ("data", "新增批量导入，后端校验权限并写入数据库", 3),
                ("en", "Build an inventory dashboard", 4),
                ("force", "[强制验收] 去掉下箭头", 5),
                ("mixed", "做一个招聘系统，首页要有登录按钮", 6)):
            self.emit("UserPromptSubmit", turn, prompt=prompt)
            self.plan(turn)
            self.write(turn)
            self.write(turn)
            self.emit("Stop", turn, last_assistant_message="已完成并验证")
            self.assertEqual(self.planner.call_count, count, prompt)
            self.assertEqual(self.review.call_count, count, prompt)

    def test_small_design_only_stays_read_only_without_review(self):
        self.emit("UserPromptSubmit", prompt="只设计按钮图标方案，先不写代码")
        self.assertEqual(self.write()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.emit("Stop", last_assistant_message="设计已完成")
        self.planner.assert_not_called()
        self.review.assert_not_called()

    def test_hold_after_update_plan_prevents_all_writes_and_stop_review(self):
        self.planner.return_value = HOLD
        self.emit("UserPromptSubmit", prompt=TASK)
        self.plan()
        self.planner.assert_called_once()
        self.assert_held_until_stop()

    def test_first_write_hold_persists_until_next_user_turn(self):
        self.planner.side_effect = [HOLD, APPROVED]
        self.emit("UserPromptSubmit", prompt=TASK)
        output = self.write()["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertTrue(output["permissionDecisionReason"])
        self.assert_held_until_stop()
        self.emit("UserPromptSubmit", "next", prompt=TASK + "，仅导出当前筛选结果")
        output = self.write("next").get("hookSpecificOutput", {})
        self.assertNotEqual(output.get("permissionDecision"), "deny")
        self.assertEqual(self.planner.call_count, 2)
        self.assertEqual(self.write("next"), {})

    def test_plan_pass_allows_write_and_next_turn_gets_its_own_check(self):
        self.planner.return_value = APPROVED
        for turn in ("one", "two"):
            self.emit("UserPromptSubmit", turn, prompt=TASK)
            first = self.write(turn)
            self.assertNotEqual(first.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
            self.assertEqual(self.write(turn), {})
        self.assertEqual(self.planner.call_count, 2)

    def test_planning_does_not_spend_any_of_three_stop_followups(self):
        self.review.return_value = FIX
        self.emit("UserPromptSubmit", prompt=TASK)
        self.plan()
        self.planner.assert_called_once()
        for index in range(4):
            self.emit("PostToolUse", tool_name="Bash", tool_input={"command": "pytest -q"},
                      tool_response=f"{4-index} failed")
            result = self.emit("Stop", stop_hook_active=index > 0, last_assistant_message="已处理导出")
            if index < 3:
                self.assertEqual(result["decision"], "block")
                self.assertEqual(self.write(), {})
            else:
                self.assertNotIn("decision", result)
        self.planner.assert_called_once()

    def test_no_planning_for_discussion_or_opt_out(self):
        for turn, prompt in (("chat", "写个周报"), ("question", "为什么这个插件要验收？"),
                             ("off", "[跳过验收] " + TASK)):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.emit("UserPromptSubmit", turn, prompt=prompt), {})
                self.assertEqual(self.plan(turn), {})
                self.assertEqual(self.write(turn), {})
        self.planner.assert_not_called()

    def test_planner_timeout_holds_without_retry_or_stop_review(self):
        self.planner.side_effect = TimeoutError("private planner log")
        self.emit("UserPromptSubmit", prompt=TASK)
        result = self.plan()
        self.assertNotIn("private planner log", str(result))
        self.assert_held_until_stop()


if __name__ == "__main__":
    unittest.main()
