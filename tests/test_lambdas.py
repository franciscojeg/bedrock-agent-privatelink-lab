"""Local tests for the three Lambdas. AWS calls and DNS are mocked,
so they run without credentials or network.

Run from the repository root:
    pip install boto3
    python -m unittest discover tests
"""
import importlib.util
import io
import json
import os
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "events"
os.environ.update(API_ID="abc123xyz", AGENT_ID="AGENT12345", AWS_REGION="us-east-1")


def load(name):
    path = ROOT / "lambdas" / name / "lambda_function.py"
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def event(name):
    return json.loads((EVENTS / name).read_text())


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


backend = load("lab-tickets-backend")
action_group = load("lab-agent-action-group")


class BackendTests(unittest.TestCase):
    def test_known_client(self):
        r = backend.lambda_handler(event("backend-apigw-proxy.json"), None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(json.loads(r["body"])["total_tickets"], 3)

    def test_missing_param(self):
        r = backend.lambda_handler({"queryStringParameters": None}, None)
        self.assertEqual(r["statusCode"], 400)

    def test_unknown_client(self):
        r = backend.lambda_handler({"queryStringParameters": {"client_id": "INITECH-999"}}, None)
        self.assertEqual(r["statusCode"], 404)


class ActionGroupTests(unittest.TestCase):
    def body(self, out):
        return json.loads(out["response"]["functionResponse"]["responseBody"]["TEXT"]["body"])

    def test_calls_private_api(self):
        api = backend.lambda_handler(event("backend-apigw-proxy.json"), None)["body"].encode()
        with mock.patch("socket.gethostbyname", return_value="10.0.1.25"), \
             mock.patch("urllib.request.urlopen", return_value=FakeResponse(api)) as urlopen:
            out = action_group.lambda_handler(event("action-group-bedrock.json"), None)
        url = urlopen.call_args[0][0]
        self.assertTrue(url.startswith("https://abc123xyz.execute-api.us-east-1.amazonaws.com/prod/tickets"))
        self.assertIn("client_id=ACME-001", url)
        self.assertEqual(out["messageVersion"], "1.0")
        self.assertEqual(out["response"]["function"], "consultar_tickets")
        self.assertEqual(self.body(out)["total_tickets"], 3)

    def test_http_error_is_reported(self):
        err = urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b'{"error": "x"}'))
        ev = event("action-group-bedrock.json")
        ev["parameters"][0]["value"] = "INITECH-999"
        with mock.patch("socket.gethostbyname", return_value="10.0.1.25"), \
             mock.patch("urllib.request.urlopen", side_effect=err):
            out = action_group.lambda_handler(ev, None)
        self.assertEqual(self.body(out)["error"], "HTTP 404")

    def test_missing_param(self):
        ev = event("action-group-bedrock.json")
        ev["parameters"] = []
        with mock.patch("socket.gethostbyname", return_value="10.0.1.25"):
            out = action_group.lambda_handler(ev, None)
        self.assertIn("required", self.body(out)["error"])


class AgentClientTests(unittest.TestCase):
    def test_streams_answer(self):
        fake = mock.MagicMock()
        fake.invoke_agent.return_value = {"completion": [
            {"chunk": {"bytes": "GLOBEX-002 tiene ".encode()}},
            {"trace": {}},
            {"chunk": {"bytes": "2 tickets.".encode()}},
        ]}
        with mock.patch("boto3.client", return_value=fake):
            client = load("lab-agent-client")
        with mock.patch("socket.gethostbyname", return_value="10.0.1.40"):
            res = client.lambda_handler(event("agent-client.json"), None)
        self.assertEqual(res["answer"], "GLOBEX-002 tiene 2 tickets.")
        kwargs = fake.invoke_agent.call_args.kwargs
        self.assertEqual(kwargs["agentId"], "AGENT12345")
        self.assertEqual(kwargs["agentAliasId"], "TSTALIASID")


if __name__ == "__main__":
    unittest.main()
