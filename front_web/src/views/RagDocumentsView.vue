<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'

const loading = ref(true)
const error = ref('')
const success = ref('')
const documents = ref([])
const embeddingStatus = ref(null)
const watchlistGroups = ref([])
const searchResult = ref(null)
const evaluationResult = ref(null)
const crawlResult = ref(null)
const createResult = ref(null)
const searching = ref(false)
const evaluating = ref(false)
const crawling = ref(false)
const creating = ref(false)

const filters = ref({
  fund_code: '',
  doc_type: '',
  limit: 100,
})
const crawlForm = ref({
  fund_codes: '',
  watchlist_group_id: '',
  pages: 2,
  max_documents_per_fund: 3,
  report_only: true,
  force_refresh: false,
})
const documentForm = ref({
  fund_code: '',
  title: '',
  doc_type: 'research',
  publish_date: '',
  source_url: '',
  content: '',
})
const searchForm = ref({
  query: '',
  fund_code: '',
  doc_types: '',
  expected_keywords: '',
  top_k: 6,
})

const docTypeRows = computed(() => {
  const counts = {}
  for (const item of documents.value) counts[item.doc_type || 'unknown'] = (counts[item.doc_type || 'unknown'] || 0) + 1
  return Object.entries(counts).map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count)
})
const totalChunks = computed(() => documents.value.reduce((sum, item) => sum + Number(item.chunk_count || 0), 0))

function validFundCode(value) {
  const text = String(value || '').trim()
  return !text || /^\d{6}$/.test(text)
}

function parseCodes(value) {
  return String(value || '')
    .split(/[\s,，、;；|/]+/)
    .map((item) => item.trim())
    .filter((item) => /^\d{6}$/.test(item))
}

