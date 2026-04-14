from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

from search_project.config import INDEX_NAME
from search_project.scoring import compute_rerank_score
from search_project.search_service import es, search_course_qa, suggest_questions

app = Flask(__name__)
CORS(app)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/search", methods=["GET"])
def search():
    keyword = request.args.get("q", "")
    page = int(request.args.get("page", 1))
    size = int(request.args.get("size", 15))
    category = request.args.get("category", None)

    try:
        return jsonify(search_course_qa(keyword, page=page, size=size, category=category))
    except Exception as exc:
        return jsonify({"error": str(exc)})


@app.route("/suggest", methods=["GET"])
def suggest():
    prefix = request.args.get("q", "")
    try:
        return jsonify(suggest_questions(prefix))
    except Exception:
        return jsonify([])


@app.route("/history", methods=["GET"])
def get_history():
    return jsonify({"message": "历史记录由前端 localStorage 存储"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
