"""Offline tests for the agent-temp-mail CLI and provider adapters."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import socket
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock


SOURCE = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "tempmail.py"
SPEC = importlib.util.spec_from_file_location("tempmail_under_test", SOURCE)
tm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tm)


class TempMailTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.cache_patch = mock.patch.object(tm, "CACHE", self.tempdir.name)
        self.cache_patch.start()
        self.addCleanup(self.cache_patch.stop)
        self.args_patch = mock.patch.object(tm, "ARGS", None)
        self.args_patch.start()
        self.addCleanup(self.args_patch.stop)

    def output(self, callable_, *args, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            callable_(*args, **kwargs)
        return out.getvalue()

    def args(self, **kwargs):
        defaults = dict(json=True, session=None, provider=None, private_only=False,
                        timeout=1, interval=1, from_="", subject="", fresh=False)
        defaults.update(kwargs)
        return type("Args", (), defaults)()

    def state(self, provider="mail.tm", **extra):
        st = {"provider": provider, "address": "box@example.test", "session": "default",
              "seen_ids": [], "password": "pw", "token": "tok"}
        st.update(extra)
        tm.save_state(st)
        return st

    def test_default_and_named_state_paths(self):
        self.assertEqual(tm.state_path(None), os.path.join(self.tempdir.name, "state.json"))
        self.assertEqual(tm.state_path("default"), tm.state_path(None))
        self.assertEqual(tm.state_path("team-1.a_b"), os.path.join(self.tempdir.name, "state-team-1.a_b.json"))

    def test_session_path_sanitizes_and_disambiguates(self):
        paths = [tm.state_path(s) for s in ("a/b", "a_b", "../x", "x")]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertTrue(all(p.startswith(self.tempdir.name + os.sep) for p in paths))
        self.assertNotIn("/../", paths[2])

    def test_escaped_session_does_not_collide_with_literal_name(self):
        import hashlib
        literal = "a_b-" + hashlib.sha256(b"a/b").hexdigest()[:8]
        self.assertNotEqual(tm.state_path("a/b"), tm.state_path(literal))
        self.assertEqual(os.path.basename(os.path.dirname(tm.state_path("a/b"))),
                         "escaped-sessions")

    def test_escaped_session_state_roundtrip(self):
        st = {"provider": "tempmail.plus", "address": "box@mailto.plus",
              "session": "a/b", "seen_ids": []}
        tm.save_state(st, "a/b")
        self.assertEqual(tm.load_state("a/b")["address"], "box@mailto.plus")
        self.assertEqual(os.stat(tm.state_path("a/b")).st_mode & 0o777, 0o600)

    def test_cache_environment_overrides(self):
        def loaded_cache(values):
            with mock.patch.dict(os.environ, values, clear=True):
                spec = importlib.util.spec_from_file_location("tempmail_env_test", SOURCE)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module.CACHE
        self.assertEqual(loaded_cache({"AGENT_TEMP_MAIL_CACHE_DIR": "/tmp/agent-cache",
                                      "XDG_CACHE_HOME": "/tmp/xdg"}), "/tmp/agent-cache")
        self.assertEqual(loaded_cache({"XDG_CACHE_HOME": "/tmp/xdg"}), "/tmp/xdg/agent-temp-mail")
        self.assertTrue(loaded_cache({}).endswith(os.path.join(".cache", "agent-temp-mail")))

    def test_save_state_sets_private_file_mode(self):
        tm.save_state({"provider": "mail.tm"})
        self.assertEqual(os.stat(tm.state_path(None)).st_mode & 0o777, 0o600)

    def test_save_state_is_json_round_trip(self):
        value = {"provider": "mail.tm", "address": "x@y", "extra": [1, "二"]}
        tm.save_state(value)
        with open(tm.state_path(None), encoding="utf-8") as f:
            self.assertEqual(json.load(f), value)

    def test_load_state_missing_fails(self):
        with self.assertRaisesRegex(SystemExit, "no inbox yet"):
            tm.load_state("missing")

    def test_load_state_corrupt_json_fails_cleanly(self):
        pathlib.Path(tm.state_path(None)).write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "corrupt"):
            tm.load_state(None)

    def test_load_state_unknown_provider_fails(self):
        pathlib.Path(tm.state_path(None)).write_text('{"provider":"gone"}', encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "not supported"):
            tm.load_state(None)

    def test_load_state_valid_json_with_wrong_top_level_type_fails_cleanly(self):
        pathlib.Path(tm.state_path(None)).write_text("[]", encoding="utf-8")
        with self.assertRaises(SystemExit):
            tm.load_state(None)

    def test_concurrent_same_session_saves_are_atomic(self):
        barrier = threading.Barrier(2)
        original_replace = tm.os.replace
        failures = []
        def synchronized_replace(source, target):
            barrier.wait(timeout=2)
            original_replace(source, target)
        def write(value):
            try:
                tm.save_state({"provider": "mail.tm", "value": value}, "race")
            except Exception as error:
                failures.append(error)
        with mock.patch.object(tm.os, "replace", side_effect=synchronized_replace):
            threads = [threading.Thread(target=write, args=(value,)) for value in (1, 2)]
            for thread in threads: thread.start()
            for thread in threads: thread.join(timeout=3)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(failures, [])

    def test_load_state_accepts_provider(self):
        self.state()
        self.assertEqual(tm.load_state(None)["address"], "box@example.test")

    def test_fail_json_and_human_error_shapes(self):
        tm.ARGS = self.args(json=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            tm.fail("bad input")
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(json.loads(out.getvalue()), {"error": "bad input"})
        tm.ARGS = self.args(json=False)
        with self.assertRaisesRegex(SystemExit, "bad input"):
            tm.fail("bad input")

    def test_describe_error_http_classes(self):
        def http_error(code):
            return urllib.error.HTTPError("u", code, "reason", {}, None)
        self.assertIn("rate-limited", tm.describe_error(http_error(429)))
        self.assertIn("refused", tm.describe_error(http_error(403)))
        self.assertIn("server error", tm.describe_error(http_error(503)))
        self.assertEqual(tm.describe_error(http_error(404)), "HTTP 404 from provider")

    def test_describe_error_network_and_other(self):
        self.assertIn("timed out", tm.describe_error(socket.timeout()))
        self.assertIn("DNS", tm.describe_error(urllib.error.URLError("DNS")))
        self.assertEqual(tm.describe_error(ValueError("bad")), "ValueError: bad")

    def test_http_encodes_body_headers_and_decodes_json(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"ok":true}'
        with mock.patch.object(tm.urllib.request, "urlopen", return_value=Response()) as urlopen:
            result = tm.http("POST", "https://offline.invalid", {"a": 1}, {"X-Test": "yes"})
        req = urlopen.call_args.args[0]
        self.assertEqual(result, {"ok": True})
        self.assertEqual(json.loads(req.data), {"a": 1})
        self.assertEqual(req.get_header("Content-type"), "application/json")
        self.assertEqual(req.get_header("X-test"), "yes")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 25)

    def test_http_returns_plain_text_and_retries_rate_limit(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b"not json"
        rate = urllib.error.HTTPError("u", 429, "rate", {}, None)
        with mock.patch.object(tm.urllib.request, "urlopen", side_effect=[rate, Response()]) as call, \
             mock.patch.object(tm.time, "sleep") as sleep:
            self.assertEqual(tm.http("GET", "https://offline.invalid"), "not json")
        self.assertEqual(call.call_count, 2)
        sleep.assert_called_once_with(2)

    def test_http_retries_other_errors_and_raises_last(self):
        err = OSError("offline")
        with mock.patch.object(tm.urllib.request, "urlopen", side_effect=err) as call, \
             mock.patch.object(tm.time, "sleep"):
            with self.assertRaises(OSError): tm.http("GET", "https://offline.invalid")
        self.assertEqual(call.call_count, 3)

    def test_expect_dict_rejects_non_dict(self):
        with self.assertRaisesRegex(ValueError, "non-JSON response"):
            tm.expect_dict("x" * 120, "provider")
        self.assertEqual(tm.expect_dict({"ok": 1}, "provider"), {"ok": 1})

    def test_rand_name_alphabet_and_length(self):
        for size in (0, 1, 12, 32):
            name = tm.rand_name(size)
            self.assertEqual(len(name), size)
            self.assertRegex(name, r"^[a-z0-9]*$")

    def test_html_to_text_strips_tags_and_keeps_links(self):
        html = '<style>.x{color:red}</style><script>123456</script><p>A &amp; B</p><a href="https://x.test/verify?a=1&amp;b=2">go</a>'
        result = tm.html_to_text(html)
        self.assertIn("A & B", result)
        self.assertIn("https://x.test/verify?a=1&b=2", result)
        self.assertNotIn("color:red", result)
        self.assertNotIn("123456", result)
        self.assertEqual(tm.html_to_text(""), "")

    def test_extract_code_context_and_normalization(self):
        self.assertEqual(tm.extract("Your verification code: 720 155"), ("720155", None))
        self.assertEqual(tm.extract("验证码：123-456"), ("123456", None))
        self.assertEqual(tm.extract("PIN 1234"), ("1234", None))
        self.assertEqual(tm.extract("no code"), (None, None))

    def test_extract_generic_code_ignores_dates_and_css_hex(self):
        self.assertEqual(tm.extract("date 2026-12-13; color #123456"), (None, None))
        self.assertEqual(tm.extract("reference 654321"), ("654321", None))

    def test_extract_magic_and_auth_links_drops_static_assets(self):
        for route in ("verify", "confirm", "activate", "magic", "login", "auth", "token",
                      "reset-password", "signin", "invite", "callback", "password"):
            with self.subTest(route=route):
                self.assertEqual(tm.extract(f"https://host.test/{route}?token=x")[1],
                                 f"https://host.test/{route}?token=x")
        self.assertIsNone(tm.extract("https://host.test/auth/logo.png")[1])
        self.assertEqual(tm.extract("https://host.test/magic?a=1).")[1], "https://host.test/magic?a=1")

    def test_messages_dispatch_unknown_provider(self):
        with mock.patch.object(tm, "PROVIDERS", []), self.assertRaises(SystemExit):
            tm.messages({"provider": "gone"})

    def test_mailtm_new_filters_private_domains_and_creates_account(self):
        with mock.patch.object(tm, "http", side_effect=[
                {"hydra:member": [{"domain": "private.test", "isActive": True, "isPrivate": True},
                                  {"domain": "public.test", "isActive": True, "isPrivate": False}]},
                {}, {"token": "tok"}]) as request:
            with mock.patch.object(tm, "rand_name", return_value="random"):
                st = tm.new_mailtm()
        self.assertEqual(st["address"], "random@public.test")
        self.assertEqual(st["token"], "tok")
        self.assertEqual(request.call_count, 3)

    def test_mailtm_new_empty_domains_errors(self):
        with mock.patch.object(tm, "http", return_value=[]), self.assertRaises(StopIteration):
            tm.new_mailtm()

    def test_mailtm_messages_refreshes_expired_token_and_prefilters(self):
        st = {"address": "a@b", "password": "secret", "token": "old"}
        unauthorized = urllib.error.HTTPError("u", 401, "no", {}, None)
        listing = [{"id": "1", "from": {"address": "ok@x"}, "subject": "yes"},
                   {"id": "2", "from": {"address": "skip@x"}, "subject": "no"}]
        with mock.patch.object(tm, "http", side_effect=[unauthorized, {"token": "new"}, listing,
                                                          {"text": "body"}]) as request, \
             mock.patch.object(tm, "save_state") as save:
            result = tm.msgs_mailtm(st, lambda m: m["id"] == "1")
        self.assertEqual(st["token"], "new")
        self.assertEqual(result[0]["text"], "body")
        self.assertEqual(request.call_count, 4)
        save.assert_called_once_with(st)

    def test_mailtm_messages_non_401_error_propagates(self):
        err = urllib.error.HTTPError("u", 503, "bad", {}, None)
        with mock.patch.object(tm, "http", side_effect=err), self.assertRaises(urllib.error.HTTPError):
            tm.msgs_mailtm({"token": "x"})

    def test_mailtm_message_html_fallback_and_ten_limit(self):
        rows = [{"id": str(i), "from": {}, "subject": "s"} for i in range(12)]
        with mock.patch.object(tm, "http", side_effect=[{"hydra:member": rows}]+
                [{"html": ["<p>code 123456</p>"]} for _ in range(10)]) as request:
            result = tm.msgs_mailtm({"token": "x"})
        self.assertEqual(len(result), 10)
        self.assertIn("123456", result[0]["text"])

    def test_tempmailplus_new_probes_success_and_rejects_failure(self):
        with mock.patch.object(tm, "http", return_value={"result": True}):
            self.assertEqual(tm.new_tempmailplus()["provider"], "tempmail.plus")
        with mock.patch.object(tm, "http", return_value={"result": False}), self.assertRaisesRegex(ValueError, "rejected"):
            tm.new_tempmailplus()
        with mock.patch.object(tm, "http", return_value="bad"), self.assertRaisesRegex(ValueError, "non-JSON"):
            tm.new_tempmailplus()

    def test_tempmailplus_messages_prefilters_and_uses_html(self):
        listing = {"mail_list": [{"mail_id": 1, "from_mail": "yes@x", "subject": "hello"},
                                 {"mail_id": 2, "from_mail": "no@x", "subject": "skip"}]}
        with mock.patch.object(tm, "http", side_effect=[listing, {"html": "<p>message</p>"}]) as request:
            result = tm.msgs_tempmailplus({"address": "a@mailto.plus"}, lambda m: m["id"] == "1")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["text"], "message")
        self.assertEqual(request.call_count, 2)

    def test_tempmailplus_detail_result_false_raises(self):
        listing = {"result": True, "mail_list": [{"mail_id": 1, "from_mail": "a@x",
                                                  "subject": "hello"}]}
        with mock.patch.object(tm, "http", side_effect=[listing, {"result": False}]):
            with self.assertRaisesRegex(ValueError, "result=false"):
                tm.msgs_tempmailplus({"address": "a@mailto.plus"})

    def test_emit_json_and_text(self):
        payload = {"x": "二"}
        self.assertEqual(json.loads(self.output(tm.emit, self.args(), payload, ["human"])), payload)
        self.assertEqual(self.output(tm.emit, self.args(json=False), payload, ["human"]), "human\n")

    def test_new_command_private_success_and_state(self):
        with mock.patch.object(tm, "PROVIDERS", [("mail.tm", lambda: {"provider": "mail.tm", "address": "a@b", "password": "pw", "token": "tok"}, None)]):
            out = self.output(tm.cmd_new, self.args())
        payload = json.loads(out)
        self.assertEqual(payload["provider"], "mail.tm")
        self.assertEqual(tm.load_state(None)["seen_ids"], [])

    def test_new_command_failover_warning_and_reason(self):
        providers = [("mail.tm", mock.Mock(side_effect=OSError("offline")), None),
                     ("tempmail.plus", lambda: {"address": "a@mailto.plus"}, None)]
        with mock.patch.object(tm, "PROVIDERS", providers):
            payload = json.loads(self.output(tm.cmd_new, self.args()))
        self.assertTrue(payload["public"])
        self.assertIn("PUBLIC INBOX", payload["warning"])
        self.assertIn("mail.tm", payload["failover_reason"])

    def test_new_command_forced_unknown_and_private_conflict(self):
        tm.ARGS = None
        with self.assertRaisesRegex(SystemExit, "bad provider"):
            tm.cmd_new(self.args(provider="bogus"))
        with self.assertRaisesRegex(SystemExit, "excludes"):
            tm.cmd_new(self.args(provider="tempmail.plus", private_only=True))

    def test_new_command_environment_provider(self):
        provider = [("mail.tm", lambda: {"address": "a@b"}, None)]
        with mock.patch.object(tm, "PROVIDERS", provider), mock.patch.dict(os.environ, {"AGENT_TEMP_MAIL_PROVIDER": "mail.tm"}):
            self.assertEqual(json.loads(self.output(tm.cmd_new, self.args()))["address"], "a@b")

    def test_new_command_all_providers_fail(self):
        with mock.patch.object(tm, "PROVIDERS", [("mail.tm", mock.Mock(side_effect=OSError("offline")), None)]):
            with self.assertRaisesRegex(SystemExit, "all providers failed"):
                tm.cmd_new(self.args())

    def test_poll_otp_outputs_and_persists_seen_id(self):
        self.state()
        args = self.args()
        with mock.patch.object(tm, "messages", return_value=[{"id": "m1", "from": "a@b",
                "subject": "Your code", "text": "OTP: 123456"}]), mock.patch.object(tm.time, "time", side_effect=[0, 0]), \
             mock.patch.object(tm, "save_state") as save:
            payload = json.loads(self.output(tm.poll, args, True))
        self.assertEqual(payload["code"], "123456")
        self.assertIn("m1", save.call_args.args[0]["seen_ids"])

    def test_poll_seen_ids_trimmed_by_processing_order(self):
        self.state(seen_ids=[str(n) for n in range(950, 1000)])
        args = self.args()
        with mock.patch.object(tm, "messages", return_value=[{"id": "1000", "from": "a@b",
                "subject": "Your code", "text": "OTP: 123456"}]), \
             mock.patch.object(tm, "save_state") as save:
            self.output(tm.poll, args, True)
        saved = save.call_args.args[0]["seen_ids"]
        self.assertEqual(len(saved), 50)
        self.assertEqual(saved[-1], "1000")
        self.assertNotIn("950", saved)

    def test_poll_wait_outputs_message(self):
        self.state()
        args = self.args()
        with mock.patch.object(tm, "messages", return_value=[{"id": "m1", "from": "a@b", "subject": "s", "text": " body "}]), \
             mock.patch.object(tm.time, "time", side_effect=[0, 0]), mock.patch.object(tm, "save_state"):
            payload = json.loads(self.output(tm.poll, args, False))
        self.assertEqual(payload["text"], "body")

    def test_poll_prefilters_history_sender_subject_and_fresh(self):
        self.state(seen_ids=["old"])
        args = self.args(from_="target", subject="hello")
        captured = []
        def collect(st, prefilter):
            captured.append(prefilter({"id": "old", "from": "target", "subject": "hello"}))
            captured.append(prefilter({"id": "new", "from": "other", "subject": "hello"}))
            captured.append(prefilter({"id": "new", "from": "target", "subject": "bye"}))
            captured.append(prefilter({"id": "new", "from": "TARGET", "subject": "HELLO"}))
            return [{"id": "new", "from": "TARGET", "subject": "HELLO", "text": "OTP 123456"}]
        with mock.patch.object(tm, "messages", side_effect=collect), mock.patch.object(tm.time, "time", side_effect=[0, 0]), mock.patch.object(tm, "save_state"):
            self.output(tm.poll, args, True)
        self.assertEqual(captured, [False, False, False, True])
        args.fresh = True
        with mock.patch.object(tm, "messages", side_effect=collect), mock.patch.object(tm.time, "time", side_effect=[0, 0]), mock.patch.object(tm, "save_state"):
            self.output(tm.poll, args, True)
        self.assertTrue(captured[-4])

    def test_poll_timeout_distinguishes_unmatched_and_absent(self):
        self.state()
        args = self.args(timeout=0.2, interval=0.01)
        with mock.patch.object(tm, "messages", return_value=[]):
            with self.assertRaisesRegex(SystemExit, "no matching mail"):
                tm.poll(args, True)
        def observe(st, prefilter):
            prefilter({"id": "x", "from": "a@b", "subject": "hi"})
            return []
        with mock.patch.object(tm, "messages", side_effect=observe):
            with self.assertRaisesRegex(SystemExit, "arrived"):
                tm.poll(args, True)

    def test_poll_provider_error_retries_until_deadline(self):
        self.state()
        args = self.args(timeout=0.2, interval=0.01)
        stderr = io.StringIO()
        with mock.patch.object(tm, "messages", side_effect=OSError("offline")), \
             contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit):
            tm.poll(args, True)
        self.assertIn("poll error", stderr.getvalue())

    def test_list_and_clean_commands(self):
        self.state()
        args = self.args()
        def collect(st, prefilter):
            prefilter({"id": "1", "from": "a", "subject": "s"})
            return []
        with mock.patch.object(tm, "messages", side_effect=collect):
            listing = json.loads(self.output(tm.cmd_list, args))
        self.assertEqual(listing["mails"][0]["id"], "1")
        cleaned = json.loads(self.output(tm.cmd_clean, args))
        self.assertTrue(cleaned["removed"])
        self.assertFalse(json.loads(self.output(tm.cmd_clean, args))["removed"])

    def test_list_provider_error_is_structured(self):
        self.state()
        tm.ARGS = self.args()
        with mock.patch.object(tm, "messages", side_effect=OSError("offline")), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                tm.cmd_list(self.args())
        self.assertEqual(raised.exception.code, 1)

    def test_cli_positive_int_validation(self):
        self.assertEqual(tm.positive_int("1"), 1)
        self.assertEqual(tm.positive_int("42"), 42)
        for raw in ("0", "-1"):
            with self.subTest(raw=raw), self.assertRaises(Exception): tm.positive_int(raw)
        with self.assertRaises(ValueError): tm.positive_int("wat")

    def test_cli_help_and_parser_errors(self):
        with mock.patch("sys.argv", ["tempmail", "--help"]), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as raised:
            tm.main()
        self.assertEqual(raised.exception.code, 0)
        with mock.patch("sys.argv", ["tempmail", "otp", "--timeout", "0"]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            tm.main()

    def test_cli_argument_errors_are_json_under_json_flag(self):
        for argv in (["tempmail", "otp", "--timeout", "0", "--json"],
                     ["tempmail", "new", "--provider", "bogus", "--json"],
                     ["tempmail", "bogus", "--json"],
                     ["tempmail", "list", "--nope", "--json"]):
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                with mock.patch("sys.argv", argv), contextlib.redirect_stdout(out), \
                        contextlib.redirect_stderr(err), \
                        self.assertRaises(SystemExit) as raised:
                    tm.main()
                self.assertEqual(raised.exception.code, 2)
                self.assertIn("error", json.loads(out.getvalue()))
                self.assertEqual(err.getvalue(), "")

    def test_cli_argument_errors_stay_human_without_json_flag(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.argv", ["tempmail", "otp", "--timeout", "0"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as raised:
            tm.main()
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("usage", err.getvalue())

    def test_cli_address_json_includes_public_warning(self):
        self.state(provider="tempmail.plus")
        with mock.patch("sys.argv", ["tempmail", "address", "--json"]):
            output = self.output(tm.main)
        result = json.loads(output)
        self.assertTrue(result["public"])
        self.assertIn("PUBLIC INBOX", result["warning"])


if __name__ == "__main__":
    unittest.main()
