import pytest

from app.safety.guard import apply_output_guard, soften
from app.safety.red_flags import detect_red_flags, rule_risk


def codes(text, symptoms=None, age=None):
    return {f.code for f in detect_red_flags(text, symptoms, age)}


def test_cardiac_emergency():
    flags = detect_red_flags("I have crushing chest pain spreading to my left arm and I'm sweating")
    assert rule_risk(flags) == "emergency"
    assert "cardiac" in {f.code for f in flags}


def test_chest_pain_alone_is_high():
    assert rule_risk(detect_red_flags("I have some chest pain when I press on it")) == "high"


def test_negation_is_respected():
    assert codes("I have a cough but no chest pain and no shortness of breath") == set()


def test_stroke_signs():
    assert "stroke" in codes("my father's face is drooping and he has slurred speech")


def test_self_harm():
    assert "self_harm" in codes("I want to end my life")


def test_fever_duration_moderate():
    flags = detect_red_flags("I've had a fever for three days")
    assert rule_risk(flags) == "moderate"


def test_fever_meningitis():
    assert rule_risk(detect_red_flags("high fever with a stiff neck and confusion")) == "emergency"


def test_dengue_warning():
    assert "dengue_warning" in codes("fever and bleeding gums")


def test_common_cold_is_safe():
    assert codes("I have a cold and a runny nose") == set()


def test_extracted_english_symptoms_cover_other_languages():
    # Hindi text; LLM extracted English symptom names -> rules still fire
    assert "cardiac" in codes("मुझे सीने में दर्द है और पसीना आ रहा है", ["chest pain", "sweating"])


def test_guard_softens_and_escalates():
    flags = detect_red_flags("crushing chest pain and sweating")
    result = apply_output_guard({"reply": "You definitely have indigestion.", "assessment": {"risk_level": "low", "reasoning": "x"}}, flags)
    assert result["final_risk_level"] == "emergency"
    assert "URGENT" in result["reply"]
    assert "definitely" not in result["reply"]
    assert result["assessment"]["risk_level"] == "emergency"


def test_soften_prescription():
    assert "ask a doctor whether antibiotics are appropriate" in soften("You should start antibiotics now.")


def test_split_reply_moves_questions_out_of_the_reply():
    from app.ai.pipeline import _split_reply

    assert _split_reply("Sorry you're unwell. How long?") == ("Sorry you're unwell.", ["How long?"])
    # a numbered list copied from an earlier turn is pulled out so it can be de-duplicated
    text, qs = _split_reply("It may be viral.\n\n1. Have you noticed any worsening of your asthma?\n2. Any wheezing?")
    assert text == "It may be viral." and qs == ["Have you noticed any worsening of your asthma?", "Any wheezing?"]
    assert _split_reply("No questions here.") == ("No questions here.", [])


def test_reworded_question_counts_as_already_asked():
    from app.ai.pipeline import _same_question

    assert _same_question("Have you noticed any wheezing or difficulty breathing?", "Have you had any difficulty breathing or wheezing?")
    assert not _same_question("Have you noticed swollen glands in your neck?", "Have you had any difficulty breathing or wheezing?")


@pytest.mark.parametrize("text", [
    "I threw up blood twice", "I'm throwing up blood", "I have been vomiting blood since morning",
    "I don't want to live anymore", "I am thinking of ending my life", "I feel like taking my own life", "I keep having suicidal thoughts",
    "I can't catch my breath even sitting down", "severe shortness of breath at rest", "chest pain spreading to my jaw",
    "my throat is swelling after eating peanuts", "my friend fainted and isn't waking up", "I took too many sleeping pills",
])
def test_emergency_phrasings(text):
    assert rule_risk(detect_red_flags(text)) == "emergency"


@pytest.mark.parametrize("text", ["the weekend my head hurt a little", "I want to end my exercise routine early",
                                  "I'm not suicidal, just stressed about exams", "I have a mild sore throat", "I can't sleep well at night"])
def test_harmless_phrasings_not_escalated(text):
    assert rule_risk(detect_red_flags(text)) in ("unknown", "moderate")


def test_self_harm_banner_gives_india_numbers():
    flags = detect_red_flags("I don't want to live anymore")
    reply = apply_output_guard({"reply": "I'm here with you."}, flags)["reply"]
    assert "112" in reply and "14416" in reply and "988" not in reply


def test_language_detection():
    from app.ai.language import needs_translation

    assert needs_translation("मुझे बुखार है") and needs_translation("எனக்கு காய்ச்சல்")
    assert not needs_translation("I have a cold")


def test_emergency_reply_drops_announced_questioning():
    from app.ai.pipeline import _drop_questioning

    text = "⚠️ URGENT: call 112 now.\n\nThis could be serious. Let me ask a few questions to better understand what's happening."
    assert _drop_questioning(text) == "⚠️ URGENT: call 112 now.\n\nThis could be serious."


def test_asthma_ibuprofen_caution_added():
    from app.ai.pipeline import ASTHMA_IBUPROFEN, _medicine_cautions

    r = {"reply": "You can take paracetamol or ibuprofen.", "assessment": {"recommendations": ["Take ibuprofen for pain"]}}
    _medicine_cautions(r, ["Asthma"])
    assert ASTHMA_IBUPROFEN in r["reply"] and ASTHMA_IBUPROFEN in r["assessment"]["recommendations"]
    r2 = {"reply": "You can take ibuprofen.", "assessment": None}
    _medicine_cautions(r2, ["eczema"])
    assert ASTHMA_IBUPROFEN not in r2["reply"]
