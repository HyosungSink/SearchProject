# 课程知识问答搜索引擎

基于 Flask + Elasticsearch 的课程问答搜索系统，支持布尔查询、自动补全、分页、搜索历史，以及问题级 / 答案级双层排序。

## 项目结构

```text
SearchProject/
├── app.py
├── import_data.py
├── evaluate_ranking.py
├── course_qa.json
├── search_project/
│   ├── config.py
│   ├── query_parser.py
│   ├── scoring.py
│   └── search_service.py
├── static/
│   ├── css/
│   │   └── main.css
│   └── js/
│       └── main.js
└── templates/
    └── index.html
```

## 数据说明

- 数据源文件：`course_qa.json`
- 数据组织方式：
  - 顶层按课程类别分组
  - 每个类别下有多个问题
  - 每个问题下有多条不同质量的答案
- 导入 Elasticsearch 后：
  - 索引名为 `course_qa`
  - 每条“问题-答案”会展开为一条文档

## 运行环境

- Python 3.10+
- Elasticsearch，本项目默认连接 `http://localhost:9201`

建议安装依赖：

```bash
pip3 install flask flask-cors elasticsearch requests
```

## 快速启动

### 1. 启动 Elasticsearch

确保 Elasticsearch 已运行在 `localhost:9201`。

### 2. 导入数据

```bash
cd /Users/m2/Downloads/DMIR/SearchProject
python3 import_data.py
```

导入完成后，可验证：

```bash
curl 'http://localhost:9201/course_qa/_count'
```

### 3. 启动 Web 服务

```bash
python3 app.py
```

浏览器访问：

```text
http://localhost:5000
```

## 功能特性

### 布尔查询

支持 `AND`、`OR`、`NOT` 和括号优先级。

示例：

- `梯度下降 AND 优化`
- `梯度下降 OR 动量`
- `优化 NOT SGD`
- `(梯度下降 OR 动量) AND 优化`

### 自动补全

- 输入时调用 `/suggest`
- 返回问题前缀匹配和模糊匹配结果

### 搜索历史

- 前端基于 `localStorage` 保存最近搜索
- 支持下拉历史和侧边栏历史

### 分页与过滤

- 支持分页
- 支持按类别过滤

### 评分细节展示

前端可展开每条结果的评分拆解，查看问题级得分、答案级得分和最终综合分。

## 当前排序设计

当前排序不直接使用 `answer_quality` 在线排序，而是采用纯文本特征进行双层打分：

### 第一层：问题级排序

主要考虑：

- 文本相关性分
- 完全短语命中分
- 问题覆盖率
- 字串覆盖率

### 第二层：答案级排序

主要考虑：

- 答案覆盖率
- 多方面覆盖率
- 答案字串覆盖率
- 回答完整度
- 结构化表达得分

### 综合策略

- 先从 Elasticsearch 召回候选结果
- 再按问题聚合
- 每个问题内部选出最佳答案
- 最后输出问题级结果列表

这样可以减少同一问题的重复答案刷屏，同时让复杂长问题获得更稳定的排序表现。

## 离线评测

离线评测脚本：

```bash
python3 evaluate_ranking.py
```

用途：

- 使用 `answer_quality` 作为验证标签
- 检查当前综合评分与高质量答案的一致性

当前脚本输出的主要指标包括：

- `avg top1 quality`
- `avg top3 quality`
- `ndcg@3`
- `ndcg@5`
- `spearman`

注意：`answer_quality` 只用于离线评测，不直接参与在线搜索排序。

## 主要接口

### 搜索接口

```text
GET /search?q=<关键词>&page=1&size=15&category=<类别>
```

示例：

```bash
curl 'http://localhost:5000/search?q=自然语言处理&page=1&size=5'
```

### 自动补全接口

```text
GET /suggest?q=<前缀>
```

示例：

```bash
curl 'http://localhost:5000/suggest?q=自然'
```

## 说明

- 当前前端资源已拆分到 `static/css/main.css` 和 `static/js/main.js`
- 当前后端已模块化拆分，不再把查询解析、评分逻辑和路由全部堆在一个文件里
- 若需要查看 Elasticsearch 中的数据，建议使用：
  - Kibana
  - ES `_search` 接口
  - Dev Tools

## 常用命令

导入数据：

```bash
python3 import_data.py
```

启动服务：

```bash
python3 app.py
```

运行评测：

```bash
python3 evaluate_ranking.py
```
