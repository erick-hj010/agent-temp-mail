#!/usr/bin/env python3
"""agent-temp-mail: zero-config E2E auth testing inbox for AI coding agents.

Creates a disposable test inbox so an agent can run the email-verification
step of its own signup/login flow (Supabase Auth / Clerk / Resend / staging
E2E) end to end, then extracts the verification code or magic link.

Zero dependencies (Python 3.7+ stdlib only). Providers: mail.tm (private,
password-protected, first choice) and tempmail.plus (PUBLIC inbox, last
resort) -- both free, no signup, no API key. Auto-failover on `new`
(disable with --private-only).

For testing your own app's dev/staging auth flow only. Not for receiving
production data or sensitive credentials, and no guarantee against any
third party's anti-abuse systems (many senders reject disposable domains).
"""
import argparse, hashlib, html as html_mod, json, os, re, secrets, socket
import string, sys, tempfile, time
import urllib.request, urllib.parse, urllib.error
from html.parser import HTMLParser
from contextvars import ContextVar

_cache_base = os.environ.get("AGENT_TEMP_MAIL_CACHE_DIR") or os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"),
    "agent-temp-mail")
CACHE = _cache_base
UA = {"User-Agent": "Mozilla/5.0 (agent-temp-mail)", "Accept": "application/json",
      "Accept-Encoding": "identity"}
PUBLIC_PROVIDERS = {"tempmail.plus"}
POLL_END = ContextVar("poll_end", default=None)
ARGS = None  # set in main(); used for --json error output


def fail(msg):
    """Exit 1; under --json emit a structured error on stdout instead."""
    if ARGS is not None and getattr(ARGS, "json", False):
        print(json.dumps({"error": msg}, ensure_ascii=False))
        sys.exit(1)
    sys.exit(msg)


def state_path(session):
    # Default session keeps the v0.1 path for backward compatibility.
    if not session or session == "default":
        return os.path.join(CACHE, "state.json")
    if re.fullmatch(r"[A-Za-z0-9_.-]+", session):
        return os.path.join(CACHE, f"state-{session}.json")
    # Escaped sessions live apart under their full hash: the old
    # sanitize+8-hex scheme let "a/b" collide with the literal session
    # "a_b-<sha256('a/b')[:8]>". Pre-existing special-character sessions
    # must run `new` again (their old state file is not migrated).
    return os.path.join(CACHE, "escaped-sessions",
                        hashlib.sha256(session.encode()).hexdigest() + ".json")


def save_state(st, session=None):
    os.makedirs(CACHE, mode=0o700, exist_ok=True)
    os.chmod(CACHE, 0o700)
    path = state_path(session if session is not None else st.get("session"))
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(path), prefix=".state-",
                                     delete=False) as f:
        os.chmod(f.name, 0o600)
        json.dump(st, f)
        tmp = f.name
    os.replace(tmp, path)


def load_state(session):
    path = state_path(session)
    if not os.path.exists(path):
        fail(f"no inbox yet for session '{session or 'default'}': run `new` first")
    try:
        with open(path) as f:
            st = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):
        fail(f"state file {path} is corrupt (not valid JSON): run `new` to recreate the inbox")
    except OSError as error:
        fail(f"cannot read state file {path}: {error}")
    if not isinstance(st, dict) or not isinstance(st.get("provider"), str):
        fail(f"invalid state in {path}: expected an object with provider")
    if st["provider"] not in {name for name, _, _ in PROVIDERS}:
        fail(f"state provider '{st['provider']}' is not supported by this version "
             f"(removed source?): run `new` for a fresh inbox")
    required = ["address"]
    if st["provider"] == "mail.tm":
        required.extend(["password", "token"])
    history = st.get("seen_ids", [])
    if (any(not isinstance(st.get(field), str) or not st[field] for field in required)
            or not isinstance(history, list) or not all(isinstance(item, str) for item in history)
            or st.get("session", "default") != (session or "default")):
        fail(f"invalid or mismatched state in {path}: run `new` to recreate it")
    return st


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


