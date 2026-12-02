# Skills

个人 Agent Skills 与 MCP 服务集合，同时维护自研技能与按需引入的上游精选技能，便于多设备统一同步。

## 目录结构

- `skills/`：全部可用技能（每个子目录包含 `SKILL.md`）
  - 自研技能：`claude-desktop-windows-zh`、`email`、`gpt-image-self`、`sync-project-memory-docs`
  - 上游同步技能：由 [`upstream-skills.json`](./upstream-skills.json) 声明、[`upstream-lock.json`](./upstream-lock.json) 记录版本
- `mcp/`：自定义 MCP 服务脚本
- `scripts/sync-upstream.mjs`：按清单稀疏拉取并同步上游技能目录（零第三方依赖）
- `.github/workflows/sync-skills.yml`：每日定时与手动触发的上游同步工作流

## 管理上游技能

所有外部引入的技能统一在 `upstream-skills.json` 中逐项声明，自研技能目录不受同步脚本影响。

### 新增或移除技能

1. 编辑 `upstream-skills.json`，增删对应仓库下的 `{ "from": "...", "to": "skills/..." }` 条目。
2. 本地执行同步：

```bash
node scripts/sync-upstream.mjs
```

常用参数：

- `--check`：仅检查上游是否有变动，不改动本地文件。
- `--no-prune`：从清单移除条目时保留本地目录。
- `--force`：允许覆盖已存在但尚未纳入 `upstream-lock.json` 的同名目录。

> 同步脚本以目标目录的 Git tree SHA 与文件内容双重校验，仅在所选技能本身有变更时才更新文件与锁文件，避免上游改动无关技能时产生噪音提交。

### 自动更新（GitHub Actions）

`.github/workflows/sync-skills.yml` 每天 UTC 02:00（北京时间 10:00）自动检查上游更新，也可在仓库 **Actions → Sync Upstream Skills → Run workflow** 手动触发：

- 默认以 PR 方式提交更新（分支 `chore/sync-upstream-skills`），审阅 diff 后合并即可。
- 手动触发时可选择 `direct-push` 直接推送到默认分支。
- 首次启用 PR 模式前，请确认 GitHub 仓库已开启：**Settings → Actions → General → Workflow permissions → Allow GitHub Actions to create and approve pull requests**。

## 第三方技能来源与许可

- [`mattpocock/skills`](https://github.com/mattpocock/skills) — MIT License
- [`DreambigOu/ELI5`](https://github.com/DreambigOu/ELI5) — MIT License

引入的上游技能目录视为只读镜像；如需本地定制修改，请另建独立自研目录，不要直接修改同步目录。
