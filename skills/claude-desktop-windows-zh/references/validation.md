# 验证方法与结论边界

## 证据层次

| 层次 | 能证明什么 | 不能据此声称 |
|---|---|---|
| 源码审查 | 找到修改位置与副作用 | 已兼容当前版本 |
| 当前文件副本上的实际补丁函数 | 当前匹配点及写入逻辑可执行 | 真实安装已改好 |
| JSON/ICU/JS 检查 | 文件可解析、结构匹配 | 翻译语义完美、所有界面已中文 |
| 真实应用后哈希/配置/签名/进程检查 | 验证文件已写入且进程使用目标安装 | Cowork 和远程页面均可用 |
| 实际菜单/界面检查 | 被检查的页面真实显示情况 | 未检查的所有功能都正常 |

用户允许跳过 UI，就做前四层中的必要检查，明确 UI 未验收。截图超时两次后不要循环重试；这不是词库不生效的证据。

## 只读资源盘点

`scripts/inspect_catalogs.py` 使用 Python 标准库：

```powershell
& '<项目隔离 python.exe>' scripts/inspect_catalogs.py --resources '<resources>' --language zh-CN --output '<work>/inventory.json'
```

输出含 catalog 英文/中文键数、缺失 key 和示例、同文条目、中文字符条目、核心 SHA256、白名单匹配。它不会读取用户配置或访问网络，不会安装依赖，也不会写安装资源。报告输出路径不允许位于被检查的资源目录。

英文词库不存在的可选目录标为不存在，不能误报为完整覆盖。大词库差集用 `set`/`Set`，避免 PowerShell 对三万键逐项 `-notin` 另一数组造成二次复杂度。

## 用当前格式化器验证 ICU

2.26454.2 的 `ion-dist/assets/v1/vendor-intl-*.js` 导出了可创建 intl 实例的 factory（当时别名为 `u`）。实例提供 `formatters.getMessageFormat` 和 `formatMessage`。这是构建产物细节，不是公开稳定 API。

读取当前模块导出并在工作目录试调用，再运行：

```powershell
node scripts/validate_messages.mjs --resources '<resources>' --catalog frontend --messages '<prepared/frontend-zh-CN.json>' --compare-to '<resources>/ion-dist/i18n/zh-CN.json' --output '<work>/frontend.json'
node scripts/validate_messages.mjs --resources '<resources>' --catalog desktop --messages '<prepared/desktop-zh-CN.json>' --compare-to '<resources>/zh-CN.json' --output '<work>/desktop.json'
node scripts/validate_messages.mjs --resources '<resources>' --catalog dynamic --messages '<prepared/dynamic-zh-CN.json>' --compare-to '<resources>/ion-dist/i18n/dynamic/zh-CN.json' --output '<work>/dynamic.json'
```

参数：

- `--formatter`：明确的当前格式化器 JS 模块路径；默认只接受唯一 `vendor-intl-*.js`。
- `--factory-export`：实际导出名，历史默认 `u`；导出变动时先定位，脚本不会猜其他函数。
- `--compare-to`：原中文 JSON。有此参数时只对新增/改动条目作英文结构比较；全部准备译文仍要能解析。
- `--english`：当前目录布局不同或测试 fixture 时明确英文 JSON 路径。
- `--allow-missing`：只做格式检查的部分词库场景；完整补全验收不要使用。

结构比较忽略字面文本的翻译与合理参数重排，但保留每个参数出现次数、每个标签自己的子树、selector、复数 offset/type、number/date/time style。同名兄弟标签不能扁平化后只按名字统计，否则可能漏掉参数被移入另一个标签。原有中文删除任何 key 也应报告。

不能导入格式化器时，明确“ICU 尚未验证”，保留准备文件；需要替代 parser 时只在项目隔离环境安装，并用同等 AST 校验。不要把原始字段正则比较当成完整 ICU 验证。

## JS 检查

对修改的文件做语法检查，不执行整个应用：

```text
node --check --input-type=module
```

将文件 bytes 送入 stdin，例如用 Python `subprocess.run(..., input=path.read_bytes())`。并行检查可使用有限线程；没有必要每次重新检查全部未修改的数千文件。失败时用同版本原件复查，区分补丁引入的问题和工具不支持的新语法。

小范围 UI 属性补丁还应验证只有允许的字符串 span 改变；语法通过不能证明业务常量没有被误替换。

## 语言行为检查

用当前 bundle 的纯语言 helper 验证：原件拒绝/回退中文，补丁接受并解析中文；不要为测试执行模块里的登录、网络、主进程启动或用户操作。

查看构建里的所有相关白名单、base/dynamic/overrides URL 与加载顺序。已识别的白名单每处中文只出现一次。重复应用不应产生重复项。用真实格式化器实际格式化至少一个带参数/复数/标签的新增消息，检查错误不是仅被 fallback 吞掉。

## 哈希、配置、签名与恢复

记录原件、准备文件、安装后文件的 SHA256。先核对原件仍是准备时版本，写入后和准备文件一致。资源路线的 `Claude.exe`、`app.asar` 应与原哈希一致，签名使用 `Get-AuthenticodeSignature` 实测为 `Valid`。

配置变更只比较 `locale` 外的字段结构，不把配置内容输出到日志。EXE 签名有效只证明 EXE；前端 JS/JSON 已改变，不能声称整个 MSIX 包内容完全原样或所有受保护功能通过。

先在副本上测试回滚，再应用真文件。回滚按本次 manifest 的相对路径还原，验证原哈希；新建词库按本次创建清单处理，不能递归清理整个安装目录。

重启后确认包版本、进程可执行路径与目标目录一致，主窗口进程 `Responding=True`。没有界面验证就报告“文件和进程验证通过，UI 未验收”。

## 避免虚假的完成指标

- 未检查 GUI 不等于失败，也不等于界面确认。
- 零缺键不等于所有文案都中文；品牌、技术标识及远程页面可能仍是英文。
- 正则匹配成功不等于代码行为正确。
- 原格式化器 fallback 没崩溃，不等于该译文实际被接受。
- `safe` 名称和 BAT 退出码，不等于没有副作用或安装成功。
- 一次版本的样本计数，不能成为新版本的硬性预期值。
