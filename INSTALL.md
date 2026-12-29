# 让 Codex 安装开智

**简体中文** · [English](INSTALL.en.md)

以下步骤适用于明确要求安装开智的用户。只提供链接或要求阅读代码时，请先明确意图。无需修改业务项目、全局 AGENTS.md 或 Git 凭据设置。

1. 在本机 PowerShell 检查 Windows、git --version、codex --version、codex login status 和 py -3.12 -V。缺少依赖时说明缺项，按用户授权补齐。不要读取或打印凭据文件。未登录时请用户完成 Codex 登录。
2. 执行下面的克隆与检查命令。安装源必须长期保留。若目标目录已存在，先确认 origin 是本仓库、工作区干净，才可用 git pull --ff-only 更新。发现其他同名市场或本地修改时保留现状，说明冲突。不要覆盖。
3. 审阅本次检出的 install.py、inspect_install.py、.agents/plugins/marketplace.json、plugin/hooks/hooks.json、plugin/scripts 和插件规则。核对钩子只调用本插件入口，确认处理范围、独立模型调用、数据流和配置写入符合用户要求。检查后再次确认工作区无变化。
4. 用户明确授权信任且审阅通过时，执行下面的授权安装命令。仅要求安装而未授权信任时，使用 py -3.12 -B install.py。不要绕过宿主的组织策略或全局关闭信任检查。
5. 检查退出码、版本和六个事件。只有输出 READY 且退出码 0 才报告安装并启用。退出码 2 表示待审阅，请用户在 Codex 设置的 Hooks 页面审阅开智，然后运行 py -3.12 -B inspect_install.py。其他错误应报告原因。不要把路径、会话日志或密钥粘贴到公开渠道。
6. 告知用户重新打开原会话即可继续。安装验证不调用付费模型，不代表已经执行真实开发任务。

## 首次克隆与检查

~~~powershell
$dest = Join-Path $env:LOCALAPPDATA 'KaizhiSource'
git clone https://github.com/JimZ37/kaizhi.git $dest
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location -LiteralPath $dest
git status --short
git rev-parse HEAD
~~~

## 授权安装

~~~powershell
py -3.12 -B install.py --trust-reviewed-hooks
~~~

安装器使用 Codex CLI 注册本地市场和插件。授权模式下，核对安装内容与源码一致后，仅更新本插件对应的六条信任记录，再从新 App Server 读取实际状态。更新插件后要重新审阅变更。
