---
name: claude-desktop-windows-zh
description: "指导 Claude Windows 桌面端的中文切换、汉化安装、缺失译文补全、升级后补丁重适配与恢复。用户提到 Claude Desktop 没有中文选项、Windows/MSIX 中文语言包、config.json 的 locale、ion-dist/i18n、界面仍有英文、汉化 BAT 审查或更新后中文失效时使用。依据实际版本定位资源，先在副本验证再应用，区分文件检查和界面验收。不要用于仅要求 Claude Code CLI 中文回复、一般文本翻译、macOS/Linux 客户端汉化或与语言无关的普通更新。"
compatibility: "Windows PowerShell 5.1、Python 3.9+ 标准库；ICU 和 JS 验证需要能解析当前构建的 Node.js，本案例测试 Node 24.15.0。附带脚本只读，应用补丁由 agent 按当前版本组织。"
---

# Claude Windows 桌面端中文维护

把用户的目标收敛为：检查中文入口、安装本地汉化、补全剩余译文、升级后重适配，或恢复原样。本技能提供指导和只读验证，不是双击安装器。

## 先确认范围和证据

1. 从已有对话提取授权。用户仅要求“看看怎么切换”“读 BAT”时保持只读；已经明确要求“直接改”“补一下”时，完成验证、备份、应用和重启，不再重复问同一权限。
2. 读取适用的本地规则，沿用当前检出；没有用户要求就不新建分支或 worktree。Python 依赖优先复用隔离环境，需要新增依赖时另建隔离环境，不安装到全局、Conda base 或用户 site-packages。
3. 用当前安装和文件证据识别版本、架构、安装形态、账号/第三方 API 模式。用户配置只读取必要字段；不打印 OAuth 缓存、API key、网关凭据、私有会话或整份配置。
4. 尊重用户“不要界面确认”的要求。文件验证和进程检查仍可继续，但把 UI 标为未检查；不要让截图自动化反复超时拖住任务。
5. 优先尝试实际语言菜单。如果菜单确有简体中文，选择该项即可；本地翻译资源存在不等于语言入口已开放。官方帮助页和社区帖子也可能不同步，需结合当前菜单与资源作判断。

先读 [版本与文件位置](references/windows-layout.md)。已知案例放在 [2.26454.2 实测记录](references/verified-2.26454.2.md)，仅作为历史基线，不能当成未来版本兼容承诺。

## 工作流程

### 1. 识别实际安装

在 Windows PowerShell 5.1 中运行 `Get-AppxPackage -Name Claude`，同时读取运行进程路径和 EXE 的 `ProductVersion`。从返回的 `InstallLocation` 推导资源目录，避免写死用户名或版本目录。

PowerShell 7 的 Appx 模块若报平台不支持，调用系统的 `WindowsPowerShell\v1.0\powershell.exe`；不要据此判断 Claude 未安装。

需要更新时对照官方适用渠道。Winget 清单可能落后于官方重定向：用 GET 的响应头解析最新 MSIX URL，HEAD 在历史案例中返回 405。只有下载、签名验证、安装以及实际包/进程版本核对完成，才能报告已更新。安装方式与服务错误见 [排障参考](references/troubleshooting.md)。

### 2. 清点中文资源和缺失项

查三层：桌面词库、前端词库、动态词库；再检查语言白名单和 `Intl.DisplayNames` 的名称显示。

附带只读脚本：

```powershell
& '<隔离环境的 python.exe>' scripts/inspect_catalogs.py --resources '<实际 resources 目录>' --language zh-CN --output '<工作目录>/inventory.json'
```

脚本只读取资源，报告英中文键数、缺失键、仍相同的英文、中文白名单匹配和核心文件哈希；它不验证 ICU 语法，也不等同于确认界面可用。

对不同词库分别作键差集。根目录 `zh-Hans.json` 不能代替 `ion-dist/i18n/zh-CN.json`。动态目录有时必须加载，即使原补丁仅复制英文兜底，也不能把这当成已翻译。

### 3. 审查补丁入口并选择最小修改

用户给 BAT 时，继续追踪它调用的 PowerShell、Python、JS；入口启动成功和内部安装成功是两个结果。固定上游 tag/commit，并检查日志、退出码、更新检查、备份、进程停止、权限调整、计划任务、快捷方式、配置写入和恢复行为。

默认优先使用只改语言 JSON 和前端 JS 的路线。不要为了汉化自动引入 EXE/ASAR 修改、Frida 常驻、关自动更新、同步 skills、换账号/网关/模型或系统服务设置。用户明确需要更深层处理时，再说明该具体路线的影响。

历史 `javaht/claude-desktop-zh-cn` 1.4.11 菜单 1 对应 `safe`，菜单 2 对应 `official`；菜单/实现可能漂移，检查当前源码而不是只看“safe”名称。模式 2 在实测中会造成 EXE `HashMismatch`。细节见 [修改方法](references/patching.md)。

