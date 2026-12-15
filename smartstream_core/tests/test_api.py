"""HTTP contract: auth, tenancy, quotas, SSRF gate, error hygiene."""

from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import select

from src.core.limiter import limiter
from src.core.security import hash_api_key
from src.models.db_models import AnalysisResult, AuditLog, Client
from tests.conftest import make_client

VIDEO = {"video_id": "ep_1", "video_url": "https://cdn.example.com/ep1.m3u8"}


async def test_register_returns_secrets_once_and_stores_only_hash(session_maker, api):
    res = api.post("/api/v1/clients/register")
    assert res.status_code == 201
    body = res.json()
    assert body["api_key"].startswith("ss_live_") and body["webhook_secret"]
    async with session_maker() as s:
        stored = (await s.scalars(select(Client))).one()
    assert stored.api_key_hash == hash_api_key(body["api_key"])
    assert body["api_key"] not in (stored.api_key_hash, stored.key_prefix)


async def test_register_is_rate_limited(session_maker, api):
    limiter.enabled = True
    codes = [api.post("/api/v1/clients/register").status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]


async def test_auth_rejects_missing_and_unknown_keys(session_maker, api):
    assert api.post("/api/v1/analyze", json=VIDEO).status_code == 401
    assert api.post("/api/v1/analyze", json=VIDEO, headers={"X-API-Key": "ss_live_nope"}).status_code == 401


async def test_analyze_queues_job_and_audits_the_video_url(session_maker, api, redis_pool):
    client, key = await make_client(session_maker)
    res = api.post("/api/v1/analyze", json=VIDEO, headers={"X-API-Key": key})
    assert res.status_code == 202 and res.json() == {"task_id": "job_1", "status": "queued"}
    assert redis_pool.enqueue_job.call_args.kwargs["client_id"] == client.id
    async with session_maker() as s:
        assert (await s.scalars(select(AuditLog))).one().video_url == VIDEO["video_url"]


async def test_analyze_blocks_internal_targets(session_maker, api):
    _, key = await make_client(session_maker)
    for field, url in [("video_url", "http://internal.test/a.m3u8"), ("webhook_url", "http://169.254.169.254/")]:
        res = api.post("/api/v1/analyze", json={**VIDEO, field: url}, headers={"X-API-Key": key})
        assert res.status_code == 400, field


async def test_analyze_rejects_file_scheme_outside_development(session_maker, api):
    _, key = await make_client(session_maker)
    res = api.post("/api/v1/analyze", json={**VIDEO, "video_url": "file:///etc/passwd"}, headers={"X-API-Key": key})
    assert res.status_code == 400


async def test_quota_exhausted_returns_402(session_maker, api):
    _, key = await make_client(session_maker, hours_used=5.0)
    assert api.post("/api/v1/analyze", json=VIDEO, headers={"X-API-Key": key}).status_code == 402


async def test_queue_down_returns_503(session_maker, api):
    _, key = await make_client(session_maker)
    api.app.state.redis_pool = None
    assert api.post("/api/v1/analyze", json=VIDEO, headers={"X-API-Key": key}).status_code == 503


async def test_results_are_private_to_their_owner(session_maker, api):
    owner, owner_key = await make_client(session_maker)
    _, other_key = await make_client(session_maker)
    async with session_maker() as s:
        s.add(AnalysisResult(task_id="t1", client_id=owner.id, video_id="ep_1", status="completed", payload={"x": 1}))
        await s.commit()

    assert api.get("/api/v1/analyze/t1", headers={"X-API-Key": owner_key}).json()["result"] == {"x": 1}
    with patch("src.api.routes.Job") as job_cls:
        job_cls.return_value.info = AsyncMock(return_value=MagicMock(kwargs={"client_id": owner.id}))
        assert api.get("/api/v1/analyze/t1", headers={"X-API-Key": other_key}).status_code == 404


async def test_pending_job_reports_progress_to_owner(session_maker, api):
    owner, key = await make_client(session_maker)
    with patch("src.api.routes.Job") as job_cls:
        job_cls.return_value.info = AsyncMock(return_value=MagicMock(kwargs={"client_id": owner.id}))
        job_cls.return_value.status = AsyncMock(return_value="in_progress")
        assert api.get("/api/v1/analyze/job_9", headers={"X-API-Key": key}).json()["status"] == "in_progress"
        job_cls.return_value.info = AsyncMock(return_value=None)
        assert api.get("/api/v1/analyze/job_9", headers={"X-API-Key": key}).status_code == 404


async def test_markers_endpoint_returns_latest_completed(session_maker, api):
    owner, key = await make_client(session_maker)
    async with session_maker() as s:
        s.add_all(
            [
                AnalysisResult(task_id="a", client_id=owner.id, video_id="ep_1", status="completed", payload={"v": 1}),
                AnalysisResult(task_id="b", client_id=owner.id, video_id="ep_1", status="completed", payload={"v": 2}),
                AnalysisResult(task_id="c", client_id=owner.id, video_id="ep_1", status="failed", error="x"),
            ]
        )
        await s.commit()
    assert api.get("/api/v1/videos/ep_1/markers", headers={"X-API-Key": key}).json() == {"v": 2}
    assert api.get("/api/v1/videos/other/markers", headers={"X-API-Key": key}).status_code == 404


async def test_profile_and_webhook_update(session_maker, api):
    _, key = await make_client(session_maker, hours_used=1.5)
    profile = api.get("/api/v1/clients/me", headers={"X-API-Key": key}).json()
    assert profile["hours_used"] == 1.5 and profile["quota_hours"] == 5.0
    hook = {"webhook_url": "https://example.com/hook"}
    ok = api.put("/api/v1/clients/webhook", json=hook, headers={"X-API-Key": key})
    assert ok.status_code == 200
    bad = api.put("/api/v1/clients/webhook", json={"webhook_url": "http://127.0.0.1/"}, headers={"X-API-Key": key})
    assert bad.status_code == 400


async def test_validation_errors_do_not_echo_input(session_maker, api):
    _, key = await make_client(session_maker)
    res = api.post("/api/v1/analyze", json={"video_id": "bad id!", "video_url": "x"}, headers={"X-API-Key": key})
    assert res.status_code == 422
    assert all(set(d) == {"loc", "msg", "type"} for d in res.json()["details"])


def test_security_headers_and_hidden_internals(api):
    res = api.get("/health")
    assert res.headers["x-frame-options"] == "DENY" and res.headers["x-content-type-options"] == "nosniff"
    assert api.get("/admin/").status_code == 404  # admin is off without ADMIN_PASSWORD
