import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request

# Set in Configuration > Environment variables, e.g. abc123xyz
API_ID = os.environ["API_ID"]
REGION = os.environ.get("AWS_REGION", "us-east-1")
API_HOST = f"{API_ID}.execute-api.{REGION}.amazonaws.com"
API_URL = f"https://{API_HOST}/prod/tickets"


def build_response(event, body):
    return {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": event.get("actionGroup", ""),
            "function": event.get("function", ""),
            "functionResponse": {
                "responseBody": {"TEXT": {"body": json.dumps(body, ensure_ascii=False)}}
            },
        },
    }


def lambda_handler(event, context):
    # Proof of private routing: with Private DNS on the execute-api endpoint
    # this must resolve to an IP inside 10.0.1.0/24
    resolved_ip = socket.gethostbyname(API_HOST)
    print(json.dumps({"api_host": API_HOST, "resolved_ip": resolved_ip}))

    parameters = event.get("parameters", [])
    client_id = next((p["value"] for p in parameters if p.get("name") == "client_id"), None)

    if not client_id:
        return build_response(event, {"error": "client_id is required"})

    url = f"{API_URL}?{urllib.parse.urlencode({'client_id': client_id})}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        # 4xx/5xx from the private API (e.g. 404 unknown client)
        body = {"error": f"HTTP {e.code}", "detail": e.read().decode()}
    except Exception as e:
        body = {"error": str(e)}

    return build_response(event, body)
