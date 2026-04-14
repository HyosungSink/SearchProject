from elasticsearch import Elasticsearch

ES_HOST = "localhost"
ES_PORT = 9201
ES_SCHEME = "http"
INDEX_NAME = "course_qa"


def create_es_client() -> Elasticsearch:
    return Elasticsearch(
        hosts=[{"host": ES_HOST, "port": ES_PORT, "scheme": ES_SCHEME}],
        meta_header=False,
    )
