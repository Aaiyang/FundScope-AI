<script setup>
import { onMounted, reactive, ref } from 'vue'
import api, { errorMessage } from '../api/client'
import FormModal from '../components/FormModal.vue'
import { usePortfolio } from '../composables/usePortfolio'

const { portfolio, loadPortfolio } = usePortfolio()
const holdings = ref([])
const funds = ref([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const modalError = ref('')
const success = ref('')
const editingId = ref('')
const formOpen = ref(false)
const form = reactive({
  fund_code: '161725',
  shares: 1000,
  cost_amount: 900,
  account_type: '场外基金',
  notes: '',
})

const money = (value) => `¥${Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2 })}`
const rate = (value) => `${(Number(value || 0) * 100).toFixed(2)}%`

function defaultForm() {
  return {
    fund_code: funds.value[0]?.fund_code || '161725',
    shares: 1000,
    cost_amount: 900,
    account_type: '场外基金',
    notes: '',
  }
}

async function load() {
  loading.value = true
  try {
    await loadPortfolio()
    const [holdingResponse, fundResponse] = await Promise.all([
      api.get(`/portfolios/${portfolio.value.id}/holdings`),
      api.get('/funds'),
    ])
    holdings.value = holdingResponse.data
    funds.value = fundResponse.data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = ''
  modalError.value = ''
  success.value = ''
  Object.assign(form, defaultForm())
  formOpen.value = true
}

function openEdit(item) {
  editingId.value = item.id
  modalError.value = ''
  success.value = ''
  Object.assign(form, {
    fund_code: item.fund_code,
    shares: item.shares,
    cost_amount: item.cost_amount,
    account_type: item.account_type || '场外基金',
    notes: item.notes || '',
  })
  formOpen.value = true
}

function closeForm() {
  if (saving.value) return
  formOpen.value = false
  modalError.value = ''
}

async function save() {
  modalError.value = ''
  success.value = ''
  saving.value = true
  try {
    if (editingId.value) {
      await api.put(`/holdings/${editingId.value}`, {
        shares: Number(form.shares),
        cost_amount: Number(form.cost_amount),
        account_type: form.account_type,
        notes: form.notes,
      })
      success.value = '持仓已更新'
    } else {
      await api.post(`/portfolios/${portfolio.value.id}/holdings`, {
        ...form,
        shares: Number(form.shares),
        cost_amount: Number(form.cost_amount),
      })
      success.value = '持仓已加入组合'
    }
    formOpen.value = false
    await load()
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    saving.value = false
  }
}

async function remove(item) {
  if (!confirm(`确认删除 ${item.fund_name} 的持仓吗？`)) return
  try {
    await api.delete(`/holdings/${item.id}`)
    success.value = '持仓已删除'
    await load()
  } catch (err) {
    error.value = errorMessage(err)
  }
}

onMounted(load)
</script>

<template>
  <div class="page-stack">
    <section class="panel">
      <div class="panel-head">
        <div>
          <p class="card-label">CURRENT POSITIONS</p>
          <h3>当前持仓</h3>
        </div>
        <div class="panel-actions">
          <span class="data-tag">{{ holdings.length }} 只</span>
          <button class="primary-button compact" type="button" @click="openCreate">新增持仓</button>
        </div>
      </div>

      <p v-if="error" class="error-box">{{ error }}</p>
      <p v-if="success" class="success-box">{{ success }}</p>
      <div v-if="loading" class="loading-state">正在读取持仓…</div>
      <div v-else-if="!holdings.length" class="empty-state">
        还没有持仓，点击右上角“新增持仓”录入第一只基金。
      </div>
      <div v-else class="position-cards">
        <article v-for="item in holdings" :key="item.id" class="position-card">
          <div class="position-top">
            <div>
              <b>{{ item.fund_name }}</b>
              <span>{{ item.fund_code }} · {{ item.account_type }}</span>
            </div>
            <div class="row-actions">
              <button type="button" @click="openEdit(item)">编辑</button>
              <button class="danger" type="button" @click="remove(item)">删除</button>
            </div>
          </div>
          <div class="position-metrics">
            <div><span>市值</span><b>{{ money(item.market_value) }}</b></div>
            <div><span>成本</span><b>{{ money(item.cost_amount) }}</b></div>
            <div><span>持有份额</span><b>{{ item.shares.toLocaleString() }}</b></div>
            <div><span>收益率</span><b :class="item.profit >= 0 ? 'positive' : 'negative'">{{ rate(item.return_rate) }}</b></div>
          </div>
        </article>
      </div>
    </section>

    <FormModal
      :show="formOpen"
      :title="editingId ? '编辑持仓' : '新增持仓'"
      eyebrow="POSITION FORM"
      @close="closeForm"
    >
      <form class="stack-form" @submit.prevent="save">
        <label>
          基金
          <select v-model="form.fund_code" :disabled="Boolean(editingId)">
            <option v-for="fund in funds" :key="fund.fund_code" :value="fund.fund_code">
              {{ fund.fund_code }} · {{ fund.fund_name }}
            </option>
          </select>
        </label>
        <div class="two-columns">
          <label>
            持有份额
            <input v-model.number="form.shares" type="number" min="0.0001" step="0.0001" required />
          </label>
          <label>
            持仓成本
            <input v-model.number="form.cost_amount" type="number" min="0" step="0.01" required />
          </label>
        </div>
        <label>
          账户类型
          <select v-model="form.account_type">
            <option>场外基金</option>
            <option>场内基金</option>
            <option>模拟账户</option>
          </select>
        </label>
        <label>
          备注
          <textarea v-model="form.notes" rows="3" placeholder="可选"></textarea>
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="saving" @click="closeForm">取消</button>
          <button class="primary-button" :disabled="saving">{{ saving ? '保存中…' : (editingId ? '保存修改' : '提交持仓') }}</button>
        </div>
      </form>
    </FormModal>
  </div>
</template>
