# Changelog

## v0.2.0 — 2026-12-11

按外部审核意见改版：定位收窄、砍半成品源、补会话与结构化输出。

- **砍掉 Guerrilla Mail 源**：API 间歇断连、收信未验通——三源里留一个没验通的等于埋 33% 的雷。只留已端到端验通的双源：mail.tm（私有优先）→ tempmail.plus（公开兜底）
- 公开源启用时 CLI 醒目标注 `[WARNING: PUBLIC INBOX]`，`--json` 输出带 `public`/`warning` 字段
- **多邮箱会话** `--session <id>`（别名 `--id`）：状态按会话分文件存，默认会话路径不变、向后兼容；并行智能体/多账号流程不串台
- **`--json` 结构化输出**：`new`/`otp`/`wait`/`address` 全支持
- 话术重定位为「零配置 Auth 端到端测试收件箱」：README/SKILL.md 首屏点名 Supabase Auth / Clerk / Resend / Playwright / Staging E2E 场景，顶部边界声明（仅自建 Dev/Staging、禁收生产数据），新增「为什么不用 Mailpit」一节
- 报错写透：限流（429）/被拒（401/403）/超时/域名被发信方拒收分别提示原因与下一步；预留自定义源扩展口（环境变量 `AGENT_TEMP_MAIL_PROVIDER` 固定源，`PROVIDERS` 列表可追加自建源）
- README 加终端演示 GIF（真实命令输出录制）

## v0.1.0 — 2026-12-11

首版。

- `new` / `otp` / `wait` / `address` 四个子命令，纯 Python 标准库零依赖
- 三个免费免 key 源自动故障切换：mail.tm（私有账号）→ Guerrilla Mail（会话令牌）→ tempmail.plus（公开邮箱，兜底）
- 中英文验证码提取（4–8 位、空格分隔如 `720 155`）+ Magic Link / 激活链接提取
- 状态存 `~/.cache/agent-temp-mail/state.json`（600 权限）
- 已知短板：大站常拉黑临时域名；tempmail.plus 为公开邮箱；单邮箱状态，`new` 覆盖旧箱；Guerrilla API 间歇断连（2026-12-11 实测，脚本带重试，收信未验通，mail.tm 与 tempmail.plus 已端到端验通）