function parseDocTypes(value) {
  return String(value || '')
    .split(/[\s,，、;；|/]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const params = {
      limit: filters.value.limit,
      ...(filters.value.fund_code ? { fund_code: filters.value.fund_code.trim() } : {}),
      ...(filters.value.doc_type ? { doc_type: filters.value.doc_type.trim() } : {}),
    }
    const [documentsResponse, embeddingResponse, groupsResponse] = await Promise.all([
      api.get('/rag/documents', { params }),
      api.get('/rag/embedding/status', { timeout: 60000 }),
      api.get('/watchlist/groups'),
    ])
    documents.value = documentsResponse.data
    embeddingStatus.value = embeddingResponse.data
    watchlistGroups.value = groupsResponse.data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

async function crawlBatch() {
  if (crawling.value) return
  crawling.value = true
  error.value = ''
  success.value = ''
  crawlResult.value = null
  try {
    crawlResult.value = (await api.post('/rag/crawl/fund-reports/batch', {
      fund_codes: parseCodes(crawlForm.value.fund_codes),
      watchlist_group_id: crawlForm.value.watchlist_group_id || null,
      pages: Number(crawlForm.value.pages || 2),
      max_documents_per_fund: Number(crawlForm.value.max_documents_per_fund || 3),
      report_only: crawlForm.value.report_only,
      force_refresh: crawlForm.value.force_refresh,
    }, { timeout: 180000 })).data
    success.value = `批量抓取完成：新增 ${crawlResult.value.summary?.ingested || 0}，跳过 ${crawlResult.value.summary?.skipped || 0}，失败 ${crawlResult.value.summary?.failed || 0}`
    await loadAll()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    crawling.value = false
  }
}

async function createDocument() {
  if (creating.value) return
  creating.value = true
  error.value = ''
  success.value = ''
  createResult.value = null
  try {
    const payload = {
      ...documentForm.value,
      fund_code: documentForm.value.fund_code.trim() || null,
      publish_date: documentForm.value.publish_date || null,
    }
    createResult.value = (await api.post('/rag/documents', payload, { timeout: 120000 })).data
    success.value = '文档已入库并完成切分/向量化。'
    documentForm.value.title = ''
    documentForm.value.source_url = ''
    documentForm.value.content = ''
    await loadAll()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    creating.value = false
  }
}

async function searchRag() {
  if (searching.value || !searchForm.value.query.trim()) return
  searching.value = true
  error.value = ''
  searchResult.value = null
  evaluationResult.value = null
  try {
    searchResult.value = (await api.post('/rag/search', {
      query: searchForm.value.query.trim(),
      fund_code: searchForm.value.fund_code.trim() || null,
      doc_types: parseDocTypes(searchForm.value.doc_types),
      top_k: Number(searchForm.value.top_k || 6),
    }, { timeout: 120000 })).data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    searching.value = false
  }
}

async function evaluateRag() {
  if (evaluating.value || !searchForm.value.query.trim()) return
  evaluating.value = true
  error.value = ''
  evaluationResult.value = null
  try {
    evaluationResult.value = (await api.post('/rag/evaluate', {
      query: searchForm.value.query.trim(),
      fund_code: searchForm.value.fund_code.trim() || null,
      doc_types: parseDocTypes(searchForm.value.doc_types),
      expected_keywords: parseDocTypes(searchForm.value.expected_keywords),
      top_k: Number(searchForm.value.top_k || 6),
    }, { timeout: 120000 })).data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    evaluating.value = false
  }
}

onMounted(loadAll)
</script>

<template>
  <div class="page-stack rag-doc-page">
    <section class="panel news-toolbar">
      <div>
        <p class="card-label">RAG KNOWLEDGE BASE</p>
        <h2>RAG 文档管理</h2>
        <p class="muted">统一管理基金公告/财报/研究资料，支持手动入库、批量抓取和检索验证。</p>
      </div>
      <button class="primary-button compact" type="button" :disabled="loading" @click="loadAll">
        {{ loading ? '刷新中…' : '刷新' }}
      </button>
    </section>

    <p v-if="error" class="error-box">{{ error }}</p>
    <p v-if="success" class="success-box">{{ success }}</p>

    <section class="monitor-grid">
      <div class="metric-card compact-card">
        <p class="card-label">DOCUMENTS</p>
        <h3>{{ documents.length }}</h3>
        <span>当前筛选文档</span>
      </div>
      <div class="metric-card compact-card">
        <p class="card-label">CHUNKS</p>
        <h3>{{ totalChunks }}</h3>
        <span>RAG 切片数量</span>
      </div>
      <div class="metric-card compact-card">
        <p class="card-label">EMBEDDING</p>
        <h3 :class="embeddingStatus?.ok ? 'positive' : 'negative'">{{ embeddingStatus?.ok ? '可用' : '异常' }}</h3>
        <span>{{ embeddingStatus?.provider_model || '—' }}</span>
      </div>
      <div class="metric-card compact-card">
        <p class="card-label">DIMENSION</p>
        <h3>{{ embeddingStatus?.dimension || '—' }}</h3>
        <span>{{ embeddingStatus?.error || '向量维度' }}</span>
      </div>
      <div class="metric-card compact-card">
        <p class="card-label">DOC TYPES</p>
        <h3>{{ docTypeRows.length }}</h3>
        <span>文档类型数</span>
      </div>
      <div class="metric-card compact-card">
        <p class="card-label">WATCHLIST</p>
        <h3>{{ watchlistGroups.length }}</h3>
        <span>可批量抓取分组</span>
      </div>
    </section>

    <section class="rag-admin-grid">
      <div class="panel">
        <div class="panel-head"><div><p class="card-label">BATCH CRAWL</p><h3>批量抓取基金财报</h3></div></div>
        <form class="stack-form" @submit.prevent="crawlBatch">
          <label>
            基金代码列表
            <textarea v-model="crawlForm.fund_codes" rows="3" placeholder="例如：161725, 005827, 023567"></textarea>
          </label>
          <label>
            或按自选分组
            <select v-model="crawlForm.watchlist_group_id">
              <option value="">不使用自选分组</option>
              <option v-for="group in watchlistGroups" :key="group.id" :value="group.id">{{ group.name }}（{{ group.item_count }}）</option>
            </select>
          </label>
          <div class="two-columns">
            <label>页数<input v-model.number="crawlForm.pages" type="number" min="1" max="20" /></label>
            <label>每只最多<input v-model.number="crawlForm.max_documents_per_fund" type="number" min="1" max="20" /></label>
          </div>
          <label class="inline-check"><input v-model="crawlForm.report_only" type="checkbox" /> 只抓定期报告/季报/半年报/年报</label>
          <label class="inline-check"><input v-model="crawlForm.force_refresh" type="checkbox" /> 强制刷新已存在来源</label>
          <button class="primary-button" :disabled="crawling">{{ crawling ? '抓取中…' : '开始批量抓取' }}</button>
        </form>
      </div>

      <div class="panel">
        <div class="panel-head"><div><p class="card-label">MANUAL INGEST</p><h3>手动入库文档</h3></div></div>
        <form class="stack-form" @submit.prevent="createDocument">
          <div class="two-columns">
            <label>基金代码<input v-model.trim="documentForm.fund_code" placeholder="可选，6位代码" :class="{ invalid: !validFundCode(documentForm.fund_code) }" /></label>
            <label>文档类型<input v-model.trim="documentForm.doc_type" placeholder="research / fund_periodic_report" required /></label>
          </div>
          <label>标题<input v-model.trim="documentForm.title" placeholder="文档标题" required /></label>
          <div class="two-columns">
            <label>发布日期<input v-model="documentForm.publish_date" type="date" /></label>
            <label>来源链接<input v-model.trim="documentForm.source_url" placeholder="https://..." /></label>
          </div>
          <label>正文<textarea v-model="documentForm.content" rows="8" placeholder="粘贴需要入库的报告/研究文本，至少 10 个字符" required></textarea></label>
          <button class="primary-button" :disabled="creating || !validFundCode(documentForm.fund_code)">{{ creating ? '入库中…' : '提交入库' }}</button>
        </form>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head"><div><p class="card-label">RETRIEVAL TEST</p><h3>检索验证</h3></div></div>
      <form class="rag-search-form" @submit.prevent="searchRag">
        <input v-model.trim="searchForm.query" placeholder="输入 RAG 检索问题，例如：基金经理怎么看后市？" />
        <input v-model.trim="searchForm.fund_code" placeholder="基金代码，可选" />
        <input v-model.trim="searchForm.doc_types" placeholder="文档类型，可选，逗号分隔" />
        <input v-model.trim="searchForm.expected_keywords" placeholder="评估关键词，可选" />
        <select v-model.number="searchForm.top_k">
          <option :value="3">Top 3</option>
          <option :value="6">Top 6</option>
          <option :value="10">Top 10</option>
        </select>
        <button class="primary-button compact" :disabled="searching">{{ searching ? '检索中…' : '检索' }}</button>
        <button class="secondary-button compact" type="button" :disabled="evaluating" @click="evaluateRag">
          {{ evaluating ? '评估中…' : '评估' }}
        </button>
      </form>
      <div v-if="searchResult?.retrieval" class="rag-diagnostics">
        <div>
          <span>高级模式</span>
          <b>{{ searchResult.retrieval.advanced_mode || searchResult.retrieval.mode }}</b>
          <small>{{ searchResult.retrieval.candidate_source }} · 候选 {{ searchResult.retrieval.candidate_count }}</small>
        </div>
        <div>
          <span>查询扩展</span>
          <b>{{ searchResult.retrieval.query_expansion?.enabled ? '已启用' : '未启用' }}</b>
          <small>{{ searchResult.retrieval.query_expansion?.added_terms?.join('、') || '—' }}</small>
        </div>
        <div>
          <span>MMR 重排</span>
          <b>{{ searchResult.retrieval.rerank?.enabled ? '已启用' : '未启用' }}</b>
          <small>{{ searchResult.retrieval.rerank?.method || 'score_sort' }}</small>
        </div>
        <div>
          <span>检索质量</span>
          <b>{{ searchResult.quality_metrics?.coverage || '—' }}</b>
          <small>best {{ searchResult.quality_metrics?.best_score ?? '—' }} · diversity {{ searchResult.quality_metrics?.source_diversity ?? '—' }}</small>
        </div>
      </div>
      <div v-if="evaluationResult" class="rag-evaluation">
        <div class="panel-head compact-head">
          <div><p class="card-label">RETRIEVAL EVALUATION</p><h3>检索质量评估</h3></div>
          <span class="data-tag">{{ evaluationResult.quality_metrics?.coverage || '—' }}</span>
        </div>
        <div class="impact-summary">
          <div><span>命中片段</span><b>{{ evaluationResult.quality_metrics?.returned_count || 0 }}</b></div>
          <div><span>最高分</span><b>{{ evaluationResult.quality_metrics?.best_score ?? '—' }}</b></div>
          <div><span>关键词覆盖</span><b>{{ evaluationResult.quality_metrics?.keyword_coverage ?? '—' }}</b></div>
          <div><span>来源数</span><b>{{ evaluationResult.quality_metrics?.source_url_count || 0 }}</b></div>
        </div>
        <p v-if="evaluationResult.attention?.length" class="estimate-note">
          {{ evaluationResult.attention.join('；') }}
        </p>
      </div>
      <div v-if="searchResult?.results?.length" class="rag-result-list">
        <article v-for="item in searchResult.results" :key="item.chunk_id" class="rag-result-card">
          <div><b>{{ item.title }}</b><span>score {{ item.score }} · vector {{ item.vector_score }} · keyword {{ item.keyword_score }}</span></div>
          <p>{{ item.snippet || item.content }}</p>
          <small>{{ item.fund_code || '通用' }} · {{ item.doc_type }} · {{ item.publish_date || '未知日期' }}</small>
        </article>
      </div>
      <div v-else-if="searchResult" class="empty-state compact">未检索到命中文档。</div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div><p class="card-label">DOCUMENT LIST</p><h3>文档列表</h3></div>
      </div>
      <form class="rag-filter-form" @submit.prevent="loadAll">
        <input v-model.trim="filters.fund_code" placeholder="基金代码" />
        <input v-model.trim="filters.doc_type" placeholder="文档类型" />
        <select v-model.number="filters.limit">
          <option :value="30">30 条</option>
          <option :value="100">100 条</option>
          <option :value="200">200 条</option>
        </select>
        <button class="secondary-button compact">筛选</button>
      </form>
      <div v-if="documents.length" class="table-wrap">
        <table>
          <thead>
            <tr><th>基金</th><th>标题</th><th>类型</th><th>发布日期</th><th>切片</th><th>来源</th></tr>
          </thead>
          <tbody>
            <tr v-for="doc in documents" :key="doc.id">
              <td>{{ doc.fund_code || '通用' }}</td>
              <td><b>{{ doc.title }}</b><small>{{ doc.id }}</small></td>
              <td>{{ doc.doc_type }}</td>
              <td>{{ doc.publish_date || doc.created_at?.slice(0, 10) || '—' }}</td>
              <td>{{ doc.chunk_count }}</td>
              <td><a v-if="doc.source_url" :href="doc.source_url" target="_blank" rel="noreferrer" class="text-link">打开来源</a><span v-else>—</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="empty-state compact">{{ loading ? '正在读取文档…' : '暂无 RAG 文档' }}</div>
    </section>
  </div>
</template>
