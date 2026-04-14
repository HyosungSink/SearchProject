import re


def extract_query_terms(query: str) -> list:
    cleaned = re.sub(r"[()]", " ", query)
    cleaned = re.sub(r"\b(?:AND|OR|NOT)\b", " ", cleaned, flags=re.IGNORECASE)
    ascii_terms = re.findall(r"[A-Za-z0-9_+\-#/\.]+", cleaned)
    chinese_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", cleaned)

    terms = []
    for term in ascii_terms:
        normalized = term.strip()
        if normalized:
            terms.append(normalized)

    for chunk in chinese_chunks:
        if len(chunk) <= 4:
            terms.append(chunk)
        else:
            for size in (4, 3, 2):
                terms.extend(chunk[index : index + size] for index in range(0, len(chunk) - size + 1))

    return list(dict.fromkeys(term for term in terms if term.strip()))


def extract_query_aspects(query: str) -> list:
    normalized = re.sub(r"[()（）]", " ", query)
    normalized = re.sub(r"[，。；：、“”‘’！？,.!?]", "|", normalized)
    normalized = re.sub(r"(并说明|同时说明|请说明|请分析|请比较|为什么|如何|从)", "|", normalized)
    parts = [part.strip() for part in normalized.split("|") if len(part.strip()) >= 4]
    return list(dict.fromkeys(parts))


def build_char_ngrams(text: str, min_n: int = 2, max_n: int = 3) -> set:
    normalized = re.sub(r"\s+", "", text.lower())
    normalized = re.sub(r"[，。；：、“”‘’！？,.!?（）()]", "", normalized)
    ngrams = set()
    for size in range(min_n, max_n + 1):
        for index in range(0, max(len(normalized) - size + 1, 0)):
            gram = normalized[index : index + size]
            if len(set(gram)) == 1:
                continue
            ngrams.add(gram)
    return ngrams


def compute_coverage_score(text: str, terms: list) -> float:
    if not terms:
        return 0.0
    covered = sum(1 for term in terms if term.lower() in text.lower())
    return (covered / len(terms)) * 10


def compute_ngram_coverage_score(text: str, query: str) -> float:
    query_ngrams = build_char_ngrams(query)
    if not query_ngrams:
        return 0.0
    text_ngrams = build_char_ngrams(text)
    matched = len(query_ngrams & text_ngrams)
    return (matched / len(query_ngrams)) * 10


def compute_phrase_match_score(text: str, query: str) -> float:
    if not query:
        return 0.0
    return 10.0 if query.lower() in text.lower() else 0.0


def compute_question_coverage_score(question: str, terms: list) -> float:
    return compute_coverage_score(question or "", terms)


def compute_answer_coverage_score(answer: str, terms: list) -> float:
    return compute_coverage_score(answer or "", terms)


def compute_aspect_coverage_score(answer: str, aspects: list) -> float:
    if not aspects:
        return 0.0

    covered = 0
    answer_text = answer or ""
    for aspect in aspects:
        aspect_terms = extract_query_terms(aspect)
        lexical_hit = any(term.lower() in answer_text.lower() for term in aspect_terms[:12])
        ngram_hit = compute_ngram_coverage_score(answer_text, aspect) >= 2.5
        if lexical_hit or ngram_hit:
            covered += 1

    return (covered / len(aspects)) * 10


def compute_structure_score(answer: str) -> float:
    answer = answer or ""
    markers = ["首先", "其次", "最后", "一方面", "另一方面", "例如", "比如", "包括", "同时", "因此", "此外", "相比"]
    marker_count = sum(1 for marker in markers if marker in answer)
    comma_count = len(re.findall(r"[，,；;：:]", answer))
    return round(min(marker_count * 1.2 + comma_count * 0.15, 10), 4)


def compute_completeness_score(answer: str) -> float:
    answer = (answer or "").strip()
    if not answer:
        return 0.0

    answer_length = len(answer)
    if answer_length <= 180:
        length_score = (answer_length / 180) * 6.5
    elif answer_length <= 320:
        length_score = 6.5 + ((answer_length - 180) / 140) * 1.2
    else:
        length_score = 7.2

    sentence_count = len(re.findall(r"[。！？；;.!?]", answer))
    sentence_score = min(sentence_count, 4) * 1.0
    structure_bonus = 1.0 if any(
        token in answer for token in ["例如", "比如", "包括", "通常", "因为", "所以", "因此", "首先"]
    ) else 0.0
    return round(length_score + sentence_score + structure_bonus, 4)


def compute_question_score(question: str, text_score: float, query_terms: list, raw_query: str) -> dict:
    phrase_score = compute_phrase_match_score(question, raw_query)
    question_coverage_score = compute_question_coverage_score(question, query_terms)
    ngram_coverage_score = compute_ngram_coverage_score(question, raw_query)
    long_query = len(raw_query) >= 30 or len(extract_query_aspects(raw_query)) >= 3

    if long_query:
        question_score = round(
            text_score * 0.50 + phrase_score * 0.25 + question_coverage_score * 0.10 + ngram_coverage_score * 0.15,
            4,
        )
    else:
        question_score = round(text_score * 0.55 + phrase_score * 0.30 + question_coverage_score * 0.15, 4)

    return {
        "question_score": question_score,
        "text_score": round(text_score, 4),
        "phrase_score": round(phrase_score, 4),
        "question_coverage_score": round(question_coverage_score, 4),
        "ngram_coverage_score": round(ngram_coverage_score, 4),
    }


def compute_answer_score(answer: str, query_terms: list, query_aspects: list, raw_query: str) -> dict:
    answer_coverage_score = compute_answer_coverage_score(answer, query_terms)
    aspect_coverage_score = compute_aspect_coverage_score(answer, query_aspects)
    ngram_coverage_score = compute_ngram_coverage_score(answer, raw_query)
    completeness_score = compute_completeness_score(answer)
    structure_score = compute_structure_score(answer)
    long_query = len(raw_query) >= 30 or len(query_aspects) >= 3
    base_answer_score = answer_coverage_score * 0.20 + completeness_score * 0.80

    if long_query:
        answer_score = (
            base_answer_score * 0.60
            + aspect_coverage_score * 0.20
            + ngram_coverage_score * 0.10
            + structure_score * 0.10
        )
    else:
        answer_score = base_answer_score

    return {
        "answer_score": round(answer_score, 4),
        "answer_coverage_score": round(answer_coverage_score, 4),
        "aspect_coverage_score": round(aspect_coverage_score, 4),
        "answer_ngram_coverage_score": round(ngram_coverage_score, 4),
        "completeness_score": round(completeness_score, 4),
        "structure_score": round(structure_score, 4),
    }


def compute_rerank_score(question: str, answer: str, text_score: float, query_terms: list, raw_query: str) -> dict:
    query_aspects = extract_query_aspects(raw_query)
    question_parts = compute_question_score(question, text_score, query_terms, raw_query)
    answer_parts = compute_answer_score(answer, query_terms, query_aspects, raw_query)
    rerank_score = round(question_parts["question_score"] * 0.75 + answer_parts["answer_score"] * 0.25, 4)
    return {"raw_score": rerank_score, **question_parts, **answer_parts}
