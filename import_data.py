#!/usr/bin/env python
"""导入 course_qa.json 数据到 Elasticsearch"""
import json
import requests

ES_HOST = "http://localhost:9201"
INDEX_NAME = "course_qa"
SOURCE_FILE = "course_qa.json"

def load_rows():
    print(f"读取数据文件 {SOURCE_FILE}...")
    with open(SOURCE_FILE, 'r', encoding='utf-8') as handle:
        payload = json.load(handle)

    rows = []
    doc_id = 1
    for category, questions in payload.items():
        for question_item in questions:
            question_id = int(question_item['id'])
            answers = question_item.get('answers', [])
            total_answers = len(answers)
            for rank, answer_item in enumerate(sorted(answers, key=lambda item: item.get('answer_quality', 0), reverse=True), start=1):
                quality = int(answer_item.get('answer_quality', 0))
                rows.append({
                    "es_id": f"{category}_{question_id}_{quality}_{rank}",
                    "doc_id": doc_id,
                    "category": category,
                    "question_id": question_id,
                    "question": question_item['question'],
                    "answer": answer_item.get('answer', ''),
                    "answer_quality": quality,
                    "quality_bucket": str(quality),
                    "rank_in_question_by_quality": rank,
                    "answer_count": total_answers,
                })
                doc_id += 1

    print(f"共有 {len(rows)} 条记录")
    return rows

def create_index():
    """创建索引"""
    mapping = {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0
        },
        "mappings": {
            "properties": {
                "doc_id": {"type": "integer"},
                "category": {"type": "text"},
                "question_id": {"type": "integer"},
                "question": {
                    "type": "text"
                },
                "answer": {
                    "type": "text"
                },
                "answer_quality": {"type": "integer"},
                "quality_bucket": {"type": "keyword"},
                "rank_in_question_by_quality": {"type": "integer"},
                "answer_count": {"type": "integer"}
            }
        }
    }

    # 检查索引是否存在
    if requests.get(f"{ES_HOST}/{INDEX_NAME}").status_code == 200:
        print(f"索引 {INDEX_NAME} 已存在，删除旧索引...")
        requests.delete(f"{ES_HOST}/{INDEX_NAME}")

    print(f"创建索引 {INDEX_NAME}...")
    resp = requests.put(
        f"{ES_HOST}/{INDEX_NAME}",
        headers={"Content-Type": "application/json"},
        json=mapping
    )
    print(f"创建结果: {resp.status_code}")
    return resp.status_code in (200, 201)

def import_data():
    """导入 JSON 数据"""
    rows = load_rows()

    # 批量导入
    bulk_size = 500
    total = 0

    for i in range(0, len(rows), bulk_size):
        batch = rows[i:i+bulk_size]
        bulk_data = []

        for row in batch:
            # Index action
            bulk_data.append(json.dumps({"index": {"_index": INDEX_NAME, "_id": row["es_id"]}}))
            # Document
            doc = {
                "doc_id": row["doc_id"],
                "category": row["category"],
                "question_id": row["question_id"],
                "question": row["question"],
                "answer": row["answer"],
                "answer_quality": row["answer_quality"],
                "quality_bucket": row["quality_bucket"],
                "rank_in_question_by_quality": row["rank_in_question_by_quality"],
                "answer_count": row["answer_count"],
            }
            bulk_data.append(json.dumps(doc))

        # 发送批量请求
        body = "\n".join(bulk_data) + "\n"
        resp = requests.post(
            f"{ES_HOST}/_bulk",
            headers={"Content-Type": "application/x-ndjson"},
            data=body.encode('utf-8')
        )

        if resp.status_code == 200:
            result = resp.json()
            total += len(batch)
            print(f"已导入 {total}/{len(rows)} 条记录")
        else:
            print(f"批量导入失败: {resp.text}")

    print(f"数据导入完成！共 {total} 条记录")

if __name__ == '__main__':
    if create_index():
        import_data()
        # 刷新索引
        requests.post(f"{ES_HOST}/{INDEX_NAME}/_refresh")
        print("索引已刷新")

        # 验证
        resp = requests.get(f"{ES_HOST}/{INDEX_NAME}/_count")
        count = resp.json()['count']
        print(f"索引中共有 {count} 条文档")
    else:
        print("创建索引失败")
