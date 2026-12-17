import json

import pytest

from notice_analyzer.config import Settings
from notice_analyzer.criteria.draft import NOTICE_CHAR_LIMIT, draft_criteria
from notice_analyzer.rubric import Item, Rubric, Source


class FakeText:
    def __init__(self, reply: str):
        self.reply = reply
        self.last_system = ""
        self.last_user = ""

    def complete(self, system: str, user: str) -> str:
        self.last_system, self.last_user = system, user
        return self.reply


class Fake(FakeText):
    def __init__(self, data):
        super().__init__("```json\n" + json.dumps(data, ensure_ascii=False) + "\n```")


def rubric_with_item(이름: str, 배점: float) -> Rubric:
    return Rubric(유형="A", 평가단계="서면", 총점=100, 항목=[Item(대항목=이름, 배점=배점)], 출처=Source(파일="평가표.hwp"))


def run(data, write_layers=True, rubrics=None, text="공고 글"):
    return draft_criteria(Fake(data), text, rubrics or [], "PBLN_1", "x", write_layers=write_layers)


def test_numbers_assigned_by_code_and_owner_normalized():
    c = run({"요구": [{"번호": "R9", "문장": "a", "출처": "공고 1장", "담당": "S2(주)"},
                     {"문장": "b", "출처": "", "담당": "S10"},
                     {"문장": "c", "출처": "평가표", "담당": "s3"}]})
    assert [(r.번호, r.담당, r.출처) for r in c.요구] == [("R01", "S2", "공고 1장"), ("R02", "기타", ""), ("R03", "S3", "평가표")]


def test_layers_kept_when_cloud_model():
    c = run({"항목": [{"코드": "S1", "배점": 20, "층1": "x"}]})
    assert c.항목[0].층1 == "x"


def test_layers_dropped_when_local_model():
    c = run({"항목": [{"코드": "S1", "배점": 20, "층1": "x"}]}, write_layers=False)
    assert c.항목[0].층1 == ""


def test_layers_prompt_only_when_cloud():
    cloud, local = Fake({}), Fake({})
    draft_criteria(cloud, "글", [], "P", "x", write_layers=True)
    draft_criteria(local, "글", [], "P", "x", write_layers=False)
    assert "층1" in cloud.last_system
    assert "층1" not in local.last_system


def test_rubric_scores_go_into_prompt():
    fake = Fake({})
    draft_criteria(fake, "글", [rubric_with_item("기술성", 30)], "P", "x", write_layers=True)
    assert "기술성" in fake.last_user and "30" in fake.last_user


def test_notice_text_cut_to_limit():
    fake = Fake({})
    draft_criteria(fake, "ㅋ" * (NOTICE_CHAR_LIMIT + 100), [], "P", "x", write_layers=True)
    assert fake.last_user.count("ㅋ") == NOTICE_CHAR_LIMIT


def test_prompt_carries_definitions_and_rules():
    fake = Fake({})
    draft_criteria(fake, "글", [], "P", "x", write_layers=True)
    for needle in ("요구 문장", "S1", "S9", "G1", "G5", "이전 수혜", "SW/HW", "가점"):
        assert needle in fake.last_system


def test_missing_keys_get_defaults():
    c = run({})
    assert c.요구 == [] and c.관문 == []
    assert [(i.코드, i.배점) for i in c.항목] == [(f"S{n}", None) for n in range(1, 10)]
    assert c.한도.분량한도.값 is None and c.한도.필수표 == []
    assert (c.공고ID, c.범위, c.유형, c.상태) == ("PBLN_1", "x", "", "초안")


def test_gate_codes_normalized():
    c = run({"관문": [{"코드": "g2(양식)", "문장": "a"}, {"코드": "공고 의무", "문장": "b"}],
             "요구": [{"문장": "a", "출처": "s", "담당": "S1", "관문": ["g1", "G9", "G1"]}]})
    assert [g.코드 for g in c.관문] == ["G2", "의무"]
    assert [g.id for g in c.관문] == ["G2-1", "의무-1"]
    assert c.요구[0].관문 == ["G1"]


def test_requirement_gate_unknown_labels_dropped_but_duty_kept():
    c = run({"요구": [{"문장": "a", "출처": "s", "담당": "S1", "관문": ["없음", "-", "G9", "g4", None]},
                     {"문장": "b", "출처": "s", "담당": "S1", "관문": [" 의무 ", "G2"]}]})
    assert [r.관문 for r in c.요구] == [["G4"], ["의무", "G2"]]


def test_items_completed_and_ordered():
    c = run({"항목": [{"코드": "S3", "배점": 40}, {"코드": "S1", "배점": 60}]})
    assert [(i.코드, i.배점) for i in c.항목] == [("S1", 60), ("S2", None), ("S3", 40)] + [(f"S{n}", None) for n in range(4, 10)]


def test_duplicate_item_codes_raise():
    with pytest.raises(ValueError, match="겹친다"):
        run({"항목": [{"코드": "S1", "배점": 60}, {"코드": "S1(주)", "배점": 40}]})


def test_limit_non_number_becomes_none_and_keeps_text():
    c = run({"한도": {"분량한도": {"값": "30쪽", "단위": "쪽", "원문": "30쪽 이내", "출처": "공고 2장"},
                     "지원한도": {"값": 5000, "단위": "만원"},
                     "부담비율": {"값": None, "단위": "%", "공고에없음": True},
                     "필수표": [{"이름": "공통지표", "최소개수": 1, "출처": "양식"}]}})
    assert c.한도.분량한도.값 is None and c.한도.분량한도.원문 == "30쪽 이내"
    assert c.한도.지원한도.값 == 5000
    assert c.한도.부담비율.공고에없음 is True
    assert c.한도.필수표[0].이름 == "공통지표"


def test_type_and_sources():
    c = run({"유형": "실증형", "자료": [{"종류": "공고", "있음": True, "위치": "공고문.hwp"}]})
    assert c.유형 == "실증형" and c.자료[0].위치 == "공고문.hwp"


def test_non_number_score_becomes_none():
    assert run({"항목": [{"코드": "S1", "배점": "20점"}]}).항목[0].배점 is None


def test_bad_item_code_raises():
    with pytest.raises(ValueError):
        run({"항목": [{"코드": "S10", "배점": 5}]})


def test_unparseable_reply_raises():
    with pytest.raises(ValueError):
        draft_criteria(FakeText("모르겠습니다"), "글", [], "P", "x", write_layers=True)


def test_non_object_top_level_raises():
    with pytest.raises(ValueError):
        draft_criteria(FakeText("[1, 2]"), "글", [], "P", "x", write_layers=True)


def test_settings_criteria_fields_default_and_load(tmp_path, monkeypatch):
    s = Settings(llm_base_url="u", llm_model="m", llm_api_key=None, llm_timeout=1)
    assert (s.criteria_llm_base_url, s.criteria_llm_model, s.criteria_llm_api_key) == ("", "", None)
    env = tmp_path / ".env"
    env.write_text("CRITERIA_LLM_BASE_URL=http://c/v1\nCRITERIA_LLM_MODEL=cm\nCRITERIA_LLM_API_KEY=k\n", encoding="utf-8")
    for k in ("CRITERIA_LLM_BASE_URL", "CRITERIA_LLM_MODEL", "CRITERIA_LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    s = Settings.load(env)
    assert (s.criteria_llm_base_url, s.criteria_llm_model, s.criteria_llm_api_key) == ("http://c/v1", "cm", "k")
