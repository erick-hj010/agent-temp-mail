---
name: agent-temp-mail
description: Zero-config E2E auth testing inbox for AI coding agents. Use when testing your own app's signup/login/email-verification flow in dev/staging — especially with hosted auth/senders (Supabase Auth, Clerk, Resend) or remote staging E2E where local SMTP catchers (Mailpit/MailHog) cannot intercept public mail. Create a disposable test inbox with `new`, submit the address to your own test form, then run `otp` to extract the verification code or magic link. Free, no signup, no API key.
---

# agent-temp-mail

A zero-config disposable test inbox so the agent can run the
email-verification step of its own auth flow end to end. Pure Python
stdlib, zero dependencies.

Scope: testing your own app in dev/staging only. Never receive production
data or sensitive credentials here; no guarantee against third-party
anti-abuse systems (many senders reject disposable domains outright).

## Commands

Run the bundled script (path relative to this skill directory):

```bash
python3 scripts/tempmail.py new            # create test inbox, prints the address
python3 scripts/tempmail.py otp            # block until code/link arrives, print only that
python3 scripts/tempmail.py wait           # block until any mail arrives, print it in full
python3 scripts/tempmail.py address        # print current inbox address
```

Options:
- `--session <id>` (alias `--id`) on every command: named inbox sessions,
  each with its own state — use separate sessions for parallel agents or
  multi-account flows (register A → invite B). Default session unchanged.
- `--json` on every command: structured output for stable parsing.
- `otp|wait --timeout 180 --from <sender-substring> --subject <substring>`
- `new --provider mail.tm|tempmail.plus` to force a provider (default:
  mail.tm first, auto-failover). Env `AGENT_TEMP_MAIL_PROVIDER` does the same.

## Typical flow

1. `new --json` → get `address`. Submit it to your own app's test form.
2. `otp --timeout 180 --json` → `code` (4–8 digits, Chinese/English mails,
   spaced digits like `720 155` handled) and/or verify/magic `link`.
3. Enter the code / open the link. Done — the inbox is disposable.

## Providers (both free, no key, verified end to end)

| Provider | Privacy | Notes |
|---|---|---|
| mail.tm | Private account, password-protected | First choice |
| tempmail.plus | **Public inbox** — anyone who knows the address can read it | Last resort; CLI prints `[WARNING: PUBLIC INBOX]` |

State (address + credentials) is stored per session in
`~/.cache/agent-temp-mail/` (mode 600), never in the repo.

## Rules

- Test data only. Mail passes through third-party disposable-mail
  services; the fallback inbox is public. Never use for production data,
  real-account password resets, or sensitive credentials.
- If no mail arrives, read the timeout hint: hosted senders often bounce
  disposable domains. Run `new` again (or force the other `--provider`)
  and resend once; if it still fails, tell the user — do not loop forever.
- Codes expire fast: run `otp` right after submitting the form.
- Pure-local mail flow? A local catcher (Mailpit/MailHog) is better; this
  skill is for public-mail paths (hosted auth/senders, remote staging).
