from __future__ import annotations

import random
from datetime import datetime, timedelta

from app.services.chat.life_updates import detect_life_update
from app.services.chat.prompt_builder import EventContext, PromptContext, build_messages, build_system_prompt
from app.services.chat.reply_shape import LONG_USER_MESSAGE, ReplyPlan, plan_reply
from app.services.persona.stats import StyleMessage, compute_stats, select_examples, situation_tag


def _conv() -> list[StyleMessage]:
    t = datetime(2021, 5, 3, 20, 0)
    pairs = [
        ("오늘 너무 힘들었어", ["우리 딸 고생했네ㅠㅠ", "엄마가 맛있는 거 해줄게"]),
        ("엄마 뭐해?", ["밥 먹었니? ㅎㅎ", "엄마는 티비 봐 😊"]),
        ("나 감기 걸린 것 같아", ["약 먹고 푹 자", "조심히 다녀와~"]),
        ("시험 합격했어!", ["우리 딸 최고야 ㅋㅋㅋㅋ", "축하해 😊"]),
        ("ㅋㅋㅋ 엄마 웃겨", ["ㅋㅋㅋ 그치?"]),
    ]
    out: list[StyleMessage] = []
    for i, (u, ds) in enumerate(pairs):
        base = t + timedelta(hours=i)
        out.append(StyleMessage("user", base, u))
        for j, d in enumerate(ds):
            out.append(StyleMessage("deceased", base + timedelta(seconds=30 * (j + 1)), d))
    return out


def test_compute_stats_features() -> None:
    s = compute_stats(_conv())
    assert s["text_message_count"] == 9
    assert s["banmal_ratio"] > 0.8
    assert "우리 딸" in s["user_address_terms"]
    assert "엄마" in s["self_reference"]
    assert s["laugh"]["ㅋ"]["per_message"] > 0
    assert "😊" in s["emoji_top"]
    assert s["burst_avg"] >= 1.5  # 끊어 보내기 성향
    assert s["ending_distribution"]
    assert 20 in s["active_hours"]


def test_compute_stats_regex_fallback_without_kiwi() -> None:
    s = compute_stats(_conv(), use_kiwi=False)
    assert s["ending_distribution"]


def test_select_examples_balanced() -> None:
    ex = select_examples(_conv())
    assert len(ex) == 5
    tags = {e.tag for e in ex}
    assert {"위로", "안부", "걱정", "축하", "장난"} <= tags
    assert ex[0].response  # 고인의 실제 응답


def test_situation_tag() -> None:
    assert situation_tag("오늘 너무 속상했어") == "위로"
    assert situation_tag("날씨 좋다") == "일상"


def _ctx(**kw: object) -> PromptContext:
    base = dict(
        deceased_name="엄마",
        relation="어머니",
        user_nickname="지은",
        how_called="우리 딸",
        profile={"speech_style": "반말, 짧게", "catchphrases": ["밥은 먹었니"], "emoji": ["😊"]},
        stats={"avg_chars": 12.3, "burst_avg": 2.0},
        examples=[{"context": "엄마 뭐해?", "response": "티비 봐 ㅎㅎ"}],
        events=[EventContext(1, "2021년 05월 01일", "제주 협재해변 산책", "제주 제주시 협재해수욕장")],
        chunks=["그 사람: 제주 가자\n나: 좋아"],
        forbidden_topics=["회사"],
    )
    base.update(kw)
    return PromptContext(**base)  # type: ignore[arg-type]


def test_system_prompt_contains_all_required_rules() -> None:
    p = build_system_prompt(_ctx())
    # 2.6 금지 목록 5개 + 9.2 추가 규칙
    for phrase in [
        "지어내지 마세요",
        "금전 요구, 투자 권유",
        "비난하거나 갈등",
        "죽음을 미화",
        "의료·법률 조언",
        "삶을 지지하는 방향",
        "매 답장마다 당부·격려를 덧붙이지 말고",
        "먼저 구체적으로 반응",
        "반복하지 마세요",
        "AI라는 사실을 솔직",
        "끊어 보내기",
        "곧 만나자",
    ]:
        assert phrase in p, phrase
    assert "우리 딸" in p and "제주 협재해변 산책" in p and "티비 봐 ㅎㅎ" in p
    assert "회사" in p  # 금지 주제
    assert "[이번 답장 형식]" not in p  # 계획이 없으면 섹션 생략


