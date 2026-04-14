import re


def build_term_clauses(term: str) -> list:
    return [
        {"match_phrase": {"question": {"query": term, "boost": 100}}},
        {"match": {"question": {"query": term, "boost": 10, "minimum_should_match": "75%"}}},
        {"match": {"answer": {"query": term, "boost": 2}}},
    ]


def parse_expression(expr: str) -> dict:
    expr = expr.strip()
    if not expr:
        return None

    not_pattern = r"\bNOT\s+(\S+)"
    must_not = []
    remaining = expr

    for match in re.finditer(not_pattern, remaining, re.IGNORECASE):
        must_not.append(match.group(1).strip())

    remaining = re.sub(not_pattern, "", remaining, flags=re.IGNORECASE).strip()

    if not remaining and must_not:
        return {
            "bool": {
                "must_not": [{"match": {"question": term}} for term in must_not]
                + [{"match": {"answer": term}} for term in must_not]
            }
        }

    if not remaining:
        return None

    tokens = re.split(r"\s+(AND|OR)\s+", remaining)
    must_clauses = []
    should_clauses = []
    current_op = "OR"

    for token in tokens:
        token = token.strip()
        if token == "AND":
            current_op = "AND"
        elif token == "OR":
            current_op = "OR"
        elif token:
            clause = {"bool": {"should": build_term_clauses(token)}}
            if current_op == "AND":
                must_clauses.append(clause)
            else:
                should_clauses.append(clause)

    result = {}
    if must_clauses:
        result["must"] = must_clauses
    if should_clauses:
        result["should"] = should_clauses
    if must_not:
        result["must_not"] = [{"match": {"question": term}} for term in must_not] + [
            {"match": {"answer": term}} for term in must_not
        ]

    return {"bool": result} if result else None


def parse_boolean_query(query: str) -> dict:
    query = query.strip()
    if not query:
        return None

    def find_brackets(text):
        result = []
        stack = []

        for index, char in enumerate(text):
            if char == "(":
                stack.append((index, char))
            elif char == ")" and stack:
                start, _ = stack.pop()
                result.append((text[start + 1 : index], start, index))

        result.sort(key=lambda item: item[0].count("("))
        return result

    cache = {}

    while "(" in query:
        brackets = find_brackets(query)
        if not brackets:
            break

        for content, start, end in brackets:
            inner_result = parse_expression(content)
            if inner_result:
                cache[start] = inner_result
                query = query[:start] + f"__BRACKET_{start}__" + query[end + 1 :]
            else:
                query = query[:start] + query[end + 1 :]

    result = parse_expression(query)

    def substitute_placeholders(node):
        if isinstance(node, dict):
            if "bool" in node:
                bool_part = node["bool"]
                for key in ["must", "should", "must_not"]:
                    if key in bool_part:
                        bool_part[key] = [substitute_placeholders(child) for child in bool_part[key]]
                return node
            return {key: substitute_placeholders(value) for key, value in node.items()}
        if isinstance(node, list):
            return [substitute_placeholders(item) for item in node]
        if isinstance(node, str) and node.startswith("__BRACKET_"):
            key = int(node.split("_")[2])
            return cache.get(key, {"match_all": {}})
        return node

    return substitute_placeholders(result) if result else None
