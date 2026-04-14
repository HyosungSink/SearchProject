from collections import defaultdict

from .config import INDEX_NAME, create_es_client
from .query_parser import parse_boolean_query
from .scoring import compute_rerank_score, extract_query_terms

es = create_es_client()


def build_search_request(keyword: str, page: int, size: int, category: str | None) -> tuple[dict, list, int, int]:
    bool_query = parse_boolean_query(keyword)
    query_terms = extract_query_terms(keyword)
    from_offset = (page - 1) * size

    filters = []
    if category:
        filters.append({"match": {"category": category}})

    function_score_query = {
        "function_score": {
            "query": bool_query if bool_query else {"match_all": {}},
            "script_score": {"script": {"source": "Math.log10(_score + 1) * 10"}},
            "boost_mode": "replace",
        }
    }

    main_query = (
        {"bool": {"must": [function_score_query], "filter": filters}}
        if filters
        else function_score_query
    )

    rerank_window = min(max(page * size * 5, 100), 500)
    query = {
        "query": main_query,
        "from": 0,
        "size": rerank_window,
        "highlight": {
            "pre_tags": ["<em>"],
            "post_tags": ["</em>"],
            "fields": {
                "question": {"number_of_fragments": 0},
                "answer": {"number_of_fragments": 3, "fragment_size": 150},
            },
        },
        "aggs": {
            "categories": {
                "terms": {
                    "script": {"source": "params['_source']['category']"},
                    "size": 10,
                }
            }
        },
    }
    return query, query_terms, from_offset, size


def rerank_hits(hits: list, keyword: str, query_terms: list) -> list:
    grouped_results = defaultdict(list)

    for hit in hits:
        source = hit.get("_source", {})
        text_score = hit.get("_score", 0)
        score_parts = compute_rerank_score(
            source.get("question", ""),
            source.get("answer", ""),
            text_score,
            query_terms,
            keyword,
        )
        highlight = hit.get("highlight", {})
        grouped_results[source.get("question", "")].append(
            {
                **score_parts,
                "question": source.get("question", ""),
                "question_highlight": highlight.get("question", [source.get("question", "")])[0],
                "answer": source.get("answer", ""),
                "answer_highlight": highlight.get("answer", [source.get("answer", "")]),
                "category": source.get("category", ""),
            }
        )

    question_level_results = []
    for answers in grouped_results.values():
        answers.sort(
            key=lambda item: (
                item["answer_score"],
                item["answer_coverage_score"],
                item["completeness_score"],
                len(item["answer"]),
            ),
            reverse=True,
        )
        question_level_results.append(answers[0])

    question_level_results.sort(
        key=lambda item: (
            item["raw_score"],
            item["question_score"],
            item["phrase_score"],
            item["question_coverage_score"],
            item["answer_score"],
        ),
        reverse=True,
    )
    return question_level_results


def search_course_qa(keyword: str, page: int = 1, size: int = 15, category: str | None = None) -> dict:
    query, query_terms, from_offset, page_size = build_search_request(keyword, page, size, category)
    response = es.search(index=INDEX_NAME, body=query)
    hits = response["hits"]["hits"]
    reranked = rerank_hits(hits, keyword, query_terms)

    total = len(reranked)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    max_raw_score = reranked[0]["raw_score"] if reranked else 1.0
    if not max_raw_score:
        max_raw_score = 1.0

    results = []
    for item in reranked[from_offset : from_offset + page_size]:
        normalized_score = (item["raw_score"] / max_raw_score) * 100 if max_raw_score else 0
        item["score"] = round(normalized_score, 2)
        results.append(item)

    categories = []
    if "aggregations" in response and "categories" in response["aggregations"]:
        categories = [bucket["key"] for bucket in response["aggregations"]["categories"]["buckets"]]

    return {
        "results": results,
        "total": total,
        "page": page,
        "size": page_size,
        "total_pages": total_pages,
        "categories": categories,
        "max_raw_score": round(max_raw_score, 4),
    }


def suggest_questions(prefix: str) -> list:
    if len(prefix) < 1:
        return []

    query = {
        "query": {
            "bool": {
                "should": [
                    {"match_phrase_prefix": {"question": {"query": prefix, "max_expansions": 10}}},
                    {"match": {"question": {"query": prefix, "minimum_should_match": "30%"}}},
                ]
            }
        },
        "size": 10,
        "_source": ["question"],
    }
    response = es.search(index=INDEX_NAME, body=query)
    suggestions = list(dict.fromkeys(hit["_source"]["question"] for hit in response["hits"]["hits"]))
    return suggestions[:5]
