# agent-temp-mail 📬

[中文](README.md) · [日本語](README.ja.md)

**A zero-configuration auth end-to-end test inbox for AI coding agents.**

> ⚠️ For Dev/Staging tests of your own apps only. This does not guarantee bypassing third-party anti-abuse systems (disposable domains are often rejected). Never receive production data or sensitive credentials: the tempmail.plus fallback is a **public inbox**. Use Mailpit/Inbucket for local SMTP flows; use this tool only when hosted senders such as Supabase/Clerk/Resend deliver public email.

When an agent builds signup/login using hosted email delivery from Supabase Auth, Clerk or Resend and runs Playwright or Staging E2E, the flow can stop at “check your email for a code”: local catchers cannot receive public email, so someone has to copy the code manually.

Install this skill and it creates a test inbox, waits for mail, extracts codes, and completes the flow:

```bash
npx skills add erick-hj010/agent-temp-mail
```

Works with skill-capable agents including Muse, Claude Code, Codex, Cursor, Gemini CLI, and OpenCode. Python 3.7+ standard library only; no dependencies, signup, or API key; free.

![Terminal demo (simulated rendering of real CLI text, not a screen recording)](assets/demo.gif)

*The image is a simulation; its rendered text matches real CLI output.*

## Usage

The agent can invoke it, or run it manually:

```bash
python3 scripts/tempmail.py new              # 生成测试邮箱，输出地址
# 把地址填进你自己应用的注册/测试表单
python3 scripts/tempmail.py otp              # 等信，输出验证码（和/或激活链接）
python3 scripts/tempmail.py wait             # block until an unseen mail arrives, print it in full (--fresh re-reads seen)
```

- Extracts Chinese and English codes, including `您的验证码是 483920` and `Your code is 720 155`, and Magic Links. Extraction is heuristic: with no code context it falls back to the first plausible 6-digit number in the body, which may be an order number or other digits — treat the result as a candidate, not a guarantee; if unsure, run `wait --fresh` and check the full text.
- Automatically fails over between two verified free providers: private mail.tm first; public tempmail.plus as fallback, clearly marked `[WARNING: PUBLIC INBOX]`.
- Separate inbox sessions with `--session a` / `--session b`, useful for parallel agent terminals and flows such as “register A → invite B”.
- `--json` provides structured output (argument errors too, as `{"error": ...}` on stdout with exit code 2); supported by `new/otp/wait/address/list/clean`. Only the latest 10 messages are scanned; no pagination.
- `--private-only` disables public-inbox fallback; `otp/wait --fresh` rereads seen mail (old codes are not reread by default); `list` lists messages and `clean` clears session state.
- Inbox credentials stay in local `~/.cache/agent-temp-mail/` (directory mode 700, files 600, atomic writes; `XDG_CACHE_HOME` / `AGENT_TEMP_MAIL_CACHE_DIR` can change the location), never in the repository.
- Errors explain rate limits, rejection, and timeouts with next steps.

## Why not Mailpit?

Mailpit/MailHog are excellent local SMTP catchers and should remain the choice for fully local flows. But when mail is sent by hosted services such as Supabase Auth, Clerk, Resend, or AWS SES, or E2E runs against remote Staging, the message travels over the public internet and local catchers cannot receive it. This skill fills that gap without a Mailosaur or Mailtrap account, card, or API key.

## Provider status (rechecked 2026-12-13)

| Provider | Privacy | Notes |
|---|---|---|
| mail.tm | Private, password-protected account | Preferred; inbox creation takes about 3 seconds |
| tempmail.plus | **Public inbox**; anyone who knows the address can read it | Last resort; CLI warns clearly; test data only |

Guerrilla Mail was removed in v0.2 because its API disconnected intermittently and receiving mail was not verified.

Free providers have no SLA: they may rate-limit, change APIs, or shut down, and senders may reject disposable domains. The script flags timeouts caused by possible domain rejection. Advanced users can set `AGENT_TEMP_MAIL_PROVIDER=mail.tm|tempmail.plus` or add a custom `(name, new_fn, msgs_fn)` tuple to `PROVIDERS` in `scripts/tempmail.py`.

## Suitable / unsuitable uses

✅ Suitable: automated signup/login/auth tests for your own Dev/Staging app, public-email E2E for hosted Auth (Supabase/Clerk/Resend), and development sandboxes.

❌ Unsuitable: signup on third-party commercial sites (disposable domains are often blocked), real-account recovery, production data, or sensitive email.

## License

MIT
