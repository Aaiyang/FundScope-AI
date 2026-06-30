<script setup>
import { onMounted, reactive, ref } from 'vue'
import api, { errorMessage } from '../api/client'
import FormModal from '../components/FormModal.vue'
import { usePortfolio } from '../composables/usePortfolio'

const { portfolio, loadPortfolio } = usePortfolio()
const transactions = ref([])
const funds = ref([])
const error = ref('')
const modalError = ref('')
const success = ref('')
const formOpen = ref(false)
const saving = ref(false)
const today = new Date().toISOString().slice(0, 10)
const form = reactive({
  fund_code: '161725',
  transaction_type: 'buy',
  transaction_date: today,
  amount: 1000,
  shares: 1000,
  nav: 1,
  fee: 0,
  notes: '',
})

const types = { buy: '买入', sell: '卖出', dividend: '分红', manual_adjust: '手动修正' }
const money = (value) => `¥${Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2 })}`

function defaultForm() {
  return {
    fund_code: funds.value[0]?.fund_code || '161725',
    transaction_type: 'buy',
    transaction_date: today,
    amount: 1000,
    shares: 1000,
    nav: 1,
    fee: 0,
    notes: '',
  }
}

async function load() {
  try {
    await loadPortfolio()
    const [txResponse, fundResponse] = await Promise.all([
      api.get('/transactions', { params: { portfolio_id: portfolio.value.id } }),
      api.get('/funds'),
    ])
    transactions.value = txResponse.data
    funds.value = fundResponse.data
  } catch (err) {
    error.value = errorMessage(err)
  }
}

function openCreate() {
  modalError.value = ''
  success.value = ''
  Object.assign(form, defaultForm())
  formOpen.value = true
}

function closeForm() {
  if (saving.value) return
  formOpen.value = false
  modalError.value = ''
}

async function create() {
  modalError.value = ''
  success.value = ''
  saving.value = true
  try {
    await api.post('/transactions', {
      portfolio_id: portfolio.value.id,
      ...form,
      amount: Number(form.amount),
      shares: Number(form.shares),
      nav: Number(form.nav),
      fee: Number(form.fee),
    })
    success.value = '交易记录已保存，持仓已自动重算'
    formOpen.value = false
    await load()
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    saving.value = false
  }
}

async function remove(id) {
  if (!confirm('确认删除这条交易记录吗？持仓将自动重算。')) return
  try {
    await api.delete(`/transactions/${id}`)
    success.value = '交易记录已删除'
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
          <p class="card-label">LEDGER</p>
          <h3>交易流水</h3>
        </div>
        <div class="panel-actions">
          <span class="data-tag">{{ transactions.length }} 条</span>
          <button class="primary-button compact" type="button" @click="openCreate">记录交易</button>
        </div>
      </div>

      <p v-if="error" class="error-box">{{ error }}</p>
      <p v-if="success" class="success-box">{{ success }}</p>
      <div v-if="!transactions.length" class="empty-state">
        暂无交易记录，点击右上角“记录交易”录入第一笔流水。
      </div>
      <div v-else class="timeline">
        <article v-for="tx in transactions" :key="tx.id" class="timeline-item">
          <div class="timeline-date">{{ tx.transaction_date.slice(5) }}</div>
          <div class="timeline-dot" :class="tx.transaction_type"></div>
          <div class="timeline-content">
            <div><span class="type-tag">{{ types[tx.transaction_type] }}</span><b>{{ tx.fund_code }}</b></div>
            <p>{{ tx.shares.toLocaleString() }} 份 · 净值 {{ tx.nav.toFixed(4) }} · 手续费 {{ money(tx.fee) }}</p>
          </div>
          <strong>{{ money(tx.amount) }}</strong>
          <button class="icon-button danger" type="button" @click="remove(tx.id)">×</button>
        </article>
      </div>
    </section>

    <FormModal :show="formOpen" title="记录交易" eyebrow="TRANSACTION FORM" @close="closeForm">
      <form class="stack-form" @submit.prevent="create">
        <label>
          基金
          <select v-model="form.fund_code">
            <option v-for="fund in funds" :key="fund.fund_code" :value="fund.fund_code">
              {{ fund.fund_code }} · {{ fund.fund_name }}
            </option>
          </select>
        </label>
        <div class="two-columns">
          <label>
            交易类型
            <select v-model="form.transaction_type">
              <option v-for="(label, type) in types" :key="type" :value="type">{{ label }}</option>
            </select>
          </label>
          <label>
            交易日期
            <input v-model="form.transaction_date" type="date" required />
          </label>
        </div>
        <div class="two-columns">
          <label>
            金额
            <input v-model.number="form.amount" type="number" min="0" step="0.01" />
          </label>
          <label>
            份额
            <input v-model.number="form.shares" type="number" min="0" step="0.0001" />
          </label>
        </div>
        <div class="two-columns">
          <label>
            成交净值
            <input v-model.number="form.nav" type="number" min="0" step="0.0001" />
          </label>
          <label>
            手续费
            <input v-model.number="form.fee" type="number" min="0" step="0.01" />
          </label>
        </div>
        <label>
          备注
          <input v-model="form.notes" placeholder="可选" />
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="saving" @click="closeForm">取消</button>
          <button class="primary-button" :disabled="saving">{{ saving ? '保存中…' : '保存并重算持仓' }}</button>
        </div>
      </form>
    </FormModal>
  </div>
</template>
