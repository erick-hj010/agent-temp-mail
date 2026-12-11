---
name: agent-temp-mail
description: Give the agent a disposable email inbox to receive verification codes and magic links. Use when a signup/login/test flow asks for an email address and a code or confirmation link must be received — create an inbox with `new`, use the address, then run `otp` to get the code. Free, no signup, no API key.
---

# agent-temp-mail

A throwaway inbox for the agent: create an address, receive the verification
email, extract the code or magic link. Pure Python stdlib, zero dependencies.

## Commands

Run the bundled script (path relative to this skill directory):

```bash
python3 scripts/tempmail.py new            # create inbox, prints the address
python3 scripts/tempmail.py otp            # block until code/link arrives, print only that
python3 scripts/tempmail.py wait           # block until any mail arrives, print it in full
python3 scripts/tempmail.py address        # print current inbox address
```

Options: `otp|wait --timeout 180 --from <sender-substring> --subject <substring>`;
`new --provider mail.tm|guerrilla|tempmail.plus` to force a provider
(default: try in that order, auto-failover).

## Typical flow

1. `new` → get `something@domain`. Fill it into the signup/test form.
2. `otp --timeout 180` → prints the 4–8 digit code (Chinese/English mails,
   spaced digits like `720 155` handled) and/or the verify/magic link.
3. Enter the code / open the link. Done — the inbox is disposable.

## Providers (all free, no key)

| Provider | Privacy | Notes |
|---|---|---|
| mail.tm | Private account, password-protected | First choice |
| Guerrilla Mail | Session-token inbox | Fallback |
| tempmail.plus | **Public inbox** — anyone who knows the address can read it | Last resort only |

State (address + credentials) is stored in `~/.cache/agent-temp-mail/state.json`
(mode 600), never in the repo.

## Rules

- Mail passes through third-party disposable-mail services. Never use this
  for sensitive mail, password resets of real accounts, or anything you
  would not paste in public.
- Big sites often block disposable domains. If an address is rejected or no
  mail arrives, run `new` again (or force another `--provider`) and retry
  once; if it still fails, tell the user — do not loop forever.
- Codes expire fast: run `otp` right after submitting the form.
- One inbox at a time; `new` replaces the previous state.
