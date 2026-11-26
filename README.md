# Bedrock Agent privado con AWS PrivateLink

Lab de AWS que construye un Amazon Bedrock Agent capaz de consultar una API interna privada sin que ningún tramo del flujo pase por internet. Un cliente dentro de una subnet sin salida a internet invoca al agente por el VPC endpoint `bedrock-agent-runtime`. El agente usa un Action Group cuya Lambda consulta una API Gateway en modo PRIVATE por el endpoint `execute-api`.

📝 Artículo paso a paso en dev.to: [Construí un Bedrock Agent que jamás toca internet]([<LINK_ARTICULO>](https://dev.to/franciscojeg78/construi-un-bedrock-agent-que-jamas-toca-internet-170k))

![Arquitectura del lab](diagram/arquitectura-bedrock-privatelink.png)

> Lab de una sola AZ con datos simulados. Sirve para entender el patrón de red, no es una arquitectura lista para producción.

## Flujo

1. `lab-agent-client` (Lambda en la subnet privada) llama a `InvokeAgent`. Private DNS resuelve `bedrock-agent-runtime.us-east-1.amazonaws.com` a la IP privada del endpoint.
2. El endpoint entrega la petición al Bedrock Agent por PrivateLink.
3. El agente invoca la Lambda del Action Group. Esta llamada la hace Bedrock a través del servicio Lambda: no pasa por tus VPC endpoints.
4. `lab-agent-action-group` (con ENI en la subnet) llama a la API privada. Private DNS la resuelve al endpoint `execute-api`.
5. El endpoint entrega la petición a la API Gateway PRIVATE. La resource policy solo acepta tráfico de ese endpoint.
6. API Gateway invoca `lab-tickets-backend`, que devuelve los tickets en JSON.

## Contenido del repositorio

| Ruta | Qué contiene |
|---|---|
| `lambdas/lab-tickets-backend/` | Backend que simula un sistema interno de tickets |
| `lambdas/lab-agent-action-group/` | Lambda del Action Group: llama a la API privada y registra la IP resuelta |
| `lambdas/lab-agent-client/` | Cliente dentro de la VPC que invoca al agente |
| `policies/api-gateway-resource-policy.json` | Resource policy de la API (Allow + Deny por `aws:sourceVpce`) |
| `policies/lab-agent-client-invoke-agent.json` | Política inline del rol del cliente |
| `policies/lab-agent-action-group-resource-policy.json` | Referencia del permiso que permite a Bedrock invocar la Lambda |
| `agent/instructions.txt` | Instrucciones del agente |
| `agent/function-schema.json` | Definición de la función `consultar_tickets` |
| `events/` | Eventos de prueba para cada Lambda |
| `tests/` | Pruebas locales con AWS simulado |
| `diagram/` | Diagrama en PNG y SVG |

Los archivos se llaman `lambda_function.py` para que funcionen con el handler por defecto de la consola (`lambda_function.lambda_handler`).

## Requisitos

- Cuenta AWS con permisos para VPC, Lambda, API Gateway, Bedrock e IAM.
- Región `us-east-1`.
- Formulario de primer uso de Anthropic completado en Bedrock (se hace desde el playground con Claude Haiku 4.5).
- Todo se configura desde la consola. No se necesita CLI ni IaC.

## Setup resumido

El detalle de cada paso está en el artículo. Orden general:

| Paso | Qué crear | Puntos que no hay que olvidar |
|---|---|---|
| 0 | AWS Budget | Alerta antes de crear recursos con cobro por hora |
| 1 | VPC `10.0.0.0/16`, subnet `10.0.1.0/24`, security groups `lab-lambda-sg` y `lab-vpce-sg`, endpoints `bedrock-agent-runtime` y `execute-api` | Habilitar **DNS hostnames** en la VPC. Sin IGW ni NAT. Private DNS activo en ambos endpoints |
| 2 | `lab-tickets-backend`, API REST **Private**, recurso `/tickets` con GET, resource policy, stage `prod` | Activar **Lambda proxy integration**. Hacer Deploy después de cada cambio de policy |
| 3 | `lab-agent-action-group`, agente con Claude Haiku 4.5, permiso para Bedrock, Action Group, Prepare | Variable `API_ID`, timeout 30 s, `AWSLambdaVPCAccessExecutionRole`, Source ARN del agente en el permiso |
| 4 | `lab-agent-client` | Variables `AGENT_ID` y `AGENT_ALIAS_ID=TSTALIASID`, timeout 60 s, política inline `bedrock:InvokeAgent`, configuración de VPC |

### Variables de entorno

| Lambda | Variable | Valor |
|---|---|---|
| `lab-agent-action-group` | `API_ID` | ID de la API privada (primera parte de la Invoke URL) |
| `lab-agent-client` | `AGENT_ID` | ID del agente |
| `lab-agent-client` | `AGENT_ALIAS_ID` | `TSTALIASID` (alias de prueba del borrador) |

### Placeholders

| Placeholder | Dónde se obtiene | Dónde se reemplaza |
|---|---|---|
| `<YOUR_VPCE_ID>` | VPC > Endpoints > `lab-execute-api` | `policies/api-gateway-resource-policy.json` |
| `<YOUR_ACCOUNT_ID>` | Menú de la cuenta en la consola | Políticas IAM y de recurso |
| `<AGENT_ID>` | Bedrock > Agents > Agent overview | Política del cliente, permiso de la Lambda y variable `AGENT_ID` |

## Validación

1. Invoca `lab-agent-client` con `events/agent-client.json`. La respuesta debe mencionar 2 tickets de GLOBEX-002.
2. En CloudWatch Logs, las líneas `resolved_ip` de `lab-agent-client` y `lab-agent-action-group` deben mostrar IPs `10.0.1.x`.
3. Desde tu computador, `curl` a la Invoke URL debe fallar (normalmente HTTP 403): la API no tiene endpoint público.
4. Con `events/agent-client-unknown.json` el agente debe responder que no encontró tickets, sin inventar datos.

## Pruebas locales

```bash
pip install boto3
python -m unittest discover tests
```

Las pruebas simulan DNS, HTTP y el cliente de Bedrock. No usan credenciales ni crean recursos.

## Costos

Menos de USD 0.50 si limpias al terminar. Los dos VPC Interface Endpoints cobran por hora aunque no se usen. Bedrock cobra por tokens y cada pregunta al agente usa varios miles. Revisa los precios vigentes de PrivateLink y Bedrock antes de empezar.

## Limitaciones

| Limitación | Mejora para producción |
|---|---|
| Una sola AZ | Subnets y endpoints en al menos dos AZ |
| Alias `TSTALIASID` | Alias versionado del agente |
| Endpoint policies en Full access | Policies restrictivas por acción y recurso |
| Datos simulados | Servicio interno real detrás de un NLB o VPC Lattice |
| Inference profile US | Modelo en región única si hay requisitos de residencia de datos |
| Configuración manual | La misma arquitectura en CDK o Terraform |

## Limpieza

| # | Recurso | Nota |
|---|---|---|
| 1 | VPC Endpoints `lab-bedrock-agent-runtime` y `lab-execute-api` | Primero: detiene el cobro por hora |
| 2 | Agente `lab-agente-soporte-interno` | |
| 3 | Lambdas `lab-agent-client`, `lab-agent-action-group` y `lab-tickets-backend` | Las ENIs pueden tardar en liberarse |
| 4 | API `lab-internal-tickets-api` | |
| 5 | Security groups `lab-vpce-sg` y `lab-lambda-sg` | Si falla, espera a que se liberen las ENIs |
| 6 | Subnet `lab-private-subnet` | |
| 7 | VPC `lab-privatelink-vpc` | |
| 8 | Log groups `/aws/lambda/lab-*` | No se borran solos |
| 9 | Roles de IAM creados por la consola | No se borran solos |
| 10 | Budget (opcional) | |

## Autor

Francisco Escobar, AWS Community Builder (Networking and Content Delivery).

Íconos del diagrama: AWS Architecture Icons (paquete npm `aws-icons`).

## Licencia

[MIT](LICENSE)
