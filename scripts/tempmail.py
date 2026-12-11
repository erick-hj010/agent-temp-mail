#!/usr/bin/env python3
"""agent-temp-mail: zero-config E2E auth testing inbox for AI coding agents.

Creates a disposable test inbox so an agent can run the email-verification
step of its own signup/login flow (Supabase Auth / Clerk / Resend / staging
E2E) end to end, then extracts the verification code or magic link.

Zero dependencies (Python stdlib only). Providers: mail.tm (private,
password-protected, first choice) and tempmail.plus (PUBLIC inbox, last
resort) -- both free, no signup, no API key. Auto-failover on `new`.

For testing your own app's dev/staging auth flow only. Not for receiving
production data or sensitive credentials, and no guarantee against any
third party's anti-abuse systems (many senders reject disposable domains).
"""
import argparse, json, os, re, secrets, socket, string, sys, time
import urllib.request, urllib.parse, urllib.error

CACHE = os.path.join(os.path.expanduser("~/.cache"), "agent-temp-mail")
UA = {"User-Agent": "Mozilla/5.0 (agent-temp-mail)", "Accept": "application/json",
      "Accept-Encoding": "identity"}
PUBLIC_PROVIDERS = {"tempmail.plus"}

def state_path(session):
    # Default session keeps the v0.1 path for backward compatibility.
    if not session or session == "default":
        return os.path.join(CACHE, "state.json")
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session)
    return os.path.join(CACHE, f"state-{safe}.json")

def save_state(st, session=None):
    os.makedirs(CACHE, exist_ok=True)
    path = state_path(session if session is not None else st.get("session"))
    with open(path, "w") as f: json.dump(st, f)
    os.chmod(path, 0o600)

def load_state(session):
    path = state_path(session)
    if not os.path.exists(path):
        sys.exit(f"no inbox yet for session '{session or 'default'}': run `new` first")
    with open(path) as f: return json.load(f)

def describe_error(e):
    """Turn a raw exception into an actionable hint."""
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429:
            return (f"HTTP 429 rate-limited by provider -- wait a minute and retry, "
                    f"or force the other provider with --provider")
        if e.code in (401, 403):
            return (f"HTTP {e.code} provider refused the request (blocked IP / changed API?) "
                    f"-- retry, or force the other provider with --provider")
        if e.code >= 500:
            return f"HTTP {e.code} provider server error -- retry shortly or switch provider"
        return f"HTTP {e.code} from provider"
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "request timed out -- provider slow/down or network issue; retry or switch provider"
    if isinstance(e, urllib.error.URLError):
        return f"network error ({e.reason}) -- check connectivity; provider may be down"
    return f"{type(e).__name__}: {e}"

def http(method, url, data=None, headers=None, timeout=25):
    h = dict(UA)
    if headers: h.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    last = None
    for attempt in range(3):  # some providers drop connections intermittently
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError:
            raise
        except Exception as e:
            last = e; time.sleep(1 + attempt)
    else:
        raise last
    try: return json.loads(raw)
    except Exception: return raw

def rand_name(n=12):
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(n))

# ---------- providers: each returns state dict; messages(state) -> list of
# {id, from, subject, text} newest first ----------
# Custom source extension point: set AGENT_TEMP_MAIL_PROVIDER to force a
# provider name (same as --provider). A self-hosted source can be added by
# appending a (name, new_fn, msgs_fn) tuple to PROVIDERS below; see README.

def new_mailtm():
    domains = http("GET", "https://api.mail.tm/domains")
    domain = next(d["domain"] for d in domains if d.get("isActive"))
    addr = f"{rand_name()}@{domain}"
    pw = secrets.token_urlsafe(18)
    http("POST", "https://api.mail.tm/accounts", {"address": addr, "password": pw})
    tok = http("POST", "https://api.mail.tm/token",
               {"address": addr, "password": pw})["token"]
    return {"provider": "mail.tm", "address": addr, "password": pw, "token": tok}

def msgs_mailtm(st):
    try:
        lst = http("GET", "https://api.mail.tm/messages",
                   headers={"Authorization": f"Bearer {st['token']}"})
    except urllib.error.HTTPError as e:
        if e.code != 401: raise
        st["token"] = http("POST", "https://api.mail.tm/token",
                           {"address": st["address"], "password": st["password"]})["token"]
        save_state(st)
        lst = http("GET", "https://api.mail.tm/messages",
                   headers={"Authorization": f"Bearer {st['token']}"})
    out = []
    for m in lst[:10]:
        d = http("GET", f"https://api.mail.tm/messages/{m['id']}",
                 headers={"Authorization": f"Bearer {st['token']}"})
        text = d.get("text") or re.sub(r"<[^>]+>", " ", " ".join(d.get("html") or []))
        out.append({"id": m["id"], "from": (m.get("from") or {}).get("address", ""),
                    "subject": m.get("subject", ""), "text": text or ""})
    return out

def new_tempmailplus():
    # Public inbox: anyone who knows the address can read it. Last resort.
    return {"provider": "tempmail.plus", "address": f"{rand_name(14)}@mailto.plus"}

def msgs_tempmailplus(st):
    q = urllib.parse.urlencode({"email": st["address"], "first_id": 0})
    r = http("GET", f"https://tempmail.plus/api/mails?{q}")
    out = []
    for m in (r.get("mail_list") or [])[:10]:
        d = http("GET", f"https://tempmail.plus/api/mails/{m['mail_id']}?{q}")
        body = d.get("text") or re.sub(r"<[^>]+>", " ", d.get("html") or "")
        out.append({"id": str(m["mail_id"]), "from": m.get("from_mail", ""),
                    "subject": m.get("subject", ""), "text": body})
    return out

