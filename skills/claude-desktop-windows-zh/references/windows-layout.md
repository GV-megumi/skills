# 版本和资源布局

## 识别安装

优先使用当前包记录和运行进程，不能用旧路径推断当前版本。

```powershell
Get-AppxPackage -Name Claude |
  Select-Object Name, Version, PackageFullName, PackageFamilyName, InstallLocation, Status
Get-Process -Name Claude -ErrorAction SilentlyContinue |
  Select-Object Id, Path, MainWindowTitle, Responding
```

Appx 模块在 PowerShell 7 不可用时：

```powershell
& "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command 'Get-AppxPackage -Name Claude | Select-Object Version,InstallLocation,PackageFamilyName | ConvertTo-Json'
```

返回 `InstallLocation` 后推导：

| 安装形态 | 常见 app 位置 | 常见 resources 位置 |
|---|---|---|
| MSIX/AppX | `<InstallLocation>\app` | `<InstallLocation>\app\resources` |
| 旧版解包/Squirrel | `%LOCALAPPDATA%\AnthropicClaude\app-<version>` | `<app-version>\resources` |

再次读取 EXE 的 `ProductVersion`、哈希和签名，确认包版本与进程使用同一安装。存在多个安装时不要取“最新目录”后直接改，先核对当前包注册和进程。

## 改什么，在哪改

以下是 2.26454.2 上核对过的相对布局；新版本先实际列目录。

| 文件/位置 | 用途 | 修改原则 |
|---|---|---|
| `resources/en-US.json` | 桌面原生菜单/对话框的英文词库 | 作为当前版本基准读取 |
| `resources/zh-Hans.json`、`zh-Hant.json` | 随包中文资源的一部分 | 不能证明主前端已支持中文 |
| `resources/zh-CN.json` | 补丁添加的简体桌面词库 | 根据桌面英文键补全 |
| `resources/ion-dist/i18n/en-US.json` | 前端英文消息 | 用它计算缺失键和格式结构 |
| `resources/ion-dist/i18n/zh-CN.json` | 前端中文消息 | 增量合并，不覆盖已翻译内容 |
| `resources/ion-dist/i18n/dynamic/{language}.json` | 动态模型/思考/工具说明 | 检查当前是否强制加载；复制英文只是兜底 |
| `resources/ion-dist/i18n/statsig/{language}.json` | 部分功能文案/兜底 | 是否存在英文基准按实际构建判断 |
| `resources/ion-dist/i18n/{language}.overrides.json` | 可选覆盖词库 | 查加载顺序，避免覆盖主词库成果 |
| `resources/ion-dist/assets/v1/*.js` | 白名单、语言解析、界面渲染文案 | 构建文件名会变化；按语义找代码 |
| `resources/app.asar` | 主进程等归档内容 | 简单资源路线不改；深层补丁单独验证 |
| `app/Claude.exe` | 可执行程序及内嵌 ASAR 完整性信息 | 不用“保持长度”来证明签名有效 |
| 用户 `config.json` 的 `locale` | 桌面语言配置 | 仅改此字段；前端还可能保存独立选择 |

`ion-dist/index.html`、frame 页面或运行时 meta 可能说明词库 URL、locale 映射和动态 catalog。不能把 Chromium 的 `locales/zh-CN.pak` 当成 Claude 前端翻译文件。

## 用户配置与前端状态

常见候选：

```text
%APPDATA%\Claude\config.json
%APPDATA%\Claude-3p\config.json
%LOCALAPPDATA%\Packages\<实际 PackageFamilyName>\LocalCache\Roaming\Claude\config.json
%LOCALAPPDATA%\Packages\<实际 PackageFamilyName>\LocalCache\Roaming\Claude-3p\config.json
```

这些是候选，不意味着每台机器都要创建四份文件。确认实际运行配置和受影响 profile。MSIX 的虚拟化路径、官方账号与第三方模式可能不同；旧的 Roaming 配置不能单独证明当前菜单选项或模式。

JSON 使用无 BOM UTF-8，解析后仅增改 `locale`，保存前后比较除该字段外的结构。备份可能含凭据，只保留在用户授权的本地工作位置，不打印或上传。

菜单、配置文件和前端 localStorage 可能不是同一个状态源。若配置已中文而页面英文，追踪语言解析/本地状态；不要直接改账号、凭据、API 或推理网关。

## 官方更新渠道

参考入口：

- [官方下载](https://claude.com/download)
- [Windows MSIX 部署说明](https://support.claude.com/en/articles/12622703-deploy-claude-desktop-for-windows)
- [界面语言说明](https://support.claude.com/en/articles/10769299-how-to-use-claude-in-your-preferred-language)

历史 x64 MSIX 重定向为 `https://claude.ai/api/desktop/win32/x64/msix/latest/redirect`；arm64 使用对应架构。调用前核对官方链接与本机架构。用 GET + `ResponseHeadersRead` 解析最终 URL，避免 HEAD 不支持，也避免为了查版本先下载整个包。

下载后使用 `Get-AuthenticodeSignature` 验证签名；安装使用 `Add-AppxPackage -Path <本地 msix>`。仅更新所需应用，不自动开启 Virtual Machine Platform、改 Windows Update 服务或重启整台电脑。

激活 MSIX：从当前包 manifest 的 Application Id 和 PackageFamilyName 或 `Get-StartApps` 返回值构造实际 AUMID，再用 `explorer.exe shell:AppsFolder\<AUMID>`。不要硬编码本案例的包标识。
