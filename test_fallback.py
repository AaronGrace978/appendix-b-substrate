"""Opt-in, per-turn fallback must preserve evidence without forwarding provider state."""
import io
import json
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from desktop_bridge import Provider, ProviderError, chat, handle, local_fallback
from research import Projects


def answer(text):
    return iter([json.dumps({"message":{"content":text}, "done":True, "eval_count":5})])


def failed(code=429):
    return ProviderError("openai", code, "private error detail")


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.req = dict(action="chat", provider=dict(name="openai", key="primary-secret", model="primary"),
                        messages=[dict(role="user",content="6 times 7?")], fallback_model="qwen3:8b")

    def test_no_opt_in_no_switch(self):
        with patch.object(Provider,"_stream_lines",side_effect=failed()), patch("desktop_bridge.local_fallback") as route:
            with self.assertRaises(ProviderError):
                chat(dict(self.req,fallback_model=None),on_delta=lambda _: None)
            route.assert_not_called()

    def test_selected_errors_only_and_once(self):
        for code in (400,401,403,404,422):
            with self.subTest(code=code), patch.object(Provider,"_stream_lines",side_effect=failed(code)), \
                    patch("desktop_bridge.local_fallback") as route:
                with self.assertRaises(ProviderError):
                    chat(self.req,on_delta=lambda _: None)
                route.assert_not_called()
        with patch.object(Provider,"_stream_lines",side_effect=failed(503)) as calls, \
                patch.object(Provider,"request",return_value={"model_info":{"family":"qwen"}}) as show:
            with self.assertRaises(ProviderError):
                chat(self.req,on_delta=lambda _: None)
            self.assertEqual(calls.call_count,2)
            show.assert_called_once_with("/show",{"model":"qwen3:8b"})

    def test_local_provider_never_switches(self):
        req = dict(self.req,provider=dict(name="ollama-local",model="main"))
        with patch.object(Provider,"_stream_lines",side_effect=failed()), patch("desktop_bridge.local_fallback") as route:
            with self.assertRaises(ProviderError):
                chat(req,on_delta=lambda _: None)
            route.assert_not_called()

    def test_cloud_aliases_blocked(self):
        for model in ["qwen3:cloud","remote-cloud","http://127.0.0.1/cloud","",True]:
            with self.assertRaises(ValueError):
                local_fallback(model)
        for data in [{}, {"model_info":{"x":1},"remote_host":"example.org"},
                     {"model_info":{"x":1},"remote_model":"a"}]:
            with patch.object(Provider,"request",return_value=data), self.assertRaises(ValueError):
                local_fallback("alias")

    def test_partial_or_cancelled_round_never_switches(self):
        def partial():
            yield 'data: {"type":"response.output_text.delta","delta":"partial"}'
            raise failed()
        with patch.object(Provider,"_stream_lines",return_value=partial()), patch("desktop_bridge.local_fallback") as route:
            with self.assertRaises(ProviderError):
                chat(self.req,on_delta=lambda _: None)
            route.assert_not_called()
        stopped = False
        def stop(*args):
            nonlocal stopped
            stopped = True
            raise failed()
        with patch.object(Provider,"_stream_lines",side_effect=stop), patch("desktop_bridge.local_fallback") as route:
            with self.assertRaises(ProviderError):
                chat(self.req, cancelled=lambda:stopped,on_delta=lambda _: None)
            route.assert_not_called()

    def test_no_credentials_proxy_or_redirect_on_loopback(self):
        def quota(req,timeout):
            raise urllib.error.HTTPError(req.full_url,429,"quota",{},io.BytesIO(b'{"error":"out of credits"}'))
        with patch("urllib.request.urlopen",quota), patch("urllib.request.build_opener") as opener:
            local = opener.return_value.open
            local.side_effect = [io.BytesIO(b'{"model_info":{"family":"qwen"}}'),
                                 io.BytesIO(next(answer("6 * 7 = 42")).encode())]
            r = chat(self.req,on_delta=lambda _:None)
            self.assertEqual(r["model"],"qwen3:8b")
            self.assertEqual(r["fallback"]["http"],429)
            proxy, redirects = opener.call_args.args
            self.assertEqual(proxy.proxies,{})
            self.assertIsNone(redirects.redirect_request(None,None,302,"",{},"https://example.org"))
            for invocation in local.call_args_list:
                request = invocation.args[0]
                self.assertTrue(request.full_url.startswith("http://127.0.0.1:11434/api/"))
                self.assertFalse(request.has_header("Authorization"))
                self.assertNotIn(b"primary-secret",request.data)
            self.assertNotIn(b"6 times 7?",local.call_args_list[0].args[0].data)

    def test_completed_tools_replayed_once_no_private_state(self):
        native = iter(['data: '+json.dumps(ev) for ev in [
            dict(type="response.output_item.done",item=dict(type="reasoning",encrypted_content="hidden-piece")),
            dict(type="response.output_item.done",item=dict(type="function_call",name="run_python",
                 call_id="native-id",arguments=json.dumps(dict(code="print(6 * 7)")))),
            dict(type="response.completed",response=dict(usage=dict(output_tokens=20)))]])
        executed = dict(code="print(6 * 7)",stdout="42\n",stderr="",ok=True,exit=0,timed_out=False,seconds=.01)
        with tempfile.TemporaryDirectory() as d, patch.object(Provider,"request",return_value={"model_info":{"x":1}}), \
                patch.object(Provider,"_stream_lines",side_effect=[native,failed(),answer("6 * 7 = 42")]) as stream, \
                patch("desktop_bridge.run_code",return_value=executed) as run:
            store = Projects(d)
            pid = store.action(dict(op="create",name="route"))["id"]
            r = handle(dict(self.req,project=pid,code=True,output_budget=100),d,on_delta=lambda _:None)
            run.assert_called_once()
            self.assertEqual((r["provider"],r["model"],r["runs"],r["calls"]),("ollama-local","qwen3:8b",1,3))
            self.assertEqual(r["usage"],dict(output_tokens=20,eval_count=5))
            self.assertEqual(r["fallback"]["round"],2)
            self.assertEqual(r["ledger"][-1]["status"],"independently verified")
            body = stream.call_args_list[-1].args[1]
            self.assertEqual(body["options"]["num_predict"],80)
            self.assertIn("42",body["messages"][-1]["content"])
            saved = store.action(dict(op="export",project=pid))
            self.assertIn("Ollama Local",saved)
            for secret in ("native-id","hidden-piece","primary-secret","private error detail"):
                self.assertNotIn(secret,json.dumps(body))
                self.assertNotIn(secret,saved)

    def test_non_streaming_fallback(self):
        with patch.object(Provider,"request",side_effect=[failed(503),{"model_info":{"x":1}},
                                                           {"message":{"content":"42"}}]):
            r = chat(self.req)
            self.assertEqual((r["text"],r["provider"]),("42","ollama-local"))