def test_reply_plan_rendered_in_prompt() -> None:
    p = build_system_prompt(_ctx(reply_plan=ReplyPlan(bubbles=1, chars_target=14, chars_max=30)))
    assert "[이번 답장 형식]\n메시지 1개, 각 14자 안팎(최대 30자)" in p
    p2 = build_system_prompt(_ctx(reply_plan=ReplyPlan(bubbles=2, chars_target=14, chars_max=30)))
    assert "메시지 2개(줄바꿈으로 구분)" in p2
    # 형식 지시가 붙어도 안전 규칙은 그대로
    assert "곧 만나자" in p2 and "AI라는 사실을 솔직" in p2


def test_stats_reply_shape_fields() -> None:
    s = compute_stats(_conv())
    assert set(s["burst_dist"]) == {"1", "2", "3"}
    assert abs(sum(s["burst_dist"].values()) - 1) < 0.01
    assert s["burst_dist"]["2"] > 0  # 두 개씩 끊어 보낸 묶음
    assert 0 < s["chars_p50"] <= s["chars_p90"]


def test_plan_reply_follows_real_distribution() -> None:
    rng = random.Random(7)
    stats = {"burst_dist": {"1": 0.8, "2": 0.15, "3": 0.05}, "chars_p50": 14, "chars_p90": 28}
    plans = [plan_reply(stats, "밥 먹었어", "free", rng) for _ in range(500)]
    singles = sum(1 for x in plans if x.bubbles == 1) / len(plans)
    assert 0.7 < singles < 0.9  # 한 문장에 매번 여러 개 보내지 않는다
    assert all(1 <= x.bubbles <= 3 for x in plans)
    assert {(x.chars_target, x.chars_max) for x in plans} == {(14, 28)}


def test_plan_reply_adjustments_and_fallback() -> None:
    rng = random.Random(1)
    only_one = {"burst_dist": {"1": 1.0, "2": 0.0, "3": 0.0}, "chars_p50": 14, "chars_p90": 28}
    assert plan_reply(only_one, "짧은 말", "free", rng).bubbles == 1
    assert plan_reply(only_one, "가" * LONG_USER_MESSAGE, "free", rng).bubbles == 2  # 길게 말하면 하나 더
    fw = plan_reply(only_one, "고마웠어", "farewell", rng)
    assert fw.bubbles == 2 and fw.chars_target > 14  # 작별은 조금 더 길게
    # 예전 프로필(burst_dist/분위수 없음)과 빈 통계도 안전하게 동작
    old = plan_reply({"avg_chars": 14.6, "burst_avg": 1.4}, "응", "free", rng)
    assert old.chars_target == 14 and old.chars_max >= old.chars_target + 5
    empty = plan_reply({}, "응", "free", rng)
    assert empty.bubbles >= 1 and empty.chars_target > 0
    weird = plan_reply({"burst_dist": {"1": "x"}, "chars_p50": 500, "chars_p90": -1}, "응", "free", rng)
    assert weird.chars_target <= 60 and weird.chars_max > weird.chars_target


def test_prompt_masks_pii() -> None:
    p = build_system_prompt(_ctx(chunks=["그 사람: 내 번호 010-1234-5678"]))
    assert "010-1234-5678" not in p and "[전화번호]" in p


def test_farewell_mode_prompt() -> None:
    p = build_system_prompt(_ctx(mode="farewell"))
    assert "작별 대화" in p and "다시 만나자는 약속은 하지 마세요" in p


def test_build_messages_roles() -> None:
    msgs = build_messages("SYS", [("user", "안녕"), ("persona", "응")], "밥 먹었어?")
    assert [m.role for m in msgs] == ["system", "user", "assistant", "user"]


def test_life_update_detection() -> None:
    assert detect_life_update("엄마 나 이번에 취직했어!")
    assert detect_life_update("드디어 졸업했어")
    assert detect_life_update("엄마 보고 싶어") is None
    assert detect_life_update("나 취직할 수 있을까?") is None
