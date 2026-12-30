# Kaizhi · 开智

[简体中文](README.md) · **English**

Frustrated with what Codex delivered? Somehow it stings even more when the Tab suggestion predicts the exact complaint you were about to type.

> “If you knew I’d ask whether you actually ran it, why didn’t you run it the first time?”

**Kaizhi turns a likely follow-up into work Codex can do before you ask.** Before coding, it checks the plan against your requirements. Before delivery, it reviews the changes and test evidence. If it finds a concrete gap, it asks the original conversation to fix it. The goal is a better first result, with fewer rounds of prompting.

Codex’s Tab suggestions inspired Kaizhi. It uses an independent, read-only Codex session to anticipate follow-ups. It never reads the composer or sends predicted messages on your behalf.

## Install by sharing the link

Paste this into a signed-in local Codex conversation on Windows.

> Please install https://github.com/JimZ37/kaizhi following INSTALL.en.md. Review the source first. I authorize you to trust only the six Kaizhi hooks you reviewed. Verify that the plugin is enabled.

[Installer instructions](INSTALL.en.md) · [Hook definitions](plugin/hooks/hooks.json) · [Data and usage](#data-and-usage)

You need Git, Codex CLI and Python 3.12 with the Windows `py` launcher. Installation applies to your user account. Reviews use your Codex account and may include code and conversation excerpts. If you send just the URL, Codex may ask what you want to do.

## When reviews run

Starting with 1.4, Kaizhi automatically reviews large builds and complex iterations. It evaluates the current request locally without a model call. A previous large task does not turn on reviews for future turns.

| Request | Behavior |
| --- | --- |
| Keep the line and remove the down arrow | Skip both reviews |
| Use option 01 and continue with the plan | Skip both reviews, even when editing source files |
| Build an inventory dashboard | Review the plan, load coding guidance and check the result |
| Refactor the inventory service to prevent a race condition | Review the new iteration |

A previous review in the same chat does not require a manual review of a small edit. Plans preserve the agreed delivery steps. When the user has requested and authorized deployment, Codex should verify the change, deploy it and check the running version. A later local-only instruction takes precedence. Kaizhi itself never deploys or grants permission to deploy.

Local rules can miss terse descriptions of complex changes. Use `[autopilot:on]` to request a review or `[autopilot:off]` to skip automation for the turn. Codex can still run its own checks and tests.

## How it works

Suppose you want SKU searches to ignore hyphens in both single and batch queries. Kaizhi checks that the plan covers both paths. It prompts Codex to look for a shared function and preserve existing validation. Before delivery, a separate session checks the changes and test evidence for missed requirements.

| Stage | What happens |
| --- | --- |
| Plan review | One automatic revision before deciding. Codex investigates technical gaps. Conflicting requirements, unclear goals, missing decisions or permissions, and review failures pause development. |
| Coding | Prefer existing components and fix shared causes. Eligible coding subagents receive the same guidance. |
| Final review | Up to three correction rounds. Two consecutive rounds without fresh evidence stop the loop if the result still falls short. |

A partial first patch is enough when the goal is clear. Kaizhi fills in missing implementation and verification steps. When you see “调用 开智 方案预审 · 已自动修正并通过”, the original conversation continues with the revised plan and resubmits a deferred patch if needed. No confirmation is required. This does not use any of the three final correction rounds.

Runtime notifications are in Chinese. Look for 方案预审 (plan review), 编码规范 (coding guidance) and 最终验收 (final review). You may need to expand the hook details. 已加载 means the rules loaded. 通过 means the check passed.

## Manual installation

Tested with Codex CLI 0.180.0-alpha.5.1 on Windows. Other versions may differ. The plugin uses only the Python standard library. Keep the checkout as the local marketplace source.

~~~powershell
git clone https://github.com/JimZ37/kaizhi.git
Set-Location kaizhi
py -3.12 -B install.py
~~~

Exit code 2 means installation is pending trust review. Review the six hooks in Codex Settings → Hooks or run `/hooks` in the CLI. The internal plugin ID remains `autopilot@autopilot-local`. Reopen your conversation and check installation and recent activity with the following command.

~~~powershell
py -3.12 -B inspect_install.py
~~~

Describe your task normally. Use `[跳过方案预审]` to skip plan review, `[autopilot:off]` to skip automation for a turn or `[autopilot:on]` to request review. For design only, say “Design only. Do not write code.”

## Data and usage

- Each review launches a temporary Codex process using your existing login and model allowance. The timeout is 80 seconds per review. The main conversation makes the changes.
- Materials sent to the Codex service can include your request, recent messages from the same conversation, patches, commands, summarized output and the assistant’s response. Filters cover some common secrets and links but cannot guarantee complete redaction. Use only where this processing is allowed.
- Local state lives in `%LOCALAPPDATA%\OpenAI\Codex\AutoPilot\state.sqlite3`. Completion or interruption clears active task content. Later requests clear abandoned tasks older than one day and event logs older than 30 days. Uninstalling leaves the database in place.
- Task detection, evidence and model judgments can be incomplete. Hooks do not enforce OS permissions. Cloud orchestration, remote environments and paths that bypass hooks are unverified.

## Tests and removal

Offline tests use no model allowance. The optional `tests/live_server.py` suite uses temporary directories and real model calls.

~~~powershell
py -3.12 -B -m unittest discover -s tests -v
~~~

Remove the plugin and marketplace registration with these commands.

~~~powershell
codex plugin remove autopilot@autopilot-local
codex plugin marketplace remove autopilot-local
~~~

## License

[MIT](LICENSE). Coding guidance adapts Ponytail 5.4.0 under its [original MIT notice](plugin/PONYTAIL-LICENSE.txt). No separate Ponytail installation is needed.
