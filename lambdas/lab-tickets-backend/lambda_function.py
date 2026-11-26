import json

TICKETS = {
    "ACME-001": [
        {"ticket_id": "TK-1042", "status": "abierto", "asunto": "Falla de login SSO"},
        {"ticket_id": "TK-1038", "status": "resuelto", "asunto": "Timeout en exportación de reportes"},
        {"ticket_id": "TK-1029", "status": "abierto", "asunto": "Sincronización de usuarios con HRIS"},
    ],
    "GLOBEX-002": [
        {"ticket_id": "TK-1051", "status": "abierto", "asunto": "Límite de tasa en la API pública"},
        {"ticket_id": "TK-1044", "status": "pendiente", "asunto": "Configuración de webhooks"},
    ],
}


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def lambda_handler(event, context):
    # Requires "Lambda proxy integration" enabled on the GET method
    params = event.get("queryStringParameters") or {}
    client_id = (params.get("client_id") or "").upper()

    if not client_id:
        return response(400, {"error": "client_id is required"})

    tickets = TICKETS.get(client_id)
    if tickets is None:
        return response(404, {"error": f"No tickets found for {client_id}"})

    return response(200, {
        "client_id": client_id,
        "total_tickets": len(tickets),
        "tickets": tickets,
    })
