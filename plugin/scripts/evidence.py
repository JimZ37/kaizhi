"""Small bounded evidence set from Codex events. No recursive project scans."""
import json
from pathlib import Path
import re


def clip(s, limit):
    if len(s) <= limit:
        return s
    return s[:limit // 3] + "\n[…截断…]\n" + s[-(limit * 2 // 3):]


def clean(s, limit=4000):
    # Avoid retaining credentials in prompts, patches, tool output or continuation text.
    s = re.sub(r"(?is)-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)", "[私钥]", s)
    s = re.sub(r"(?i)\b(?:https?|ssh|postgres(?:ql)?|mysql|mongodb)://[^\s<>]+", "[链接]", s)
    s = re.sub(r"(?i)\b(?:bearer\s+|sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA|eyJ)[\w.+/=-]{8,}", "[凭据]", s)
    s = re.sub(r'''(?im)^.*(?:api[_ -]?key|access[_ -]?key|password|passwd|\bpwd|secret|authorization|cookie|token|密码|密钥|口令)["' \t]*[:=].*$''', "[已隐藏敏感行]", s)
    return clip(s.replace("\0", "").strip(), limit)


_CODE = re.compile(
    r"自动验收|编程|开发|修复|重构|修好|报错|功能需求|实现.{0,20}(功能|算法|接口|页面)|"
    r"(?:新增|添加|增加|加个|加一个|支持|优化|实现|做个|调整|改成|修改).{0,25}(?:导出|导入|下拉框|登录|批量|筛选|分页|搜索|排序|快捷键|弹窗|校验|按钮|预览|自动保存|下载|上传)|"
    r"(?:页面|系统|后台|软件|脚本|插件|组件|网站|客户端|工作台|按钮|功能|菜单|接口|程序|模块|代码|项目).{0,25}(?:新增|添加|增加|加个|加一个|支持|优化|实现|做个|调整|改成|修改|移除|删掉|迭代|换成)|"
    r"(修改|更新|改造|调整|优化|写|增加|新增|添加|完善|创建|搭建|构建|做|测试|调试|改|适配|跑).{0,45}"
    r"(代码|程序|网站|网页|页面|界面|系统|功能|工具|脚本|插件|扩展|按钮|应用|项目|客户端|"
    r"后端|前端|工作台|下拉|菜单|接口|组件|模块|软件|单元测试|数据库|小程序|游戏|模型|服务|函数|逻辑|表单|布局|测试)|"
    r"\b(?:implement|refactor|debug|unit tests?|fix|bug|hotfix|api|repo|frontend|backend|app|plugin|"
    r"python|typescript|javascript|react|sql|html|css|cli|sdk|vue|npm|pytest|code|script|function|class)\b|"
    r"\.(?:py|jsx?|tsx?|cs|c|cpp|go|rs|java|sh|ps1|vue|html|css|sql|swift|kt)\b", re.I)
_DISCUSS = re.compile(
    r"只(?:聊|是了解|问|想了解|想知道|讨论|解释|分析|给.{0,6}方案|做方案)|先不(?:改|做|动|写)|"
    r"(?:不用|无需|不要|别)(?:动手|改|写|实现|开发|执行|编程)|"
    r"^(?:为什么|怎么理解|什么是|如何|请问|能否解释|讲讲|解释|what |how |why |explain )|"
    r"(?:怎么实现的|原理是什么|有什么区别|哪个好|好还是|如何实现)[吗呢啊？?]*$", re.I)
_EXEMPT = re.compile(r"\[跳过验收\]|【跳过验收】|\[autopilot:off\]|(?:本次|此次|这次)?(?:跳过|关闭|取消|不要|不用|无需)(?:自动)?验收|^(?:停下|停止|暂停|取消|stop|cancel)[吧了。！! ]*$", re.I)
_OTHER = re.compile(r"招聘|简历|周报|汇报|文案|反馈|评语|客户开发|开发客户|照片|修图|修复.{0,8}(图片|视频)|面试|哲学|翻译|润色|八字|写.{0,8}(邮件|文章|故事|诗)")
_SOFTWARE = re.compile(r"软件|前端|后端|网站|组件|界面|程序|脚本|网页|插件|代码|接口|客户端|工作台|数据库|功能|系统.{0,12}(报错|故障)|\.\w{1,5}\b", re.I)


def classify(prompt):
    if _EXEMPT.search(prompt):
        return "off"
    if re.search(r"\[强制验收\]|【强制验收】|\[autopilot:on\]|\$autopilot-acceptance", prompt, re.I):
        return "force"
    if _OTHER.search(prompt) and not _SOFTWARE.search(prompt):
        return "other"
    if _DISCUSS.search(prompt.strip()) and not re.search(r"(?:直接|现在|顺便|并|请)(?:帮我)?(?:修改|修复|实现|开发|动手|改好)", prompt):
        return "discuss"
    return "code" if _CODE.search(prompt) else "unknown"


_WRITES = re.compile(r"set-content|add-content|out-file|write_(?:text|bytes)|writefile|apply_patch|\.write\(|\bsed -i|(?:^|\s)(?:>>?|tee)\s*[\w.]+", re.I)
_CHECKS = re.compile(r"\b(?:test\w*|pytest|unittest|assert\w*|node|build|check|compile\w*|py_compile|lint|go run|cargo|npm|pnpm|playwright|curl|invoke-restmethod|dotnet|tsc|ruff|make)\b|--check|测试|验证", re.I)
_SOURCE = re.compile(r"\.(?:py|jsx?|tsx?|cs|c|cpp|go|rs|java|sh|ps1|vue|html|css|sql|swift|kt|toml|json|ya?ml|php|rb|dart|svelte|scss|bat|cmd|h)\b|Dockerfile|Makefile", re.I)
_SENSITIVE = re.compile(r"(?i)(?:^|[\\/\s])(?:\.env(?:\.\w+)?|auth\.json|id_rsa|credentials\.json)\b|"
                        r"process\.env|os\.(?:environ|getenv)|env:|printenv|--(?:user|password)\b|curl\b.*\s-u\s|"
                        r"secret|api[_-]?key|access[_-]?key|authorization|bearer\s|password|private key|cookie|[._-]token\b")


def collect(event):
    name = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    cmd = str(data.get("command") or data.get("cmd") or data.get("file_path") or "") if isinstance(data, dict) else str(data)
    out = event.get("tool_response", "")
    if not isinstance(out, str):
        out = json.dumps(out, ensure_ascii=False)
    patch = name in {"apply_patch", "Edit", "Write"}
    changed = patch or bool(_WRITES.search(cmd))
    if changed and _SOURCE.search(cmd):
        kind = "source"
    elif changed:
        kind = "edit"
    elif _CHECKS.search(cmd) or name == "write_stdin":
        kind = "check"
    else:
        return None
    if _SENSITIVE.search(cmd):
        return [kind, "敏感文件操作，省略内容"]
    if name == "write_stdin" or (not changed and not re.search(r"test|check|assert|build|compile|lint|playwright|验证|测试", cmd, re.I)):
        out = "\n".join(line[:240] for line in out.splitlines()
                        if re.search(r"^(?:Exit code:|Process exited with|Ran \d+ tests?|OK\b|FAILED\b|PASS\b|FAIL\b|={2,} \d+ (?:passed|failed))", line))
    # Preserve the test outcome at the tail. Do not retain arbitrary file reads.
    return [kind, clean(cmd, 2200 if changed else 550) + "\n→ " + clean(out, 1100)]


def prior_messages(event, prompt):
    """Best-effort context for 'continue' requests. Never depend on rollout format."""
    if not event.get("transcript_path") or not re.search(
            r"继续|上次|之前|你(?:说|推荐)|按.{0,8}方案|刚才|上面|前面|接着|照做|这个|continue|as discussed|go ahead", prompt, re.I):
        return ""
    try:
        path = Path(event["transcript_path"])
        if not path.name.startswith("rollout-") or event["session_id"] not in path.name:
            return ""
        with path.open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 256000))
            lines = f.readlines()
        messages = []
        for line in reversed(lines):
            if len(line) > 60000:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            p = item.get("payload", {})
            if item.get("type") != "event_msg" or p.get("type") not in ("agent_message", "user_message"):
                continue
            if p.get("type") == "agent_message" and p.get("phase") != "final_answer":
                continue
            msg = p.get("message", "").strip()
            if msg and msg != prompt.strip() and not msg.startswith(("[AutoPilot", "[开智 自动验收")):
                messages.append(p["type"] + " " + clean(msg, 1800))
            if len(messages) == 3:
                break
        return "\n".join(reversed(messages))
    except (OSError, ValueError, TypeError, AttributeError):
        return ""
