let currentPage = 1;
let currentSize = 15;
let currentKeyword = '';
let showScoreDetail = false;

const searchInput = document.getElementById('searchInput');
const suggestionsDiv = document.getElementById('suggestions');
const historyDropdown = document.getElementById('historyDropdown');
const historyList = document.getElementById('historyList');
const sidebarHistory = document.getElementById('sidebarHistory');
const resultsDiv = document.getElementById('results');
const paginationDiv = document.getElementById('pagination');
const filterBar = document.getElementById('filterBar');
const categoryFilter = document.getElementById('categoryFilter');
const sizeSelect = document.getElementById('sizeSelect');
const resultsSubtitle = document.getElementById('resultsSubtitle');

let suggestTimeout;

searchInput.addEventListener('input', function () {
    clearTimeout(suggestTimeout);
    const value = this.value.trim();

    if (value.length === 0) {
        showHistoryDropdown();
        hideSuggestions();
        return;
    }

    hideHistoryDropdown();
    suggestTimeout = setTimeout(() => {
        fetchSuggestions(value);
    }, 180);
});

searchInput.addEventListener('focus', function () {
    const value = this.value.trim();
    if (value.length === 0) {
        showHistoryDropdown();
    } else {
        fetchSuggestions(value);
    }
});

document.addEventListener('click', function (event) {
    if (!event.target.closest('.search-container')) {
        hideSuggestions();
        hideHistoryDropdown();
    }
});

searchInput.addEventListener('keydown', function (event) {
    if (event.key === 'Enter') {
        hideSuggestions();
        hideHistoryDropdown();
        doSearch();
    }
});

function fetchSuggestions(prefix) {
    fetch('/suggest?q=' + encodeURIComponent(prefix))
        .then(response => response.json())
        .then(showSuggestions)
        .catch(console.error);
}

function showSuggestions(suggestions) {
    if (!suggestions.length) {
        hideSuggestions();
        return;
    }

    suggestionsDiv.innerHTML = suggestions
        .map(text => `<div class="suggestion-item" onclick="selectSuggestion('${escapeHtml(text)}')">${escapeHtml(text)}</div>`)
        .join('');
    suggestionsDiv.classList.add('show');
}

function hideSuggestions() {
    suggestionsDiv.classList.remove('show');
}

function selectSuggestion(text) {
    searchInput.value = text;
    hideSuggestions();
    doSearch();
}

function getHistory() {
    return JSON.parse(localStorage.getItem('searchHistory') || '[]');
}

function saveToHistory(keyword) {
    let history = getHistory();
    history = history.filter(item => item !== keyword);
    history.unshift(keyword);
    history = history.slice(0, 10);
    localStorage.setItem('searchHistory', JSON.stringify(history));
    updateSidebarHistory();
}

function clearHistory() {
    localStorage.removeItem('searchHistory');
    historyList.innerHTML = '';
    hideHistoryDropdown();
    updateSidebarHistory();
}

function showHistoryDropdown() {
    const history = getHistory();
    if (!history.length) {
        historyDropdown.classList.remove('show');
        return;
    }

    historyList.innerHTML = history
        .map(text => `
            <div class="history-item" onclick="selectSuggestion('${escapeHtml(text)}')">
                <span class="history-icon">·</span>
                <span>${escapeHtml(text)}</span>
            </div>`)
        .join('');
    historyDropdown.classList.add('show');
}

function hideHistoryDropdown() {
    historyDropdown.classList.remove('show');
}

function updateSidebarHistory() {
    const history = getHistory();
    if (!history.length) {
        sidebarHistory.innerHTML = '<div class="empty-history">暂无搜索记录，执行一次搜索后这里会显示最近访问。</div>';
        return;
    }

    sidebarHistory.innerHTML = history
        .map(text => `<div class="sidebar-item" onclick="selectSuggestion('${escapeHtml(text)}')">${escapeHtml(text)}</div>`)
        .join('');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function doSearch() {
    const keyword = searchInput.value.trim();
    if (!keyword) return;

    currentKeyword = keyword;
    currentPage = 1;
    currentSize = parseInt(sizeSelect.value, 10);
    saveToHistory(keyword);

    const params = new URLSearchParams({
        q: keyword,
        page: currentPage,
        size: currentSize
    });

    const category = categoryFilter.value;
    if (category) params.append('category', category);

    resultsDiv.innerHTML = '<div class="search-tip"><strong>正在搜索</strong>正在根据问题、答案和结构特征综合排序...</div>';
    resultsSubtitle.textContent = `查询：${keyword}`;

    fetch('/search?' + params.toString())
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                resultsDiv.innerHTML = `<div class="search-tip"><strong>搜索出错</strong>${escapeHtml(data.error)}</div>`;
                return;
            }
            renderResults(data);
        })
        .catch(error => {
            console.error(error);
            resultsDiv.innerHTML = '<div class="search-tip"><strong>无法连接后端</strong>请检查 Flask 服务是否已启动。</div>';
        });
}

function toggleScoreDetail() {
    showScoreDetail = document.getElementById('showScoreDetail').checked;
    if (renderResults.lastData) {
        renderResults(renderResults.lastData);
    }
}

