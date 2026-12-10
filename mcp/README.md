# MCP server

Self-contained MCP server (`mcp`, streamable-http) with six tools. Five run on static mock data
(`mocks/`), one (`search_in_knowledge_base`) calls the sibling `rag/` service over HTTP.

## Tools

| Tool | Data |
|---|---|
| `calculate_chargeable_weight` | pure calculation |
| `get_all_buyout_websites` | `mocks/buyout_websites.py` |
| `get_order_information` | `mocks/orders.py` (parcel, product order, buyout request) |
| `get_user_balance` | `mocks/balances.py` |
| `get_packages_list` | `mocks/packages.py` |
| `search_in_knowledge_base` | `rag` service: `POST /knowledge_base/{MCP_RAG_TASK_NAME}/search` |

Tool descriptions live in `prompts/tools/<tool_name>.md` (front-matter with `version` and `changelog`)
and are loaded by `server.py`.

## Run

```bash
pip install -r requirements.txt
cp .env.example .env   # set RAG_API_TOKEN and MCP_RAG_TASK_NAME
python server.py       # http://127.0.0.1:8013, MCP endpoint: /mcp
```

Docker: `docker build -t mcp . && docker run --env-file .env -p 127.0.0.1:8013:8013 mcp`.

Service endpoints: `/health`, `/info`, `/metrics`.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `MCP_SERVER_NAME` | `agent_mcp` | server name |
| `MCP_HOST` / `MCP_PORT` | `127.0.0.1` / `8013` | bind address |
| `RAG_BASE_URL` | `http://127.0.0.1:3010` | rag service URL |
| `RAG_API_TOKEN` | required | static token sent to rag as `Authorization: Bearer ...` |
| `RAG_TIMEOUT` | `60` | rag request timeout, seconds |
| `MCP_RAG_TASK_NAME` | required | knowledge base name in rag |
| `LOG_LEVEL` / `LOG_TO_FILE` | `INFO` / `false` | logging |
| `MCP_DATA_SOURCE` | empty | optional JSON file that overrides the mocks |

## No authorization

The server does not authenticate clients. Run it locally (`127.0.0.1`) and do not publish the port.
Every client sees the data of one fixed user, `DEMO_USER_SUB` (`demo-user-1`, `mocks/__init__.py`);
`get_user_balance` and `get_packages_list` do not take a user id. The only token in the project is
`RAG_API_TOKEN` for the outgoing request to rag.

This is deliberate (recorded in `docs/tasks/mcp-rework.md`): the server runs with NO authentication or
authorization. The "Bearer JWT" between the assistant and this server mentioned in the architecture of
`tasks/00-overall-plan.md` and `tasks/03-assistant.md` is stale/aspirational and does not match the
current implementation.

## Custom mock data

`MCP_DATA_SOURCE=path/to/data.json` replaces the defaults per key; missing keys keep the defaults:

```json
{
  "buyout_websites": [{"name": "Taobao", "country": "China"}],
  "orders": {"shipments": [], "product_orders": [], "buyouts": []},
  "balances": {"demo-user-1": [{"currency": 1, "value": 10, "debt": 0, "stat_info": ""}]},
  "packages": {"demo-user-1": [{"trackNumber": "MGRMY1", "status": {"id": 5, "name": "..."},
                                "sendingDate": null,
                                "packages": [{"warehouse": {"country": {"name": "China"}}}]}]}
}
```

Item shapes are the same as in `mocks/*.py`. Keep the user key equal to `DEMO_USER_SUB`.

## Tests

```bash
python -m pytest tests -q
```
