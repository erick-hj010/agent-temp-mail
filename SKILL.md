---
name: agent-temp-mail
description: Zero-config E2E auth testing inbox for AI coding agents. Use when testing your own app's signup/login/email-verification/OTP/password-reset/invite flow in dev/staging (incl. Playwright E2E, temp mail / disposable inbox needs) — especially with hosted auth/senders (Supabase Auth, Clerk, Resend) or remote staging E2E where local SMTP catchers (Mailpit/MailHog) cannot intercept public mail. Not for third-party site registration, real-account recovery, or production mail. Create a disposable test inbox with `new`, submit the address to your own test form, then run `otp` to extract the verification code or magic link. Free, no signup, no API key.
---

# agent-temp-mail

A zero-config disposable test inbox so the agent can run the
email-verification step of its own auth flow end to end. Pure Python
stdlib, zero dependencies.

Scope: testing your own app in dev/staging only. Never receive production
data or sensitive credentials here; no guarantee against third-party
anti-abuse systems (many senders reject disposable domains outright).

## Commands

Locate the script from this file's absolute path: let `SKILL_DIR` be the
directory containing the SKILL.md you just read, and always call
`python3 "$SKILL_DIR/scripts/tempmail.py"` — do not assume the current
working directory is the skill directory.

```bash
python3 "$SKILL_DIR/scripts/tempmail.py" new      # create test inbox, prints the address
python3 "$SKILL_DIR/scripts/tempmail.py" otp      # block until code/link arrives, print only that
python3 "$SKILL_DIR/scripts/tempmail.py" wait     # block until an unseen mail arrives, print it in full (--fresh re-reads seen)
python3 "$SKILL_DIR/scripts/tempmail.py" address  # print current inbox address
python3 "$SKILL_DIR/scripts/tempmail.py" list     # list inbox mail (metadata)
python3 "$SKILL_DIR/scripts/tempmail.py" clean    # delete this session's saved state
```

Options:
- `--session <id>` (alias `--id`) on every command: named inbox sessions,
  each with its own state — use separate sessions for parallel agents or
  multi-account flows (register A → invite B). Default session unchanged.
- `--json` on every command: structured output for stable parsing.
- `otp|wait --timeout 180 --from <sender-substring> --subject <substring>`
- `new --provider mail.tm|tempmail.plus` to force a provider (default:
  mail.tm first, auto-failover; failover reason is reported).
  `new --private-only` never falls back to the public inbox.
  Env `AGENT_TEMP_MAIL_PROVIDER` forces a provider too.
- `otp|wait --fresh` re-reads already-seen mail (by default seen mail ids
  persist, so a second run will not return the old code).
- `--from` matches the sender **address** substring only, not display name.
- Mind your shell tool's own timeout: `--timeout 180` needs a tool timeout
  above that, or lower `--timeout` and re-run.
- `--json` errors are structured too: `{"error": ...}` on stdout (runtime errors exit 1, argument errors exit 2). Only the latest 10 messages are scanned; no pagination.

## Typical flow

1. `new --json` → get `address`. Submit it to your own app's test form.
2. `otp --timeout 180 --json` → `code` (4–8 digits, Chinese/English mails,
   spaced digits like `720 155` handled) and/or verify/magic `link`.
3. Enter the code / open the link. Done — the inbox is disposable.

Extraction is heuristic: if no code context matches, it falls back to the
first plausible 6-digit number in the body, which can be an order number or
other digits — the result is a candidate, not a guarantee. If the code is
rejected or looks off, run `wait --fresh` and check the full text.

## Providers (both free, no key, verified end to end)

| Provider | Privacy | Notes |
|---|---|---|
| mail.tm | Private account, password-protected | First choice |
| tempmail.plus | **Public inbox** — anyone who knows the address can read it | Last resort; CLI prints `[WARNING: PUBLIC INBOX]` |

State (address + credentials) is stored per session in
`~/.cache/agent-temp-mail/` (dir 700, file 600; `XDG_CACHE_HOME` /
`AGENT_TEMP_MAIL_CACHE_DIR` override), never in the repo. Python 3.7+.

## Rules

- Test data only. Mail passes through third-party disposable-mail
  services; the fallback inbox is public. Never use for production data,
  real-account password resets, or sensitive credentials.
- If no mail arrives, read the timeout hint: hosted senders often bounce
  disposable domains. Run `new` again (or force the other `--provider`)
  and resend once; if it still fails, tell the user — do not loop forever.
  If the hint says mail arrived but did not match, run `wait --fresh` to
  inspect the full text instead of resending.
- Codes expire fast: run `otp` right after submitting the form.
- Pure-local mail flow? A local catcher (Mailpit/MailHog) is better; this
  skill is for public-mail paths (hosted auth/senders, remote staging).
