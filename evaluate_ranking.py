#!/usr/bin/env python3
import json
import math
from statistics import mean

from search_project.config import INDEX_NAME
from search_project.query_parser import parse_boolean_query
from search_project.scoring import compute_rerank_score, extract_query_terms
from search_project.search_service import es


def dcg(qualities):
    total = 0.0
    for rank, quality in enumerate(qualities, start=1):
        gain = (2 ** quality) - 1
        total += gain / math.log2(rank + 1)
    return total


def ndcg_at_k(qualities, k):
    actual = qualities[:k]
    ideal = sorted(qualities, reverse=True)[:k]
    ideal_dcg = dcg(ideal)
    if ideal_dcg == 0:
        return 0.0
    return dcg(actual) / ideal_dcg


def rankdata_desc(values):
    indexed = sorted(enumerate(values), key=lambda pair: pair[1], reverse=True)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j + 2) / 2
        for position in range(i, j + 1):
            ranks[indexed[position][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_corr(xs, ys):
    if len(xs) < 2:
        return 0.0
    rx = rankdata_desc(xs)
    ry = rankdata_desc(ys)
    mean_x = sum(rx) / len(rx)
    mean_y = sum(ry) / len(ry)
    cov = sum((a - mean_x) * (b - mean_y) for a, b in zip(rx, ry))
    var_x = sum((a - mean_x) ** 2 for a in rx)
    var_y = sum((b - mean_y) ** 2 for b in ry)
    if var_x == 0 or var_y == 0:
        return 0.0
    return cov / math.sqrt(var_x * var_y)


def build_eval_query(keyword):
    bool_query = parse_boolean_query(keyword)
    return {
        "query": {
            "function_score": {
                "query": bool_query if bool_query else {"match_all": {}},
                "script_score": {
                    "script": {
                        "source": "Math.log10(_score + 1) * 10"
                    }
                },
                "boost_mode": "replace"
            }
        },
        "size": 100
    }


def evaluate_question(question):
    query_terms = extract_query_terms(question)
    response = es.search(index=INDEX_NAME, body=build_eval_query(question))
    hits = response["hits"]["hits"]

    rows = []
    for hit in hits:
        source = hit["_source"]
        if source.get("question") != question:
            continue
        score_parts = compute_rerank_score(
            source.get("question", ""),
            source.get("answer", ""),
            hit.get("_score", 0.0),
            query_terms,
            question,
        )
        rows.append({
            "quality": int(source.get("answer_quality", 0)),
            "raw_score": score_parts["raw_score"],
            "text_score": score_parts["text_score"],
            "question_score": score_parts["question_score"],
            "phrase_score": score_parts["phrase_score"],
            "question_coverage_score": score_parts["question_coverage_score"],
            "answer_score": score_parts["answer_score"],
            "answer_coverage_score": score_parts["answer_coverage_score"],
            "completeness_score": score_parts["completeness_score"],
            "answer": source.get("answer", ""),
        })

    rows.sort(key=lambda item: item["raw_score"], reverse=True)
    qualities = [row["quality"] for row in rows]
    raw_scores = [row["raw_score"] for row in rows]

    return {
        "question": question,
        "count": len(rows),
        "top1_quality": qualities[0] if qualities else 0,
        "avg_top3_quality": mean(qualities[:3]) if len(qualities) >= 3 else mean(qualities) if qualities else 0,
        "ndcg@3": ndcg_at_k(qualities, 3),
        "ndcg@5": ndcg_at_k(qualities, 5),
        "spearman": spearman_corr(raw_scores, qualities),
        "top_answer": rows[0]["answer"] if rows else "",
    }


def load_questions():
    with open("course_qa.json", encoding="utf-8") as handle:
        payload = json.load(handle)
    return sorted({
        question_item["question"]
        for questions in payload.values()
        for question_item in questions
    })


def main():
    questions = load_questions()
    reports = [evaluate_question(question) for question in questions]
    reports = [report for report in reports if report["count"] > 0]

    print("=== Ranking Evaluation (quality only for validation) ===")
    print(f"questions: {len(reports)}")
    print(f"avg top1 quality: {mean(report['top1_quality'] for report in reports):.4f}")
    print(f"avg top3 quality: {mean(report['avg_top3_quality'] for report in reports):.4f}")
    print(f"avg ndcg@3: {mean(report['ndcg@3'] for report in reports):.4f}")
    print(f"avg ndcg@5: {mean(report['ndcg@5'] for report in reports):.4f}")
    print(f"avg spearman: {mean(report['spearman'] for report in reports):.4f}")

    print("\n=== Sample Per-Question Reports ===")
    for report in reports[:5]:
        print(f"- {report['question']}")
        print(
            f"  top1_quality={report['top1_quality']}, "
            f"avg_top3_quality={report['avg_top3_quality']:.2f}, "
            f"ndcg@3={report['ndcg@3']:.4f}, "
            f"spearman={report['spearman']:.4f}"
        )


if __name__ == "__main__":
    main()
