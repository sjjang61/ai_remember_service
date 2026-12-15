"""말투 통계 특징 추출 (CLAUDE.md 8.2). 순수 함수, CPU 작업 → Worker에서 실행.

Kiwi 형태소 분석은 종결어미(EF) 추출에 사용하며, 설치/로딩 실패 시 정규식 근사로 대체한다.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Any

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass
class StyleMessage:
    speaker_role: str  # deceased/user
    sent_at: datetime
    content: str
    content_type: str = "text"


_LAUGH = {
    "ㅋ": re.compile(r"ㅋ{2,}"),
    "ㅎ": re.compile(r"ㅎ{2,}"),
    "^^": re.compile(r"\^\^+|\^_\^"),
    "ㅠ": re.compile(r"[ㅠㅜ]{1,}"),
}
_EMOJI = re.compile("[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f000-\U0001f2ff❤♥☺⭐]️?")
_ABBREV = re.compile(r"(?<![가-힣ㄱ-ㅎ])(ㅇㅇ|ㅇㅋ|ㄱㄱ|ㄴㄴ|ㅅㄱ|ㄱㅅ|ㅈㅅ|ㅊㅋ|ㄷㄷ|ㅂㅂ|ㅎㅇ)(?![ㄱ-ㅎ])")
_VOCATIVE = re.compile(
    r"(우리\s?(?:딸|아들|강아지|공주|왕자|아가|새끼|막내|여보|자기)|여보|자기야|당신|아가|딸아|아들아|"
    r"(?:^|\s)([가-힣]{1,3})(?:아|야)(?=[\s,!~.?]|$))"
)
_SELF_REF = re.compile(
    r"(엄마|아빠|할머니|할아버지|이모|고모|삼촌|언니|오빠|누나|형|나|내|난|저|제)(?:가|는|도|랑|한테|는요)?\b"
)
_SELF_REF_STRICT = re.compile(
    r"(엄마|아빠|할머니|할아버지|이모|고모|삼촌|언니|오빠|누나|형)(?:가|는|도|랑|한테)(?=\s)"
)
_HONORIFIC_END = re.compile(r"(요|니다|세요|십시오|습니까|까요|죠)[\s.!?~ㅎㅋ^ㅠ]*$")
_TOPICS: dict[str, list[str]] = {
    "건강": ["아프", "병원", "약", "감기", "건강", "몸조리", "운동", "잠"],
    "식사": ["밥", "먹었", "먹어", "반찬", "국", "김치", "배고", "저녁", "점심", "아침"],
    "날씨": ["날씨", "비 ", "비가", "눈이", "춥", "덥", "우산", "따뜻"],
    "일": ["회사", "일", "출근", "퇴근", "학교", "공부", "시험", "알바"],
    "가족": ["엄마", "아빠", "할머니", "동생", "언니", "오빠", "형", "누나", "가족"],
    "안전": ["조심", "운전", "늦게", "도착", "들어가"],
    "애정": ["사랑", "보고 싶", "보고싶", "고마", "미안", "예쁘", "자랑"],
}
# 순서 = 우선순위. 웃음(ㅋㅋ)은 가장 약한 신호이므로 마지막.
_SITUATION_TAGS: dict[str, list[str]] = {
    "위로": ["힘들", "속상", "슬퍼", "우울", "울었", "짜증", "지쳐", "망했"],
    "걱정": ["아파", "아프", "병원", "다쳤", "조심", "감기", "열이"],
    "축하": ["합격", "취직", "생일", "축하", "승진", "졸업"],
    "안부": ["밥", "뭐해", "잘 지내", "잘지내", "어디", "도착", "출근", "퇴근", "잤", "늦"],
    "장난": ["ㅋㅋ", "ㅎㅎ", "웃기", "웃겨", "농담", "장난"],
}


@lru_cache(maxsize=1)
def _kiwi() -> Any:
    try:
        from kiwipiepy import Kiwi

        return Kiwi()
    except Exception as exc:  # pragma: no cover - 환경 의존
        log.warning("persona.kiwi_unavailable", error=type(exc).__name__)
        return None


def _strip_tail(text: str) -> str:
    text = _EMOJI.sub("", text)
    return re.sub(r"[\sㅋㅎㅠㅜ^~!?.…,;:)(\-]+$", "", text)


def sentence_endings(texts: list[str], use_kiwi: bool = True) -> Counter[str]:
    """문장 종결 표현 분포. Kiwi EF(종결어미) + 앞 어간 1글자 정도를 함께 본다."""
    counter: Counter[str] = Counter()
    kiwi = _kiwi() if use_kiwi else None
    for t in texts:
        core = _strip_tail(t)
        if not core:
            continue
        ending: str | None = None
        if kiwi is not None:
            try:
                tokens = kiwi.tokenize(core)
                efs = [tok for tok in tokens if tok.tag == "EF"]
                if efs:
                    ending = "~" + efs[-1].form
            except Exception:  # pragma: no cover
                ending = None
        if ending is None:
            last = core.split()[-1] if core.split() else core
            ending = "~" + last[-2:] if len(last) >= 2 else "~" + last
        counter[ending] += 1
    return counter


def top_ngrams(docs: list[str], n: int = 15) -> list[str]:
    """TF-IDF 상위 n-gram (어절 1~3gram)."""
    docs = [d for d in docs if d.strip()]
    if len(docs) < 2:
        return []
    from sklearn.feature_extraction.text import TfidfVectorizer

    vec = TfidfVectorizer(
        analyzer="word",
        ngram_range=(2, 3),
        token_pattern=r"[가-힣a-zA-Z0-9]+",
        min_df=2 if len(docs) >= 5 else 1,
        max_features=5000,
    )
    try:
        m = vec.fit_transform(docs)
    except ValueError:
        return []
    scores = m.sum(axis=0).A1
    vocab = vec.get_feature_names_out()
    ranked = sorted(zip(vocab, scores, strict=True), key=lambda x: -x[1])
    return [w for w, _ in ranked[:n]]


def compute_stats(messages: list[StyleMessage], use_kiwi: bool = True) -> dict[str, Any]:
    dec = [m for m in messages if m.speaker_role == "deceased" and m.content_type == "text"]
    all_dec = [m for m in messages if m.speaker_role == "deceased"]
    texts = [m.content for m in dec]
    n = len(texts) or 1

    endings = sentence_endings(texts, use_kiwi)
    total_end = sum(endings.values()) or 1
    honorific = sum(1 for t in texts if _HONORIFIC_END.search(t))

    vocatives: Counter[str] = Counter()
    for t in texts:
        for m in _VOCATIVE.finditer(t):
            word = m.group(0).strip()
            if len(word) <= 6:
                vocatives[word] += 1
    self_refs: Counter[str] = Counter(m.group(1) for t in texts for m in _SELF_REF_STRICT.finditer(t + " "))

    laugh: dict[str, Any] = {}
    for key, pat in _LAUGH.items():
        found = [len(x) for t in texts for x in pat.findall(t)]
        laugh[key] = {
            "per_message": round(len(found) / n, 3),
            "avg_length": round(sum(found) / len(found), 1) if found else 0,
        }
    emojis = Counter(e for t in texts for e in _EMOJI.findall(t))
    abbrevs = Counter(a for t in texts for a in _ABBREV.findall(t))

    # 연속 메시지(끊어 보내기): 고인이 1분 내 연달아 보낸 메시지 묶음 평균 길이
    bursts: list[int] = []
    run = 0
    prev: StyleMessage | None = None
    for sm in sorted(messages, key=lambda x: x.sent_at):
        if sm.speaker_role == "deceased":
            if (
                prev is not None
                and prev.speaker_role == "deceased"
                and (sm.sent_at - prev.sent_at).total_seconds() <= 60
            ):
                run += 1
            else:
                if run:
                    bursts.append(run)
                run = 1
        prev = sm
    if run:
        bursts.append(run)

    hours = Counter(m.sent_at.hour for m in all_dec)
    topics = Counter({k: sum(1 for t in texts if any(w in t for w in ws)) for k, ws in _TOPICS.items()})
    sentences_per = [max(1, len(re.findall(r"[.!?~]+(?:\s|$)|\n", t)) or 1) for t in texts]

    return {
        "message_count": len(all_dec),
        "text_message_count": len(texts),
        "ending_distribution": {k: round(v / total_end, 3) for k, v in endings.most_common(12)},
        "honorific_ratio": round(honorific / n, 3),
        "banmal_ratio": round(1 - honorific / n, 3),
        "user_address_terms": [w for w, _ in vocatives.most_common(5)],
        "self_reference": [w for w, _ in self_refs.most_common(3)],
        "laugh": laugh,
        "emoji_top": [e for e, _ in emojis.most_common(10)],
        "abbreviations": [a for a, _ in abbrevs.most_common(5)],
        "avg_chars": round(sum(len(t) for t in texts) / n, 1),
        "avg_sentences_per_message": round(sum(sentences_per) / n, 2),
        "burst_avg": round(sum(bursts) / len(bursts), 2) if bursts else 1.0,
        # 답장 모양(9.2): 연속 메시지 개수 분포(1, 2, 3개 이상)와 메시지 길이 분위수
        "burst_dist": burst_distribution(bursts),
        "chars_p50": percentile([len(t) for t in texts], 0.5),
        "chars_p90": percentile([len(t) for t in texts], 0.9),
        "frequent_expressions": top_ngrams(texts),
        "active_hours": [h for h, _ in hours.most_common(3)],
        "topics": {k: round(v / n, 3) for k, v in topics.most_common() if v},
    }


def situation_tag(text: str) -> str:
    for tag, words in _SITUATION_TAGS.items():
        if any(w in text for w in words):
            return tag
    return "일상"


@dataclass
class ExamplePair:
    context: str
    response: str
    tag: str


def select_examples(messages: list[StyleMessage], max_total: int = 40, per_tag: int = 8) -> list[ExamplePair]:
    """사용자 메시지 → 고인 응답 쌍을 상황별로 고르게 선별 (CLAUDE.md 8.2 Few-shot)."""
    ordered = sorted(messages, key=lambda x: x.sent_at)
    pairs: list[ExamplePair] = []
    i = 0
    while i < len(ordered):
        m = ordered[i]
        if m.speaker_role == "user" and m.content_type == "text":
            j = i + 1
            ctx = [m.content]
            while j < len(ordered) and ordered[j].speaker_role == "user":
                if ordered[j].content_type == "text":
                    ctx.append(ordered[j].content)
                j += 1
            resp: list[str] = []
            k = j
            while k < len(ordered) and ordered[k].speaker_role == "deceased":
                if (ordered[k].sent_at - ordered[j].sent_at).total_seconds() > 600:
                    break
                if ordered[k].content_type == "text":
                    resp.append(ordered[k].content)
                k += 1
            if (
                resp
                and j < len(ordered)
                and (ordered[j].sent_at - ordered[j - 1].sent_at).total_seconds() <= 3600
            ):
                context = "\n".join(ctx[-3:])
                response = "\n".join(resp[:4])
                if 2 <= len(response) <= 200 and len(context) <= 200:
                    tag = situation_tag(context)
                    if tag == "일상":
                        tag = situation_tag(response)
                    pairs.append(ExamplePair(context, response, tag))
            i = max(k, i + 1)
        else:
            i += 1
    by_tag: dict[str, list[ExamplePair]] = {}
    for p in pairs:
        by_tag.setdefault(p.tag, []).append(p)
    selected: list[ExamplePair] = []
    for _tag, items in sorted(by_tag.items()):
        # 길이가 적당하고(정보가 있는) 다양한 응답 우선
        items.sort(key=lambda p: abs(len(p.response) - 25))
        seen: set[str] = set()
        for p in items:
            if p.response in seen:
                continue
            seen.add(p.response)
            selected.append(p)
            if sum(1 for s in selected if s.tag == p.tag) >= per_tag:
                break
    return selected[:max_total]


def burst_distribution(bursts: list[int]) -> dict[str, float]:
    """연속 메시지 묶음 크기 분포 — 키 "1", "2", "3"(3개 이상)."""
    if not bursts:
        return {"1": 1.0, "2": 0.0, "3": 0.0}
    n = len(bursts)
    return {
        "1": round(sum(1 for b in bursts if b == 1) / n, 3),
        "2": round(sum(1 for b in bursts if b == 2) / n, 3),
        "3": round(sum(1 for b in bursts if b >= 3) / n, 3),
    }


def percentile(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))]
