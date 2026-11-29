"""Conversation continuity, grounded history extraction and patient isolation."""
import json

from tests.conftest import register


def _login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _send(client, h, cid, text):
    r = client.post(f"/api/consultations/{cid}/messages", json={"content": text}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _context(fake_llm) -> str:
    """The context (system) message AIRA sent to the LLM on the latest turn."""
    return fake_llm.calls[-1][1]["content"]


def test_messages_persist_across_sessions_and_reopen(client, fake_llm):
    h = register(client, "cont@example.com")
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a sore throat")
    _send(client, h, cid, "It started 2 days ago")
    assert client.post(f"/api/consultations/{cid}/complete", headers=h).status_code == 200

    # a completed consultation cannot receive messages until it is reopened
    assert client.post(f"/api/consultations/{cid}/messages", json={"content": "hello"}, headers=h).status_code == 409

    # new login = new session (simulates closing the browser / page refresh)
    h2 = _login(client, "cont@example.com")
    detail = client.get(f"/api/consultations/{cid}", headers=h2).json()
    assert [m["content"] for m in detail["messages"] if m["role"] == "user"] == ["I have a sore throat", "It started 2 days ago"]

    reopened = client.post(f"/api/consultations/{cid}/reopen", headers=h2).json()
    assert reopened["status"] == "active" and reopened["ended_at"] is None
    _send(client, h2, cid, "Now I also have a mild fever")
    final = next(m["content"] for m in fake_llm.calls[-1] if m["role"] == "user")
    assert "PATIENT: I have a sore throat" in final  # earlier messages still in context (as a transcript)
    assert final.split("THE PATIENT'S LATEST MESSAGE")[1].strip().splitlines()[1] == "Now I also have a mild fever"
    assert "REOPENED" in _context(fake_llm)


def test_long_conversation_keeps_older_answers(client, fake_llm):
    h = register(client, "long@example.com")
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a headache that started this morning")
    for i in range(7):
        _send(client, h, cid, f"Additional detail number {i}")
    context = _context(fake_llm)
    recent_user = [m["content"] for m in fake_llm.calls[-1] if m["role"] == "user"]
    # the first message has left the 10-message window ...
    assert "I have a headache that started this morning" not in recent_user
    # ... but is kept in compressed form, together with the questions already answered
    assert "Earlier in this consultation" in context and "headache that started this morning" in context
    assert "ALREADY asked" in context and "How long have you had it?" in context
    meta = client.get(f"/api/consultations/{cid}", headers=h).json()["messages"][-1]["meta"]
    assert meta["patient_context_used"]["earlier_messages_compressed"] > 0


def test_stated_condition_saved_even_if_llm_misses_it(client, fake_llm):
    # the fake LLM never extracts eczema; the rule-based detector must catch the explicit statement
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = _send(client, h, cid, "I was diagnosed with eczema last year")
    assert {"type": "condition", "name": "Eczema"} in turn["history_updates"]


def test_llm_cannot_invent_history(client, fake_llm, monkeypatch):
    original = fake_llm.chat

    def inventing_llm(messages, json_schema=None, temperature=None):
        out = json.loads(original(messages, json_schema, temperature))
        out["extracted"]["conditions"] = [{"name": "Diabetes", "status": "active"}]  # not mentioned by the patient
        out["extracted"]["medications"] = [{"name": "Metformin"}]
        return json.dumps(out)

    monkeypatch.setattr(fake_llm, "chat", inventing_llm)
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = _send(client, h, cid, "I have a cough")
    assert turn["history_updates"] == []
    history = client.get("/api/history", headers=h).json()
    assert history["conditions"] == [] and history["medications"] == []


def test_negated_condition_not_saved(client, fake_llm):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = _send(client, h, cid, "I don't have asthma but I have a cough")  # the fake LLM extracts 'Asthma' because the word appears
    assert turn["history_updates"] == []


def test_previous_assessment_labelled_not_a_diagnosis(client, fake_llm):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a cough")
    _send(client, h, cid, "For 3 days")  # fake LLM produces an assessment ("viral infection")
    client.post(f"/api/consultations/{cid}/complete", headers=h)
    cid2 = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid2, "My cough is back")
    context = _context(fake_llm)
    assert "NOT confirmed diagnoses" in context
    assert "BACKGROUND HISTORY" in context and "THIS CONSULTATION (current complaint)" in context


def test_patient_memory_is_isolated(client, fake_llm):
    ha = register(client, "alice@example.com")
    cid_a = client.post("/api/consultations", json={}, headers=ha).json()["id"]
    _send(client, ha, cid_a, "I have a rash on my purple toes after hiking in Zanzibar")
    client.post(f"/api/consultations/{cid_a}/complete", headers=ha)

    hb = register(client, "bob@example.com")
    cid_b = client.post("/api/consultations", json={}, headers=hb).json()["id"]
    _send(client, hb, cid_b, "I have a rash on my toes after hiking")
    everything_sent_for_b = json.dumps(fake_llm.calls[-1])
    assert "Zanzibar" not in everything_sent_for_b and "purple" not in everything_sent_for_b
    # and Bob cannot open or reopen Alice's consultation
    assert client.get(f"/api/consultations/{cid_a}", headers=hb).status_code == 404
    assert client.post(f"/api/consultations/{cid_a}/reopen", headers=hb).status_code == 404


def test_repeated_reply_is_retried_and_answered_questions_dropped(client, fake_llm):
    # The fake LLM gives the same reply and the same questions every turn (like the real failure seen in testing)
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a sore throat")
    calls_before = len(fake_llm.calls)
    turn = _send(client, h, cid, "It started yesterday")
    assert len(fake_llm.calls) - calls_before == 3  # two retries with a corrective instruction
    assert "repeats your previous reply" in fake_llm.calls[-1][-1]["content"]
    # the copied text is never shown again to the patient
    first_reply = client.get(f"/api/consultations/{cid}", headers=h).json()["messages"][1]["meta"]["reply"]
    assert turn["assistant_message"]["meta"]["reply"] != first_reply
    # questions the patient already answered are not asked again
    assert turn["assistant_message"]["meta"]["follow_up_questions"] == []
    assert turn["assistant_message"]["meta"]["patient_context_used"]["repetition_retried"] is True


def test_latest_message_and_given_answers_are_explicit(client, fake_llm):
    """Regression for the repeated-question bug: the model must see the latest answer and the Q->A pairs."""
    h = register(client, "latest@example.com")
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a sore throat and mild fever")
    n = len(fake_llm.calls)
    _send(client, h, cid, "No wheezing and my asthma is not worse")
    first_attempt = fake_llm.calls[n]
    final = first_attempt[-1]
    assert final["role"] == "user"
    assert "ANSWERS THE PATIENT HAS ALREADY GIVEN" in final["content"]
    assert 'patient said: "No wheezing and my asthma is not worse"' in final["content"]
    assert final["content"].rstrip().split("=== YOUR TASK ===")[0].rstrip().endswith("No wheezing and my asthma is not worse")
    # assistant turns are no longer replayed as separate chat messages the model could copy
    assert not any(m["role"] == "assistant" for m in first_attempt)