function renderResults(data) {
    renderResults.lastData = data;
    filterBar.style.display = 'flex';
    document.getElementById('totalCount').textContent = data.total;
    document.getElementById('currentPage').textContent = data.page;
    document.getElementById('totalPages').textContent = data.total_pages || 1;
    resultsSubtitle.textContent = currentKeyword
        ? `查询 “${currentKeyword}” 共返回 ${data.total} 个问题级结果`
        : '根据语义相关性与答案结构进行综合排序';

    if (data.categories && data.categories.length > 0) {
        const currentValue = categoryFilter.value;
        categoryFilter.innerHTML = '<option value="">全部类别</option>' +
            data.categories.map(category => `<option value="${escapeHtml(category)}">${escapeHtml(category)}</option>`).join('');
        categoryFilter.value = currentValue;
    }

    if (!data.results.length) {
        resultsDiv.innerHTML = '<div class="search-tip"><strong>没有找到结果</strong>试试缩短关键词、替换同义表达，或使用 AND / OR / NOT 组合查询。</div>';
        paginationDiv.innerHTML = '';
        return;
    }

    resultsDiv.innerHTML = `
        <div class="result-list">
            ${data.results.map(item => renderResultItem(item, data.max_raw_score || item.raw_score)).join('')}
        </div>
    `;

    renderPagination(data.page, data.total_pages);
}

function renderResultItem(item, maxRawScore) {
    const scoreDetail = showScoreDetail ? `
        <div class="score-detail">
            <strong>得分详情</strong>
            <span class="score-formula">
                问题文本得分 = ${item.text_score.toFixed(4)}<br>
                完全短语命中得分 = ${item.phrase_score.toFixed(4)}<br>
                问题覆盖率得分 = ${item.question_coverage_score.toFixed(4)}<br>
                问题字串覆盖得分 = ${item.ngram_coverage_score.toFixed(4)}<br>
                问题级得分 = ${item.question_score.toFixed(4)}<br>
                答案覆盖率得分 = ${item.answer_coverage_score.toFixed(4)}<br>
                问题方面覆盖得分 = ${item.aspect_coverage_score.toFixed(4)}<br>
                答案字串覆盖得分 = ${item.answer_ngram_coverage_score.toFixed(4)}<br>
                回答完整度得分 = ${item.completeness_score.toFixed(4)}<br>
                结构化表达得分 = ${item.structure_score.toFixed(4)}<br>
                答案级得分 = ${item.answer_score.toFixed(4)}<br>
                综合原始分 = ${item.raw_score.toFixed(4)}<br>
                归一化得分 = ${item.raw_score.toFixed(4)} / ${maxRawScore.toFixed(4)} × 100 = ${item.score}
            </span>
        </div>
    ` : '';

    return `
        <article class="result-item">
            <div class="result-topbar">
                <h3 class="question">${item.question_highlight || escapeHtml(item.question)}</h3>
                <div class="score-badge">
                    综合得分<br>${item.score}
                </div>
            </div>
            <div class="meta">
                <span>${escapeHtml(item.category)}</span>
                <span>问题级 ${item.question_score.toFixed(2)}</span>
                <span>答案级 ${item.answer_score.toFixed(2)}</span>
            </div>
            ${scoreDetail}
            <div class="answer">
                ${(item.answer_highlight || [escapeHtml(item.answer)])
                    .map(fragment => `<div class="answer-fragment">${fragment}</div>`)
                    .join('')}
            </div>
        </article>
    `;
}

function renderPagination(page, totalPages) {
    if (totalPages <= 1) {
        paginationDiv.innerHTML = '';
        return;
    }

    let html = '';
    html += `<button onclick="goToPage(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>`;

    const start = Math.max(1, page - 2);
    const end = Math.min(totalPages, page + 2);

    if (start > 1) {
        html += `<button onclick="goToPage(1)">1</button>`;
        if (start > 2) html += '<button disabled>...</button>';
    }

    for (let i = start; i <= end; i += 1) {
        html += `<button onclick="goToPage(${i})" ${i === page ? 'style="background:#2563eb;color:#fff;border-color:#2563eb;"' : ''}>${i}</button>`;
    }

    if (end < totalPages) {
        if (end < totalPages - 1) html += '<button disabled>...</button>';
        html += `<button onclick="goToPage(${totalPages})">${totalPages}</button>`;
    }

    html += `<button onclick="goToPage(${page + 1})" ${page >= totalPages ? 'disabled' : ''}>下一页</button>`;
    paginationDiv.innerHTML = html;
}

function goToPage(page) {
    currentPage = page;
    const params = new URLSearchParams({
        q: currentKeyword,
        page: currentPage,
        size: currentSize
    });

    const category = categoryFilter.value;
    if (category) params.append('category', category);

    resultsDiv.innerHTML = '<div class="search-tip"><strong>正在翻页</strong>继续加载当前查询的排序结果...</div>';

    fetch('/search?' + params.toString())
        .then(response => response.json())
        .then(data => {
            if (!data.error) {
                renderResults(data);
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        })
        .catch(console.error);
}

updateSidebarHistory();

window.doSearch = doSearch;
window.goToPage = goToPage;
window.clearHistory = clearHistory;
window.toggleScoreDetail = toggleScoreDetail;
window.selectSuggestion = selectSuggestion;
