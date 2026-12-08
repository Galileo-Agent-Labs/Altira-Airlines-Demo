from backend import presenter

IDS = {"console": "https://console.example", "org": "acme", "project_id": "p1", "log_stream_id": "s1",
       "dashboard_id": "d1", "queue_id": "q1", "sam_session": "sam1", "sam_trace": "t9", "jordan_session": "",
       "queue_template_ids": ["t1"]}


def test_tabs_fill_ids_and_keep_app_for_the_browser():
    tabs = {t["id"]: t for t in presenter.tabs(IDS)}
    assert tabs["app"]["url"] == "{app}/"
    assert tabs["logs"]["url"].startswith("https://console.example/acme/project/p1/agent-streams/s1?")
    assert "/sessions/sam1?" in tabs["sam"]["url"] and "traceId=t9" in tabs["sam"]["url"]
    assert "dashboardId=d1" in tabs["trends"]["url"]
    assert tabs["queues"]["url"] == "https://console.example/acme/annotation-queues"


def test_tabs_missing_an_id_are_blank():
    tabs = {t["id"]: t for t in presenter.tabs({**IDS, "sam_trace": "", "dashboard_id": ""})}
    assert tabs["sam"]["url"] == ""
    assert tabs["trends"]["url"] == ""
    assert tabs["control"]["url"]
