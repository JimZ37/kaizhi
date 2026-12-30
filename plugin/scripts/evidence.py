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


# Admit only large builds and coupled changes. Never infer scope from message
# length, old conversation history, the file extension or the number of patches.
_PROJECT = re.compile(
    r"(?:开发|设计|实现|重做|新建|创建|做|写)(?:一[个套款]|个|款|套|全新|完整的?){1,3}"
    r"[^，。？！\n]{0,24}(?:系统|平台|工作台|网站|应用|客户端|小程序|插件|软件|工具|游戏|编辑器|项目|app\b)|"
    r"(?:搭建|构建|从零|从头实现|重做|开发).{0,16}(?:系统|平台|架构|项目|网站|后端|前端|应用|软件|小程序)|"
    r"\b(?:build|create|develop|design|implement)\b.{0,55}\b(?:app|application|platform|website|plugin|service|system|dashboard)\b", re.I)
_COMPLEX = re.compile(
    r"跨(?:模块|端|页面|服务|平台)|前后端(?:联动|联调|一起|同步)|全链路|端到端|数据(?:库)?迁移|迁移.{0,8}数据|"
    r"重构.{0,18}(?:模块|系统|架构|流程|引擎|服务|逻辑|项目)|(?:架构|系统|整体|全局|模块)重构|"
    r"新增.{0,12}(?:审批流程|支付流程|登录系统|工作流)|前端.{0,16}后端.{0,15}(?:同步|联动|校验)|"
    r"权限(?:体系|模型|隔离|控制)|并发(?:写|更新|冲突|控制)|竞态|事务回滚|断点续传|离线同步|"
    r"单条.{0,5}批量|(?:导出|保存|预览|重开|刷新).{0,12}(?:一致|同步|丢失)|"
    r"(?:实时|异步).{0,35}(?:往返|错位|闪回|乱序|过期|同步|一致)|"
    r"\b(?:data migration|database migration|end.to.end|race condition|refactor .{0,25}(?:pipeline|architecture|module|service))\b", re.I)
_AREAS = (
    r"前端|页面|界面|客户端|frontend", r"后端|服务端|接口|backend|\bapi\b",
    r"数据库|表结构|持久化|database", r"权限|鉴权|登录|认证|authentication",
    r"导入|import\b", r"导出|export\b", r"同步|联动|sync\b", r"缓存|cache\b",
    r"批量|批处理|batch\b", r"回滚|重试|失败恢复|retry\b", r"审批|支付|结算|对账",
)


def large_task(prompt):
    if _PROJECT.search(prompt):
        return True
    # Domain terms in control labels alone do not imply changes to behavior.
    if re.search(r"按钮|图标|文案|标题|颜色|字号|间距|箭头|标签|字体|icon\b|label\b|button\b", prompt, re.I):
        if not re.search(r"联动|联调|调用|写入|同步到|改造|重构|新增接口|实现.{0,12}功能|迁移数据|校验|鉴权|从零", prompt):
            return False
    if _COMPLEX.search(prompt):
        return True
    if not re.search(r"实现|增加|新增|添加|支持|改造|优化|修复|接入|开发|设计|改成|整合|打通|升级|add|implement|integrate|fix|update", prompt, re.I):
        return False
    return sum(bool(re.search(area, prompt, re.I)) for area in _AREAS) >= 3


_DISCUSS = re.compile(
    r"只(?:聊|是了解|问|想了解|想知道|讨论|解释|分析|给.{0,6}方案|做方案)|先不(?:改|做|动|写)|"
    r"(?:不用|无需|不要|别)(?:动手|改|写|实现|开发|执行|编程)|"
    r"^(?:为什么|怎么理解|什么是|如何|请问|能否解释|讲讲|解释|what |how |why |explain )|"
    r"(?:怎么实现的|原理是什么|有什么区别|哪个好|好还是|如何实现)[吗呢啊？?]*$", re.I)
_EXEMPT = re.compile(r"\[跳过验收\]|【跳过验收】|\[autopilot:off\]|(?:本次|此次|这次)?(?:跳过|关闭|取消|不要|不用|无需)(?:自动)?验收|^(?:停下|停止|暂停|取消|stop|cancel)[吧了。！! ]*$", re.I)
_OTHER = re.compile(r"招聘|简历|周报|汇报|文案|反馈|评语|客户开发|开发客户|照片|修图|修复.{0,8}(图片|视频)|面试|哲学|翻译|润色|八字|写.{0,8}(邮件|文章|故事|诗)")
_SOFTWARE = re.compile(r"软件|前端|后端|网站|组件|界面|程序|脚本|网页|插件|代码|接口|客户端|工作台|数据库|功能|系统|平台|应用|\.\w{1,5}\b", re.I)


def classify(prompt, design=False):
    if _EXEMPT.search(prompt):
        return "off"
    if re.search(r"\[强制验收\]|【强制验收】|\[autopilot:on\]|\$autopilot-acceptance", prompt, re.I):
        return "force"
    if _OTHER.search(prompt) and not _SOFTWARE.search(prompt):
        return "other"
    if not design and _DISCUSS.search(prompt.strip()) and not re.search(r"(?:直接|现在|顺便|并|请)(?:帮我)?(?:修改|修复|实现|开发|动手|改好)", prompt):
        return "discuss"
    return "code" if large_task(prompt) else "simple"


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