### 4. 在当前文件副本上准备补丁

- 复制本次会处理的资源到工作目录，记录版本、文件哈希、上游 commit 和准备目录。
- 从上游脚本提取已审查的纯定义/必要字面常量，调用匹配函数；不要 dot-source 带安装 dispatcher、提权或顶层调用的原入口。
- 先确认白名单匹配和词库加载路径，再写准备文件。没有找到实际匹配点时，停止套用旧正则，重新定位当前实现。
- 缺失词条先复用相同原文/键的可信译文，仍需校验当前占位符。其余按 ICU AST 保留参数、选择分支、复数分支、格式样式和标签；分支可以分别翻译，普通句子尽量保留整句语境。
- 不把整段 ICU 当普通文本直接机翻；不把英文碎片逐个翻完就拼接。机器翻译是草稿，人工复核权限提示、删除提示、价格/用量、主机信任等重点文案和常见术语。
- 处理硬编码时限定 `label`、`title`、`placeholder`、`aria-label` 或确认的渲染文本。避开变量名、图标名、CSS、枚举、工具 schema、命令示例、品牌和用户内容。对关键文件使用 AST 或小范围补丁，避免全局替换同一个英文单词。

### 5. 验证准备结果

读 [验证方法](references/validation.md)，完成与改动有关的检查：

1. JSON 可解析、键不重复、当前所需键存在；保留原中文字段和有效技术标识。
2. 用 Claude 当前版本自带的消息格式化器解析译文，比较参数、标签、分支选择器、复数 offset/type 和格式样式；只对新增/改动键进行结构比较，避免旧词库差异误判为本次问题。
3. 对改过的 JS 用 `node --check --input-type=module` 检查，使用 stdin 或合适扩展名，不执行整个前端应用。
4. 在实际语言函数中检查中文能被接受/解析，动态词库路径存在；白名单修改应幂等。
5. 在副本上验证恢复能还原原哈希。只改资源的路线应保持 EXE/ASAR 哈希和 EXE 签名。

附带 ICU 检查脚本：

```powershell
node scripts/validate_messages.mjs --resources '<实际 resources>' --catalog frontend --messages '<准备的前端中文 JSON>' --compare-to '<原中文 JSON>' --output '<工作目录>/frontend-validation.json'
```

同样对 `desktop` 和 `dynamic` 运行。格式化器文件名和 factory export 属于构建细节，先检查当前导出；不匹配时使用 `--formatter`、`--factory-export` 明确指定，或按参考实现重新定位，不能假装验证通过。

### 6. 备份并应用已获授权的结果

版本/原哈希变了，重新验证，不套用为旧文件准备的结果。记录每个目标文件的相对路径、应用前/后哈希及备份；用户配置需要修改时完整保留其他字段，并将原文件另行备份，不把配置上传或提交到仓库。

只写入已验证清单内的文件。MSIX 安装目录需要写权限时采用最小必要授权，记录原 ACL；若调整权限，在操作结束后尽可能还原。UAC 由用户正常处理，不自动操作认证界面。不要改整个 `WindowsApps` 根目录。

仅停止返回路径属于当前 Claude Desktop 安装的进程，不按名字误杀 Claude Code CLI。写入失败时恢复已改的文件，报告实际状态。注册中文并在所用用户配置中设置 `locale` 后，通过 `shell:AppsFolder\<实际 AUMID>` 激活 MSIX；直接启动包目录 EXE 可能被拒绝或丢失包身份。

重启后核对目标哈希、中文 locale、核心哈希、签名与进程路径/响应状态。用户允许且确有必要时再验证实际菜单和界面；过程没有 UI 证据时不声称界面验收通过。

### 7. 交付与后续更新

报告实际版本、改了哪些层、备份位置、执行过的验证及剩余限制。词库零缺键不代表所有显示位置都翻译，进程正常也不代表 Cowork 或在线页面已验收。

应用更新可能覆盖补丁。下一次先识别新版本、计算新键差集、重新定位白名单和构建导出，再移植词库和小范围规则；不恢复旧版 ASAR/EXE，不沿用旧文件名或把历史版本阈值硬编码为普遍规则。

## 参考入口

- [版本和资源布局](references/windows-layout.md)：定位安装、词库、语言状态与官方更新。
- [修改方法和源码审查](references/patching.md)：模式差异、白名单、ICU、硬编码和可回滚应用。
- [验证方法](references/validation.md)：只读脚本、原格式化器、证据分层。
- [2.26454.2 的已验证案例](references/verified-2.26454.2.md)：历史计数、提交、签名和补全结果。
- [排障](references/troubleshooting.md)：Appx、在线 staging、编译器 fallback、下载与慢检查。
