from pathlib import Path

from streamlit.testing.v1 import AppTest

from agent import Reply


def make_app(monkeypatch, ai=False, developer=False):
    monkeypatch.setenv("ENABLE_AI", "true" if ai else "false")
    if developer:
        monkeypatch.setenv("ENABLE_DEVELOPER_MODE", "true")
    else:
        monkeypatch.delenv("ENABLE_DEVELOPER_MODE", raising=False)
    monkeypatch.setenv("RAG_BACKEND", "tfidf")
    if ai:
        # Chat is mocked in these UI tests. Never call Groq with a real key.
        monkeypatch.setenv("GROQ_API_KEY", "test-only-not-a-real-key")
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()


def calculate_goa(app):
    app.selectbox(key="destination").select("Goa")
    next(b for b in app.button if b.label == "Calculate trip estimate").click().run()
    assert not app.exception


def test_demo_form(monkeypatch):
    app = make_app(monkeypatch)
    assert not app.exception
    calculate_goa(app)
    assert [(m.label, m.value) for m in app.metric] == [
        ("Per person", "₹11,800.00"), ("Group estimate", "₹47,200.00")]
    assert len(app.session_state.last_plan.itineraries[0]["days"]) == 4
    assert any("₹200.00 remaining" in s.value for s in app.success)
    assert any(b.label == "Download trip plan" for b in app.get("download_button"))


def test_evidence_hidden_until_enabled(monkeypatch):
    app = make_app(monkeypatch, developer=True)
    assert [t.label for t in app.tabs] == ["Trip planner", "AI assistant"]
    calculate_goa(app)
    app.toggle[0].set_value(True).run()
    assert not app.exception
    assert [t.label for t in app.tabs] == ["Trip planner", "AI assistant", "Evidence"]
    assert any("Tool execution trace" in m.value for m in app.markdown)
    assert any(b.label == "Export request report" for b in app.get("download_button"))
    app.toggle[0].set_value(False).run()
    assert [t.label for t in app.tabs] == ["Trip planner", "AI assistant"]
    assert not any(b.label == "Export request report" for b in app.get("download_button"))


def test_followup_preserves_plan_and_reset_keeps_limit(monkeypatch):
    async def fake_chat(query, history, **kwargs):
        return Reply("You can explore beaches and heritage areas in Goa. See the Itinerary tab for the verified plan.")

    monkeypatch.setattr("agent.chat", fake_chat)
    app = make_app(monkeypatch, ai=True)
    calculate_goa(app)
    app.chat_input[0].set_value("What else can I see in Goa?").run()
    assert not app.exception
    assert app.session_state.latest.estimates == []
    assert app.session_state.last_plan.estimates[0]["total_per_person"] == 11800
    assert app.session_state.ai_count == 1
    assert len(app.session_state.history) == 2
    assert any("See Trip planner for the verified itinerary." in m.value for m in app.markdown)
    next(b for b in app.button if b.label == "Clear trip & chat").click().run()
    assert not app.exception
    assert app.session_state.latest is None
    assert app.session_state.last_plan is None
    assert app.session_state.history == []
    assert app.session_state.ai_count == 1

def test_selectable_starting_city_and_expanded_destination(monkeypatch):
    app = make_app(monkeypatch)
    assert len(app.selectbox(key="starting_city").options) == 8
    assert len(app.selectbox(key="destination").options) == 20
    app.selectbox(key="starting_city").select("Lucknow")
    app.selectbox(key="destination").select("Nainital")
    app.number_input[0].set_value(2)
    app.number_input[1].set_value(2)
    next(b for b in app.button if b.label == "Calculate trip estimate").click().run()
    assert not app.exception
    result = app.session_state.last_plan
    assert result.estimates[0]["origin"] == "Lucknow"
    assert result.estimates[0]["destination"] == "Nainital"
    assert result.estimates[0]["total_per_person"] == 6700
    assert result.itineraries[0]["origin"] == "Lucknow"
    assert len(result.itineraries[0]["days"]) == 3


def test_shared_app_has_no_developer_controls_or_evidence(monkeypatch):
    app = make_app(monkeypatch)
    assert not app.exception
    assert not any(t.label == "Developer mode" for t in app.toggle)
    calculate_goa(app)
    assert [t.label for t in app.tabs] == ["Trip planner", "AI assistant"]
    assert not any(b.label == "Export request report" for b in app.get("download_button"))
    assert not any("Tool execution trace" in m.value for m in app.markdown)
    assert any(b.label == "Download trip plan" for b in app.get("download_button"))


def test_disabling_developer_flag_removes_previously_enabled_evidence(monkeypatch):
    app = make_app(monkeypatch, developer=True)
    calculate_goa(app)
    app.toggle[0].set_value(True).run()
    assert "Evidence" in [t.label for t in app.tabs]
    monkeypatch.setenv("ENABLE_DEVELOPER_MODE", "false")
    app.run()
    assert not app.exception
    assert not any(t.label == "Developer mode" for t in app.toggle)
    assert [t.label for t in app.tabs] == ["Trip planner", "AI assistant"]
    assert not any(b.label == "Export request report" for b in app.get("download_button"))


def test_beta_clarification_session_and_verified_group_plan(monkeypatch):
    app = make_app(monkeypatch, ai=True)
    app.chat_input[0].set_value("2 adult and 2 children wan to travvel dehli to amritsar with budget 40000").run()
    assert not app.exception
    assert app.session_state.latest.status == "clarify"
    assert app.session_state.history[-1]["pending_trip"]["fields"]["people"] == 4
    app.chat_input[0].set_value("3 nights, total budget").run()
    assert not app.exception
    result = app.session_state.last_plan
    assert result.estimates[0]["group_total_estimate"] == 30800
    assert result.estimates[0]["group_budget_remaining"] == 9200
    assert any("Group budget: ₹40,000.00 total" in x.value for x in app.caption)
