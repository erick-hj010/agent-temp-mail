# Changelog

## v0.1.0 — 2026-12-11

首版。

- `new` / `otp` / `wait` / `address` 四个子命令，纯 Python 标准库零依赖
- 三个免费免 key 源自动故障切换：mail.tm（私有账号）→ Guerrilla Mail（会话令牌）→ tempmail.plus（公开邮箱，兜底）
- 中英文验证码提取（4–8 位、空格分隔如 `720 155`）+ Magic Link / 激活链接提取
- 状态存 `~/.cache/agent-temp-mail/state.json`（600 权限）
- 已知短板：大站常拉黑临时域名；tempmail.plus 为公开邮箱；单邮箱状态，`new` 覆盖旧箱；Guerrilla API 间歇断连（2026-12-11 实测，脚本带重试，收信未验通，mail.tm 与 tempmail.plus 已端到端验通）
