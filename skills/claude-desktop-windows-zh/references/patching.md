# 修改方法与源码审查

## 先审查真实执行链

固定源码 tag/commit，先读 BAT，再追踪调用脚本。下载到工作目录，不把读取当执行授权。

历史 1.4.11 的 `install-windows.bat`：记录原用户路径/SID，将脚本和 resources 复制到 `%TEMP%\ClaudeDesktopZhCnInstaller`，随后用 `Start-Process -Verb RunAs` 启动 `install_windows.ps1 -Interactive`。它没有等待内部安装结果，因此 BAT 的 0 退出码不代表安装成功。清理临时目录前应解析绝对路径，确认在预期临时范围内。

审查顶层调用、dispatcher 和副作用：更新检查、下载、自动安装运行时、关自动更新、常驻计划任务、skills 同步、旧补丁恢复、进程终止、权限调整、快捷方式和服务操作。仅调用本次任务必要的部分，不因为菜单里有就全部执行。

历史上游 1.4.11 的核心函数名称可作检索线索：

| 函数 | 作用 |
|---|---|
| `Get-LanguageResources` | 确认词库文件 |
| `Install-LanguageFiles` | 复制桌面、前端、动态/Statsig 资源 |
| `Register-Language` | 修改前端白名单 |
| `Patch-HardcodedFrontendStrings` | 替换前端英文文本 |
| `Patch-LanguageDisplayNames` | 为中文变体修正显示名称 |
| `Set-ClaudeLocale` | 修改用户语言配置 |
| `Patch-OnlineDomTranslation` | ASAR 中注入在线页面翻译 |
| `Sync-ClaudeExeAsarIntegrity` | 修改 EXE 内嵌 ASAR header hash |
| `Restore-LatestBackup` | 从旧备份恢复文件 |

名称和实现可能变化；按调用和实际写入范围确认。

## 路线选择

| 路线 | 可以处理 | 需要说明的限制 |
|---|---|---|
| 已开放的原生语言入口 | 当前实际可选的中文 | 包更新不一定改变账号或远程页面入口 |
| JSON + 前端 JS | 本地前端、桌面词库、语言菜单和硬编码标签 | 不覆盖全部远程页面或主进程硬编码 |
| ASAR + EXE | 主进程菜单、在线 DOM 等深层补丁 | 修改 EXE 完整性字段会破坏 Authenticode；不能保证 Cowork |
| Frida/CDP | 特定运行时注入 | 独立运行方式、注入条件和潜在常驻；不是默认路线 |

1.4.11 的模式 1 `safe` 跳过 ASAR/EXE 修改；模式 2 `official` 会改它们。模式 1 的整个入口仍可能调整 ACL、修快捷方式、停 Frida、重启进程/服务，因此“safe”不等于没有其他副作用。

## 白名单与加载路径

2.26454.2 观察到两份语言数组：一份用于语言解析，一份用于可用性检查。历史数组顺序如下，但未来构建不应直接套用：

```json
["en-US","de-DE","fr-FR","ko-KR","ja-JP","es-419","es-ES","it-IT","hi-IN","pt-BR","id-ID"]
```

一次只注册本次语言，确认每个相关数组恰好包含一份 `zh-CN`。幂等处理已有中文项；验证所有相关校验点，避免只改菜单或只改解析函数。

前端可能通过 `Intl.DisplayNames` 生成语言名称。补丁应限定中文变体，其他 locale 委托原实现。语言被接受后，还要确认 base、dynamic、overrides 等资源路径可加载，不能仅凭白名单长度报告成功。

## 补齐词库

分别对 desktop、frontend、dynamic 计算 `当前英文键 - 当前中文键`，另外记录中文值仍等于英文的条目。品牌、技术名、计数格式等可能合理地保留英文；缺键数与翻译覆盖率分别报告。

新增中文与旧中文增量合并，不能用旧版整份词库替代当前词库。复用翻译时确认当前源文和结构相符；仅有同名 key 不够，仍需验证参数。

使用实际 ICU 解析器构建 AST，保留：

- 参数名；number/date/time 格式及 skeleton。
- select/plural/selectordinal 的选择器、分支、offset 与 pluralType。
- `#` 的语义和富文本 tag 名称/嵌套。
- 原本作为字面文本出现的 `{}`、`#`、`<>`、引号。

格式 AST 可以分离复数分支翻译，但普通句子里的参数最好用受保护标记保留整句语序；翻译后恢复每个标记并检查数量、重复和标签顺序。先解析源文本，不用正则猜所有 ICU 层次。

若使用 location offset 修改 JS 字符串，注意 JavaScript offset 为 UTF-16 code unit，Python 索引为 Unicode code point；出现 emoji/非 BMP 字符时不能混用。优先在 Node 中完成 span 替换，或显式转换索引。

机器翻译常见错误：`Pin folder` → “针夹”、`prompt injection` → “立即注射”、`artifact` → “神器”、`usage` → “用途”。建立术语表；重点提示逐句核对含义，不因格式检查通过就认为语义正确。

## 硬编码文本

先找当前渲染位置，再提取 UI 字面量。不要全局替换 `tokens`、`matches`、`Copy`、`Add` 等：它们可能是对象键、状态、枚举或图标名。图标名也可能出现在默认解构值、三元分支、复合 `Icon` 属性和 nullish 表达式中。

较小补丁可限定静态 UI 属性的具体 span，保留属性名、其他值和逻辑；复杂/重要组件用 AST。筛掉 CSS、schema 描述、命令示例、产品名、用户内容以及模板插值。`defaultMessage` 的英文存在通常是正常兜底，不能当成显示位置仍英文的证据。

为每个改动文件记录源哈希、替换位置/原文和新哈希，副本验证后再复制到安装目录。不要把案例中的构建文件名写成未来版本固定入口。

## 应用与恢复

准备阶段和写入前都检查目标版本/哈希；对已改变的文件重新准备。备份覆盖清单中的 JSON/JS，配置另备份，权限调整记录原 ACL。写入失败后按本次清单恢复已改文件，不把旧版本完整备份覆盖到新版本目录。

如果沿用上游卸载流程，将新碰到的 JS 原件也加入相应原始备份；已保存的原件不覆盖成汉化后的文件。另存“此次增补前”的备份，支持只撤销增补而保留基础汉化。

默认不要修改推理网关、模型路由、账号、认证、自动更新策略或 skills。用户授权中文修改通常也包括必要的应用重启，但不包含所有脚本附带的维护功能。
