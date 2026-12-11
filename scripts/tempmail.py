#!/usr/bin/env python3
"""agent-temp-mail: disposable inbox + OTP extraction for AI agents.
Zero dependencies (Python stdlib only). Providers: mail.tm, Guerrilla Mail,
tempmail.plus -- all free, no signup, no API key. Auto-failover on `new`.
"""
import argparse, json, os, re, secrets, string, sys, time
import urllib.request, urllib.parse, urllib.error

CACHE = os.path.join(os.path.expanduser("~/.cache"), "agent-temp-mail")
STATE = os.path.join(CACHE, "state.json")
UA = {"User-Agent": "Mozilla/5.0 (agent-temp-mail)", "Accept": "application/json",
      "Accept-Encoding": "identity"}

def http(method, url, data=None, headers=None, form=False, timeout=25):
    h = dict(UA)
    if headers: h.update(headers)
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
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

def save_state(st):
    os.makedirs(CACHE, exist_ok=True)
    with open(STATE, "w") as f: json.dump(st, f)
    os.chmod(STATE, 0o600)

def load_state():
    if not os.path.exists(STATE):
        sys.exit("no inbox yet: run `new` first")
    with open(STATE) as f: return json.load(f)

def rand_name(n=12):
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(n))

# ---------- providers: each returns state dict; messages(state) -> list of
# {id, from, subject, text} newest first ----------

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

def new_guerrilla():
    r = http("GET", "https://api.guerrillamail.com/ajax.php?f=get_email_address&lang=en")
    return {"provider": "guerrilla", "address": r["email_addr"], "sid_token": r["sid_token"]}

def msgs_guerrilla(st):
    q = urllib.parse.urlencode({"f": "check_email", "seq": 0, "sid_token": st["sid_token"]})
    r = http("GET", f"https://api.guerrillamail.com/ajax.php?{q}")
    if r.get("sid_token") and r["sid_token"] != st["sid_token"]:
        st["sid_token"] = r["sid_token"]; save_state(st)  # token rotates per call
    out = []
    for m in (r.get("list") or [])[:10]:
        if m.get("mail_from") == "no-reply@guerrillamail.com":
            continue  # welcome mail
        q2 = urllib.parse.urlencode({"f": "fetch_email", "email_id": m["mail_id"],
                                     "sid_token": st["sid_token"]})
        d = http("GET", f"https://api.guerrillamail.com/ajax.php?{q2}")
        body = d.get("mail_body") or m.get("mail_excerpt") or ""
        out.append({"id": str(m["mail_id"]), "from": m.get("mail_from", ""),
                    "subject": m.get("mail_subject", ""),
                    "text": re.sub(r"<[^>]+>", " ", body)})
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
             ("guerrilla", new_guerrilla, msgs_guerrilla),
             ("tempmail.plus", new_tempmailplus, msgs_tempmailplus)]

def messages(st):
    for name, _, fn in PROVIDERS:
        if name == st["provider"]: return fn(st)
    sys.exit(f"unknown provider {st['provider']}")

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
def cmd_new(args):
    order = PROVIDERS
    if args.provider:
        order = [p for p in PROVIDERS if p[0] == args.provider] or sys.exit("bad provider")
    errs = []
    for name, fn, _ in order:
        try:
            st = fn(); save_state(st)
            print(st["address"])
            print(f"provider: {name}", file=sys.stderr)
            return
        except Exception as e:
            errs.append(f"{name}: {e}")
    sys.exit("all providers failed:\n" + "\n".join(errs))

def poll(args, want_otp):
    st = load_state()
    seen = set()
    deadline = time.time() + args.timeout
    while True:
        try: msgs = messages(st)
        except Exception as e:
            print(f"poll error: {e}", file=sys.stderr); msgs = []
        for m in msgs:
            if m["id"] in seen: continue
            seen.add(m["id"])
            if args.from_ and args.from_.lower() not in m["from"].lower(): continue
            if args.subject and args.subject.lower() not in m["subject"].lower(): continue
            code, link = extract(m["subject"] + "\n" + m["text"])
            if want_otp:
                if code or link:
                    if code: print(code)
                    if link: print(link)
                    return
                continue
            print(f"From: {m['from']}\nSubject: {m['subject']}\n\n{m['text'].strip()}")
            return
        if time.time() >= deadline:
            sys.exit(f"timeout after {args.timeout}s, no matching mail")
        time.sleep(args.interval)

def main():
    p = argparse.ArgumentParser(prog="tempmail", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="create inbox, print address")
    n.add_argument("--provider", choices=[x[0] for x in PROVIDERS])
    for name, help_ in [("wait", "block until a mail arrives, print it"),
                        ("otp", "block until a code/link arrives, print only that")]:
        w = sub.add_parser(name, help=help_)
        w.add_argument("--timeout", type=int, default=180)
        w.add_argument("--interval", type=int, default=5)
        w.add_argument("--from", dest="from_", default="")
        w.add_argument("--subject", default="")
    sub.add_parser("address", help="print current inbox address")
    args = p.parse_args()
    if args.cmd == "new": cmd_new(args)
    elif args.cmd == "address": print(load_state()["address"])
    elif args.cmd == "wait": poll(args, False)
    elif args.cmd == "otp": poll(args, True)

if __name__ == "__main__":
    main()