def budget(seconds):
    deadline = POLL_END.get()
    if deadline is None:
        return seconds
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("poll deadline reached")
    return min(seconds, remaining)


def http(method, url, data=None, headers=None, timeout=25):
    h = dict(UA)
    if headers: h.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    for attempt in range(3):  # some providers drop connections intermittently
        request_timeout = budget(timeout)
        try:
            with urllib.request.urlopen(req, timeout=request_timeout) as r:
                raw = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if (e.code != 429 or attempt == 2 or (e.headers and e.headers.get("Retry-After"))):
                raise
            e.close()
            time.sleep(budget(2 * (attempt + 1)))
        except OSError:
            if method != "GET" or attempt == 2:
                raise
            time.sleep(budget(1 + attempt))
    try: return json.loads(raw)
    except Exception: return raw


def expect_dict(r, what):
    if not isinstance(r, dict):
        raise ValueError(f"{what}: provider returned non-JSON response "
                         f"({str(r)[:80]!r}) -- API changed or blocked?")
    return r


def rand_name(n=12):
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(n))


class _TextExtractor(HTMLParser):
    """Strip tags but keep <a href> targets; drop <style>/<script> bodies."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links, self._skip = [], [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1
        elif tag == "a":
            href = dict(attrs).get("href")
            if href: self.links.append(href)
        elif tag in ("br", "p", "div", "tr"):
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in ("style", "script") and self._skip:
            self._skip -= 1
    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html):
    if not html:
        return ""
    p = _TextExtractor()
    try:
        p.feed(html)
    except Exception:
        return html_mod.unescape(re.sub(r"<[^>]+>", " ", html))
    text = " ".join("".join(p.parts).split())
    if p.links:
        text += "\n" + "\n".join(p.links)
    return text


# ---------- providers: each returns state dict; messages(state, prefilter)
# -> list of {id, from, subject, text} newest first. prefilter(meta)->bool
# is applied at list stage so filtered-out mail bodies are never fetched. --
# Custom source extension point: set AGENT_TEMP_MAIL_PROVIDER to force a
# provider name (same as --provider). A self-hosted source can be added by
# appending a (name, new_fn, msgs_fn) tuple to PROVIDERS below; see README.

def new_mailtm():
    domains = http("GET", "https://api.mail.tm/domains")
    if isinstance(domains, dict):  # hydra-style wrapper on some deployments
        domains = domains.get("hydra:member") or []
    domain = next(d["domain"] for d in domains
                  if d.get("isActive") and not d.get("isPrivate"))
    addr = f"{rand_name()}@{domain}"
    pw = secrets.token_urlsafe(18)
    http("POST", "https://api.mail.tm/accounts", {"address": addr, "password": pw})
    tok = expect_dict(http("POST", "https://api.mail.tm/token",
                           {"address": addr, "password": pw}), "mail.tm token")["token"]
    return {"provider": "mail.tm", "address": addr, "password": pw, "token": tok}


def msgs_mailtm(st, prefilter=None):
    def _list():
        return http("GET", "https://api.mail.tm/messages",
                    headers={"Authorization": f"Bearer {st['token']}"})
    try:
        lst = _list()
    except urllib.error.HTTPError as e:
        if e.code != 401: raise
        st["token"] = expect_dict(http("POST", "https://api.mail.tm/token",
                                       {"address": st["address"],
                                        "password": st["password"]}),
                                  "mail.tm token")["token"]
        save_state(st)
        lst = _list()
    if isinstance(lst, dict):
        lst = lst.get("hydra:member")
    if not isinstance(lst, list):
        raise ValueError("mail.tm: invalid message list")
    out = []
    for m in lst[:10]:
        meta = {"id": m["id"], "from": (m.get("from") or {}).get("address", ""),
                "subject": m.get("subject", "")}
        if prefilter and not prefilter(meta):
            continue
        d = expect_dict(http("GET", f"https://api.mail.tm/messages/{m['id']}",
                             headers={"Authorization": f"Bearer {st['token']}"}),
                        "mail.tm message")
        text = d.get("text") or html_to_text(" ".join(d.get("html") or []))
        out.append({**meta, "text": text or ""})
    return out


def new_tempmailplus():
    # Public inbox: anyone who knows the address can read it. Last resort.
    # Probe the API for real so failover failure is detectable, not assumed.
    addr = f"{rand_name(14)}@mailto.plus"
    q = urllib.parse.urlencode({"email": addr, "first_id": 0})
    r = expect_dict(http("GET", f"https://tempmail.plus/api/mails?{q}"),
                    "tempmail.plus probe")
    if r.get("result") is False:
        raise ValueError(f"tempmail.plus probe rejected the inbox: {str(r)[:120]}")
    return {"provider": "tempmail.plus", "address": addr}


def msgs_tempmailplus(st, prefilter=None):
    q = urllib.parse.urlencode({"email": st["address"], "first_id": 0})
    r = expect_dict(http("GET", f"https://tempmail.plus/api/mails?{q}"),
                    "tempmail.plus list")
    out = []
    if r.get("result") is False or not isinstance(r.get("mail_list"), list):
        raise ValueError("tempmail.plus: rejected or invalid message list")
    for m in r["mail_list"][:10]:
        meta = {"id": str(m["mail_id"]), "from": m.get("from_mail", ""),
                "subject": m.get("subject", "")}
        if prefilter and not prefilter(meta):
            continue
        d = expect_dict(http("GET", f"https://tempmail.plus/api/mails/{m['mail_id']}?{q}"),
                        "tempmail.plus message")
        if d.get("result") is False:
            raise ValueError("tempmail.plus message: provider reported result=false")
        body = d.get("text") or html_to_text(d.get("html") or "")
        out.append({**meta, "text": body})
    return out


PROVIDERS = [("mail.tm", new_mailtm, msgs_mailtm),
             ("tempmail.plus", new_tempmailplus, msgs_tempmailplus)]


def messages(st, prefilter=None):
    for name, _, fn in PROVIDERS:
        if name == st["provider"]: return fn(st, prefilter)
    fail(f"unknown provider {st['provider']} (removed in v0.2? run `new` for a fresh inbox)")


# ---------- OTP / link extraction ----------
CODE_CTX = re.compile(
    r"(?:验证码|校验码|动态码|确认码|code|otp|pin|verification|passcode)"
    r"[^0-9#]{0,24}?(?<!#)(\d(?:[ \-]?\d){3,7})(?![ \-]?\d)", re.I)
LINK_CTX = re.compile(
    r"https?://[^\s\"'<>]+(?:verify|confirm|activate|magic|login|auth|token|"
    r"reset-password|signin|invite|callback|password)[^\s\"'<>]*", re.I)
STATIC_EXT = re.compile(r"\.(?:png|jpe?g|gif|svg|css|js|ico|woff2?)(?:\?|$)", re.I)


def extract(text):
    m = CODE_CTX.search(text)
    code = re.sub(r"[ \-]", "", m.group(1)) if m else None
    if code and re.fullmatch(r"(?:19|20)\d{6}", code):  # YYYYMMDD date, not a code
        code = None
    if not code:
        for m in re.finditer(r"(?<![\d#])(\d{6})(?![\d])", text):
            if not re.fullmatch(r"(?:19|20)\d{4}", m.group(1)[:6]) or \
               not re.match(r"(?:19|20)\d{2}[-/]", text[m.start():m.start() + 8]):
                code = m.group(1); break
    link = None
    for m in LINK_CTX.finditer(text):
        cand = m.group(0).rstrip(").,")
        if not STATIC_EXT.search(cand):
            link = cand; break
    return code, link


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
        order = [p for p in PROVIDERS if p[0] == forced]
        if not order:
            fail(f"bad provider '{forced}' (choices: "
                 f"{', '.join(x[0] for x in PROVIDERS)})")
    if getattr(args, "private_only", False):
        order = [p for p in order if p[0] not in PUBLIC_PROVIDERS]
        if not order:
            fail("--private-only excludes the forced public provider; drop one of them")
    errs = []
    for name, fn, _ in order:
        try:
            st = fn()
            st["session"] = args.session or "default"
            st["seen_ids"] = []
            save_state(st, args.session)
            public = name in PUBLIC_PROVIDERS
            payload = {"address": st["address"], "provider": name,
                       "session": st["session"], "public": public}
            if errs:
                payload["failover_reason"] = "; ".join(errs)
            if public:
                payload["warning"] = ("PUBLIC INBOX: anyone who knows this address "
                                      "can read its mail; never send sensitive data")
            emit(args, payload, [st["address"]])
            if not args.json:
                if errs:
                    print(f"note: fell back after failure -- {'; '.join(errs)}",
                          file=sys.stderr)
                print(f"provider: {name}  session: {st['session']}", file=sys.stderr)
                if public:
                    print("[WARNING: PUBLIC INBOX] anyone who knows this address can "
                          "read its mail -- test data only, nothing sensitive",
                          file=sys.stderr)
            return
        except Exception as e:
            errs.append(f"{name}: {describe_error(e)}")
    fail("all providers failed:\n" + "\n".join(errs) +
         "\nFree providers have no SLA; retry in a few minutes.")


def poll(args, want_otp):
    token = POLL_END.set(time.monotonic() + args.timeout)
    try:
        return poll_until_deadline(args, want_otp)
    finally:
        POLL_END.reset(token)


def poll_until_deadline(args, want_otp):
    st = load_state(args.session)
    seen_order = [] if args.fresh else list(dict.fromkeys(st.get("seen_ids") or []))
    history = set(seen_order)
    seen = set(history)
    observed = set()
    last_error = None
    deadline = POLL_END.get()

    def prefilter(meta):
        if meta["id"] not in history:
            observed.add(meta["id"])
        if meta["id"] in seen: return False
        if args.from_ and args.from_.lower() not in meta["from"].lower(): return False
        if args.subject and args.subject.lower() not in meta["subject"].lower(): return False
        return True

    while time.monotonic() < deadline:
        try:
            msgs = messages(st, prefilter)
            last_error = None
        except Exception as e:
            last_error = describe_error(e)
            if isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500:
                fail(f"poll failed: {last_error}")
            print(f"poll error: {last_error}", file=sys.stderr)
            msgs = []
        if time.monotonic() >= deadline:
            break
        for m in msgs:
            if m["id"] not in seen:
                seen_order.append(m["id"])
            seen.add(m["id"])
            code, link = extract(m["subject"] + "\n" + m["text"])
            base = {"address": st["address"], "provider": st["provider"],
                    "session": st.get("session", "default"),
                    "public": st["provider"] in PUBLIC_PROVIDERS}
            if want_otp:
                if code or link:
                    st["seen_ids"] = seen_order[-50:]; save_state(st)
                    emit(args,
                         {"code": code, "link": link, "from": m["from"],
                          "subject": m["subject"], **base},
                         [x for x in (code, link) if x])
                    return
                continue
            st["seen_ids"] = seen_order[-50:]; save_state(st)
            emit(args,
                 {"from": m["from"], "subject": m["subject"],
                  "text": m["text"].strip(), **base},
                 [f"From: {m['from']}\nSubject: {m['subject']}\n\n{m['text'].strip()}"])
            return
        time.sleep(max(0, min(args.interval, deadline - time.monotonic())))
    if observed:
        fail(f"timeout after {args.timeout}s: {len(observed)} mail(s) arrived for "
             f"{st['address']} but none matched the filters/extraction. "
             f"Run `wait` (add --fresh to include already-seen mail) to "
             f"inspect, or loosen --from/--subject.")
    detail = f"\nLast poll error: {last_error}" if last_error else ""
    fail(
        f"timeout after {args.timeout}s, no matching mail for {st['address']}.\n"
        "Possible causes: (1) the sender rejected/bounced this disposable "
        "domain -- common with hosted senders protecting deliverability; "
        "run `new` (try --provider tempmail.plus) and resend. "
        "(2) mail still in transit -- rerun with a longer --timeout. "
        f"(3) provider outage -- check with `address`, then `new` again.{detail}")


def cmd_list(args):
    st = load_state(args.session)
    msgs = []

    def metadata_only(meta):
        msgs.append(meta)
        return False

    try:
        messages(st, metadata_only)
    except Exception as e:
        fail(f"list failed: {describe_error(e)}")
    emit(args,
         {"address": st["address"], "provider": st["provider"],
          "session": st.get("session", "default"),
          "public": st["provider"] in PUBLIC_PROVIDERS,
          "mails": [{"id": m["id"], "from": m["from"], "subject": m["subject"]}
                    for m in msgs]},
         [f"{m['id']}  {m['from']}  {m['subject']}" for m in msgs] or ["(empty)"])


def cmd_clean(args):
    path = state_path(args.session)
    existed = os.path.exists(path)
    if existed:
        os.remove(path)
    emit(args, {"session": args.session or "default", "removed": existed},
         [f"session '{args.session or 'default'}' state "
          f"{'removed' if existed else 'not found'}"])


def positive_int(v):
    n = int(v)
    if n <= 0:
        raise argparse.ArgumentTypeError("must be > 0")
    return n


class JsonAwareParser(argparse.ArgumentParser):
    """Argument errors honor --json too: structured error on stdout.

    argparse normally prints usage to stderr and exits 2; callers parsing
    --json output would choke on that. If --json appears anywhere in argv,
    emit {"error": ...} on stdout instead (exit code stays 2).
    """

    def error(self, message):
        if "--json" in sys.argv[1:]:
            print(json.dumps({"error": message}, ensure_ascii=False))
            sys.exit(2)
        super().error(message)


def add_common(p):
    p.add_argument("--session", "--id", dest="session", default=None,
                   help="named inbox session (default: 'default'); "
                        "each session keeps its own inbox state")
    p.add_argument("--json", action="store_true", help="structured JSON output")


def main():
    global ARGS
    p = JsonAwareParser(prog="tempmail", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=JsonAwareParser)
    n = sub.add_parser("new", help="create inbox, print address")
    n.add_argument("--provider", choices=[x[0] for x in PROVIDERS],
                   help="force a provider (default: mail.tm, failover to tempmail.plus)")
    n.add_argument("--private-only", action="store_true",
                   help="never fall back to the public inbox provider")
    add_common(n)
    for name, help_ in [("wait", "block until a mail arrives, print it"),
                        ("otp", "block until a code/link arrives, print only that")]:
        w = sub.add_parser(name, help=help_)
        w.add_argument("--timeout", type=positive_int, default=180)
        w.add_argument("--interval", type=positive_int, default=5)
        w.add_argument("--from", dest="from_", default="",
                       help="only match sender address containing this substring")
        w.add_argument("--subject", default="")
        w.add_argument("--fresh", action="store_true",
                       help="ignore already-seen mail history (re-read old mail)")
        add_common(w)
    a = sub.add_parser("address", help="print current inbox address")
    add_common(a)
    li = sub.add_parser("list", help="list mails in the inbox (metadata only)")
    add_common(li)
    cl = sub.add_parser("clean", help="delete this session's saved state")
    add_common(cl)
    args = p.parse_args()
    ARGS = args
    if args.cmd == "new": cmd_new(args)
    elif args.cmd == "address":
        st = load_state(args.session)
        payload = {"address": st["address"], "provider": st["provider"],
                   "session": st.get("session", "default"),
                   "public": st["provider"] in PUBLIC_PROVIDERS}
        if payload["public"]:
            payload["warning"] = ("PUBLIC INBOX: anyone who knows this address "
                                  "can read its mail; never send sensitive data")
        emit(args, payload, [st["address"]])
    elif args.cmd == "list": cmd_list(args)
    elif args.cmd == "clean": cmd_clean(args)
    elif args.cmd == "wait": poll(args, False)
    elif args.cmd == "otp": poll(args, True)


if __name__ == "__main__":
    main()
