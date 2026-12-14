# agent-temp-mail 📬

[English](README.en.md) · [日本語](README.ja.md)

**给 AI 编程智能体用的零配置 Auth 端到端测试收件箱。**

> ⚠️ 仅限自建应用 Dev/Staging 测试；不保证绕过第三方反滥用（临时域名常被拒收）；严禁收生产数据/敏感凭证——兜底源 tempmail.plus 是**公开收件箱**。本地 SMTP 链路请用 Mailpit/Inbucket，托管发信（Supabase/Clerk/Resend）的公网邮件才需要本工具。

智能体写完一套注册/登录，接的是 Supabase Auth / Clerk / Resend 这类托管发信，跑 Playwright / Staging E2E 时卡在「请查收邮箱验证码」——本地拦截器拦不到公网邮件，只能停下来喊你切浏览器复制。

装上这个 skill，它自己建测试邮箱、自己等信、自己把验证码抠出来跑通全流程：

```bash
npx skills add erick-hj010/agent-temp-mail
```

装到 Muse / Claude Code / Codex / Cursor / Gemini CLI / OpenCode 等支持 skill 的智能体，一行搞定。
纯 Python 3.7+ 标准库，零依赖，免注册、免 API key、免费。

![终端演示（模拟示意：按真实 CLI 输出文本渲染，非录屏）](assets/demo.gif)

*上图为模拟示意，输出文本与真实 CLI 一致，非真机录屏。*

## 怎么用

智能体自己会调，你也可以手动跑：

```bash
python3 scripts/tempmail.py new              # 生成测试邮箱，输出地址
# 把地址填进你自己应用的注册/测试表单
python3 scripts/tempmail.py otp              # 等信，输出验证码（和/或激活链接）
python3 scripts/tempmail.py wait             # 等一封未见邮件，输出全文（--fresh 重读已见）
```

- 中英文验证码都认：`您的验证码是 483920`、`Your code is 720 155`、Magic Link 都能抠。提取是启发式的：上下文匹配不到时会回退取正文第一个像验证码的六位数字，可能把订单号等其他数字误提取，输出只是候选、不保证准确；拿不准用 `wait --fresh` 看全文核对
- 两个已验通的免费源自动故障切换：mail.tm（私有）优先，tempmail.plus（公开）兜底并醒目标注 `[WARNING: PUBLIC INBOX]`
- 多邮箱会话：`--session a` / `--session b` 各存各的，同时开两个智能体终端、测「注册 A → 邀请 B」不串台
- `--json` 结构化输出（含参数错误也走 stdout 的 `{"error": ...}`、退出码 2），智能体解析更稳：`new/otp/wait/address/list/clean` 全支持；只看最近 10 封、不翻页
- `--private-only` 禁止降级到公开箱；`otp/wait --fresh` 重读已见邮件（默认不重复读旧码）；`list` 看箱内邮件、`clean` 清会话状态
- 邮箱凭据只存本机 `~/.cache/agent-temp-mail/`（目录 700、文件 600、原子写入；`XDG_CACHE_HOME`/`AGENT_TEMP_MAIL_CACHE_DIR` 可改位置），不进仓库
- 报错写透：限流、被拒、超时分别提示原因和下一步，不让你对着 traceback 猜

## 为什么不用 Mailpit？

本地开发有 Mailpit / MailHog 这类 SMTP 拦截器，离线秒收，确实好用——**纯本地链路请继续用它**。
但只要发信走的是 Supabase Auth、Clerk、Resend、AWS SES 等托管服务，或在远程 Staging 环境跑 E2E，邮件走公网，本地拦截器根本拦不到。这时你需要一个真实可达的公网收信闭环，又不想为随手跑一次测试去注册 Mailosaur/Mailtrap、绑卡配 API key。这个 skill 就是补这一段：零配置、开箱即用。

## 源表（2026-12-13 复测）

| 源 | 隐私 | 说明 |
|---|---|---|
| mail.tm | 私有账号，密码保护 | 首选，建箱约 3 秒 |
| tempmail.plus | **公开邮箱**，知道地址谁都能看 | 最后兜底，启用时 CLI 醒目标注，只收测试数据 |

v0.2 砍掉了 Guerrilla Mail：API 间歇断连、收信未验通，宁可双源全可用，不留半成品源埋雷。

免费源没有 SLA：可能限流、改 API、关站；发信方也可能拒收临时域名导致等信超时（脚本会明确提示）。进阶用户可设环境变量 `AGENT_TEMP_MAIL_PROVIDER=mail.tm|tempmail.plus` 固定源，或在 `scripts/tempmail.py` 的 `PROVIDERS` 列表里追加自建源（一个 `(name, new_fn, msgs_fn)` 三元组即可）。

## 适用 / 不适用

✅ 适用：自建应用 Dev/Staging 的注册/登录/Auth 流程自动化测试、托管 Auth（Supabase/Clerk/Resend）公网发信链路 E2E、开发沙盒
❌ 不适用：第三方商业网站注册（临时域名常被拉黑，诚实说）、真实账号密码找回、任何生产数据与敏感邮件

## 许可证

MIT
