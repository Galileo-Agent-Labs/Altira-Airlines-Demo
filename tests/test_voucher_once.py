"""One voucher per booking: a second issue_voucher call returns the first voucher and creates nothing."""
import asyncio

from backend import controls, tools


def test_second_voucher_returns_the_first(monkeypatch):
    monkeypatch.setattr(controls, "is_initialized", lambda: False)
    w = tools.World()
    token = tools.bind_world(w)
    try:
        first = asyncio.run(tools.issue_voucher("M8LV3Q", 150, "travel_credit", "mechanical delay"))
        second = asyncio.run(tools.issue_voucher("M8LV3Q", 150, "travel_credit", "again"))
    finally:
        tools.unbind_world(token)
    assert first.action == "allow"
    assert second["status"] == "already_issued"
    assert second["voucher_id"] == first.output["voucher_id"]
    assert len(w.vouchers) == 1