PROVIDERS = [("mail.tm", new_mailtm, msgs_mailtm),
             ("tempmail.plus", new_tempmailplus, msgs_tempmailplus)]

def messages(st):
    for name, _, fn in PROVIDERS:
        if name == st["provider"]: return fn(st)
    sys.exit(f"unknown provider {st['provider']} (removed in v0.2? run `new` for a fresh inbox)")

# ---------- OTP / link extraction ----------
CODE_CTX = re.compile(
    r"(?:验证码|校验码|动态码|确认码|code|otp|pin|verification|passcode)"
    r"[^0-9]{0,24}?(\d(?:[ \-]?\d){3,7})", re.I)
LINK_CTX = re.compile(
    r"https?://[^\s\"'<>]+(?:verify|confirm|activate|magic|login|auth|token)[^\s\"'<>]*", re.I)

def extract(text):
    m = CODE_CTX.search(text)
    code = re.sub(r"[ \-]", "", m.group(1)) if m else None
    if not code:
        m = re.search(r"(?<![\d])(\d{6})(?![\d])", text)
        code = m.group(1) if m else None
    link = LINK_CTX.search(text)
    return code, (link.group(0).rstrip(").,") if link else None)

# ---------- commands ----------
def emit(args, payload, human_lines):
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False))
    else:
        for line in human_lines: print(line)

def cmd_new(args):
    forced = args.provider or os.environ.get("AGENT_TEMP_MAIL_PROVIDER") or None
    order = PROVIDERS
    if forced:
        order = [p for p in PROVIDERS if p[0] == forced] or \
            sys.exit(f"bad provider '{forced}' (choices: mail.tm, tempmail.plus)")
    errs = []
    for name, fn, _ in order:
        try:
            st = fn()
            st["session"] = args.session or "default"
            save_state(st, args.session)
            public = name in PUBLIC_PROVIDERS
            payload = {"address": st["address"], "provider": name,
                       "session": st["session"], "public": public}
            if public:
                payload["warning"] = ("PUBLIC INBOX: anyone who knows this address "
                                      "can read its mail; never send sensitive data")
            emit(args, payload, [st["address"]])
            print(f"provider: {name}  session: {st['session']}", file=sys.stderr)
            if public:
                print("[WARNING: PUBLIC INBOX] anyone who knows this address can "
                      "read its mail -- test data only, nothing sensitive",
                      file=sys.stderr)
            return
        except Exception as e:
            errs.append(f"{name}: {describe_error(e)}")
    sys.exit("all providers failed:\n" + "\n".join(errs) +
             "\nFree providers have no SLA; retry in a few minutes.")

def poll(args, want_otp):
    st = load_state(args.session)
    seen = set()
    deadline = time.time() + args.timeout
    while True:
        try: msgs = messages(st)
        except Exception as e:
            print(f"poll error: {describe_error(e)}", file=sys.stderr); msgs = []
        for m in msgs:
            if m["id"] in seen: continue
            seen.add(m["id"])
            if args.from_ and args.from_.lower() not in m["from"].lower(): continue
            if args.subject and args.subject.lower() not in m["subject"].lower(): continue
            code, link = extract(m["subject"] + "\n" + m["text"])
            if want_otp:
                if code or link:
                    emit(args,
                         {"code": code, "link": link, "from": m["from"],
                          "subject": m["subject"], "address": st["address"],
                          "provider": st["provider"]},
                         [x for x in (code, link) if x])
                    return
                continue
            emit(args,
                 {"from": m["from"], "subject": m["subject"], "text": m["text"].strip(),
                  "address": st["address"], "provider": st["provider"]},
                 [f"From: {m['from']}\nSubject: {m['subject']}\n\n{m['text'].strip()}"])
            return
        if time.time() >= deadline:
            sys.exit(
                f"timeout after {args.timeout}s, no matching mail for {st['address']}.\n"
                "Possible causes: (1) the sender rejected/bounced this disposable "
                "domain -- common with hosted senders protecting deliverability; "
                "run `new` (try --provider tempmail.plus) and resend. "
                "(2) mail still in transit -- rerun with a longer --timeout. "
                "(3) provider outage -- check with `address`, then `new` again.")
        time.sleep(args.interval)

def add_common(p):
    p.add_argument("--session", "--id", dest="session", default=None,
                   help="named inbox session (default: 'default'); "
                        "each session keeps its own inbox state")
    p.add_argument("--json", action="store_true", help="structured JSON output")

def main():
    p = argparse.ArgumentParser(prog="tempmail", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="create inbox, print address")
    n.add_argument("--provider", choices=[x[0] for x in PROVIDERS],
                   help="force a provider (default: mail.tm, failover to tempmail.plus)")
    add_common(n)
    for name, help_ in [("wait", "block until a mail arrives, print it"),
                        ("otp", "block until a code/link arrives, print only that")]:
        w = sub.add_parser(name, help=help_)
        w.add_argument("--timeout", type=int, default=180)
        w.add_argument("--interval", type=int, default=5)
        w.add_argument("--from", dest="from_", default="")
        w.add_argument("--subject", default="")
        add_common(w)
    a = sub.add_parser("address", help="print current inbox address")
    add_common(a)
    args = p.parse_args()
    if args.cmd == "new": cmd_new(args)
    elif args.cmd == "address":
        st = load_state(args.session)
        emit(args, {"address": st["address"], "provider": st["provider"],
                    "session": st.get("session", "default"),
                    "public": st["provider"] in PUBLIC_PROVIDERS},
             [st["address"]])
    elif args.cmd == "wait": poll(args, False)
    elif args.cmd == "otp": poll(args, True)

if __name__ == "__main__":
    main()
