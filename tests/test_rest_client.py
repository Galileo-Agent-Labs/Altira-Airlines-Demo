"""GalileoREST resolves operations from the stack's OpenAPI spec."""
import httpx
import pytest

from _common import GalileoREST

SPEC = {
    "servers": [{"url": "https://api.example.test/v2"}],
    "paths": {
        "/annotation_queues": {"post": {
            "operationId": "create_annotation_queue_annotation_queues_post",
            "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/QueueCreate"}}}},
        }},
        "/annotation_queues/{queue_id}/records": {"post": {"operationId": "add_records_to_annotation_queue_post"}},
    },
    "components": {"schemas": {"QueueCreate": {
        "properties": {"name": {}, "project_id": {}, "template_ids": {}},
        "required": ["name", "project_id"],
    }}},
}


@pytest.fixture
def rest(monkeypatch):
    monkeypatch.setenv("GALILEO_API_URL", "https://api.example.test")
    monkeypatch.setenv("GALILEO_API_KEY", "test-key")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/openapi.json":
            return httpx.Response(200, json=SPEC)
        if request.url.path == "/v2/annotation_queues":
            return httpx.Response(200, json={"id": "q1"})
        return httpx.Response(404)

    r = GalileoREST()
    r.client = httpx.Client(base_url=r.base, headers=r.client.headers, transport=httpx.MockTransport(handler))
    r.calls = calls
    return r


def test_finds_operations_with_the_server_prefix(rest):
    op = rest.find("create_annotation_queue", method="POST")
    assert op["path"] == "/v2/annotation_queues"
    assert rest.find("add_records_to_annotation_queue")["path"] == "/v2/annotation_queues/{queue_id}/records"
    assert rest.find("does_not_exist") is None


def test_body_keeps_only_accepted_fields_and_checks_required(rest):
    op = rest.find("create_annotation_queue")
    body = rest.body_for(op, {"name": "Compensation review", "project_id": "p", "run_id": "x", "template_ids": ["t"]})
    assert body == {"name": "Compensation review", "project_id": "p", "template_ids": ["t"]}
    with pytest.raises(RuntimeError, match="needs \\['project_id'\\]"):
        rest.body_for(op, {"name": "x"})


def test_call_sends_the_api_key_header(rest):
    op = rest.find("create_annotation_queue")
    assert rest.call(op, json={"name": "x", "project_id": "p"}) == {"id": "q1"}
    assert rest.calls[-1].headers["Galileo-API-Key"] == "test-key"
