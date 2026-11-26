import json
import os
import socket
import uuid

import boto3

AGENT_ID = os.environ["AGENT_ID"]
AGENT_ALIAS_ID = os.environ.get("AGENT_ALIAS_ID", "TSTALIASID")
REGION = os.environ.get("AWS_REGION", "us-east-1")

client = boto3.client("bedrock-agent-runtime", region_name=REGION)


def lambda_handler(event, context):
    # Proof of private routing: with Private DNS on the bedrock-agent-runtime
    # endpoint this must resolve to an IP inside 10.0.1.0/24
    host = f"bedrock-agent-runtime.{REGION}.amazonaws.com"
    print(json.dumps({"agent_runtime_host": host, "resolved_ip": socket.gethostbyname(host)}))

    prompt = event.get("prompt", "¿Cuáles son los tickets abiertos del cliente ACME-001?")
    result = client.invoke_agent(
        agentId=AGENT_ID,
        agentAliasId=AGENT_ALIAS_ID,
        sessionId=event.get("session_id", str(uuid.uuid4())),
        inputText=prompt,
    )

    # The answer arrives as an event stream of chunks
    answer = ""
    for item in result["completion"]:
        if "chunk" in item:
            answer += item["chunk"]["bytes"].decode()

    print(json.dumps({"prompt": prompt, "answer": answer}, ensure_ascii=False))
    return {"prompt": prompt, "answer": answer}
