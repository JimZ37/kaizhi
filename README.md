# 开智 · Kaizhi

让本地 Codex 在写代码前先检查方案，在交付前再检查实际结果。适用于 Windows 上的 Codex 本地编程会话。

## 把链接发给 Codex 安装

复制下面整句话到已登录的 Windows 本地 Codex 对话即可。

> 请帮我安装 https://github.com/JimZ37/kaizhi ，按 INSTALL.md 检查源码，我授权你仅信任本次检查过的开智六个 Hook。安装后验证是否已启用。

[给 Codex 的安装步骤](INSTALL.md) · [源码与六个钩子](plugin/hooks/hooks.json) · [数据与费用](#数据与费用)

需要 Git、Codex CLI 和带 py 启动器的 Python 3.12。安装器会注册用户级插件。独立评审使用当前 Codex 登录和用量，可能处理代码和对话片段。只发送网址时，Codex 可能会先询问你的意图。

## 一次开发会经历什么

假设你要求单条和批量查询都忽略 SKU 中的连字符。开智会先核对方案有没有覆盖两个入口。通过后，编码规范会提醒开发助手查找共用的处理函数、保留原有校验。交付时，独立的只读 Codex 会话会核对改动和测试证据，发现有依据的遗漏时让原会话继续修复。

| 阶段 | 行为 |
| --- | --- |
| 方案预审 | 优化一次。核心需求冲突、缺少决定或预审失败时暂停 |
| 编码 | 优先复用现有实现，在共同入口修复问题。编码规范同时适用于符合条件的子任务 |
| 终验 | 最多追加三轮修正。连续两轮缺少新证据且仍不达标时提前停止 |

典型记录为“调用 开智 方案预审 · 通过”“调用 开智 编码规范 · 已加载”和“调用 开智 最终验收 · 通过”。部分客户端需要展开 Hook 记录查看。规则已加载不代表代码已验收。

## 安装

需要 Windows、Git、带 py 启动器的 Python 3.12 和已登录且支持插件 Hooks 的 Codex CLI。运行时只使用 Python 标准库。已在 Codex CLI 0.180.0-alpha.5.1 测试，其他版本的接口可能有差异。

在 PowerShell 中运行以下命令。请保留克隆目录作为本地市场源。

~~~powershell
git clone https://github.com/JimZ37/kaizhi.git
Set-Location kaizhi
py -3.12 -B install.py
~~~

手动安装默认保留信任选择，退出码 2 表示已安装但待审阅。插件沿用内部标识 autopilot。在 Codex 的 Hooks 设置或 CLI 的 /hooks 中审阅六条钩子，确认后启用。重新打开会话并运行以下命令核对安装和最近的触发记录。

~~~powershell
py -3.12 -B inspect_install.py
~~~

正常描述功能需求即可。用 [跳过方案预审] 仅跳过预审，用 [跳过验收] 跳过本轮自动流程，用 [强制验收] 明确要求复核。只需要方案时请说明“只设计方案，先不写代码”。

## 数据与费用

- 独立评审会启动临时 Codex 进程，使用现有登录和模型额度。每次评审超时为 80 秒。主会话负责执行修改。
- 评审材料可能包括请求、同一会话的部分上文、代码补丁、命令及输出摘要和开发助手答复。这些材料会发送给 Codex 服务。过滤器只处理部分常见凭据和链接，不能保证移除所有敏感内容。请勿在不允许发送相关材料的项目中启用。
- Windows 本地运行状态保存在 %LOCALAPPDATA%\OpenAI\Codex\AutoPilot\state.sqlite3。结束或中断后清除任务正文。后续新请求会清理超过一天的遗留任务和超过 30 天的事件记录。卸载插件不会主动清理该数据库。
- 模型判断、任务识别和工具证据均可能不完整。Hooks 不是权限隔离机制。云端编排、远程环境或宿主未执行 Hook 的路径未验证。

## 测试与卸载

离线测试不消耗模型用量。tests/live_server.py 是另行运行的真实模型测试，会创建临时工作目录并消耗用量。

~~~powershell
py -3.12 -B -m unittest discover -s tests -v
~~~

卸载插件及本地市场注册。

~~~powershell
codex plugin remove autopilot@autopilot-local
codex plugin marketplace remove autopilot-local
~~~

## 许可

采用 [MIT 许可证](LICENSE)。编码规范改编自 Ponytail 5.4.0，保留[原作的 MIT 许可声明](plugin/PONYTAIL-LICENSE.txt)。运行时无需安装 Ponytail。
