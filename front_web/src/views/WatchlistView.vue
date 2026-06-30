<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'
import FormModal from '../components/FormModal.vue'

const groups = ref([])
const activeGroupId = ref('')
const loading = ref(true)
const error = ref('')
const modalError = ref('')
const success = ref('')

const groupModalOpen = ref(false)
const groupEditingId = ref('')
const groupName = ref('')
const groupSaving = ref(false)

const addModalOpen = ref(false)
const searchKeyword = ref('')
const searchResults = ref([])
const searching = ref(false)
const addNotes = ref('')
const addingFundCode = ref('')

const notesModalOpen = ref(false)
const notesTarget = ref(null)
const notesText = ref('')
const notesSaving = ref(false)

const moveModalOpen = ref(false)
const moveTarget = ref(null)
const moveGroupId = ref('')
const moveSaving = ref(false)

const activeGroup = computed(() =>
  groups.value.find((group) => group.id === activeGroupId.value) || groups.value[0] || null,
)

const metricRate = (value) =>
  value === null || value === undefined ? '—' : `${value >= 0 ? '+' : ''}${(value * 100).toFixed(2)}%`
const fundSize = (value) =>
  value === null || value === undefined ? '—' : `${Number(value).toFixed(2)}亿`

function groupNameById(groupId) {
  return groups.value.find((group) => group.id === groupId)?.name || '未分组'
}

async function loadGroups(preferredId = activeGroupId.value) {
  groups.value = (await api.get('/watchlist/groups')).data
  if (groups.value.some((group) => group.id === preferredId)) {
    activeGroupId.value = preferredId
  } else {
    activeGroupId.value = groups.value[0]?.id || ''
  }
}

function openCreateGroup() {
  groupEditingId.value = ''
  groupName.value = ''
  error.value = ''
  modalError.value = ''
  success.value = ''
  groupModalOpen.value = true
}

function openRenameGroup(group) {
  groupEditingId.value = group.id
  groupName.value = group.name
  error.value = ''
  modalError.value = ''
  success.value = ''
  groupModalOpen.value = true
}

function closeGroupModal() {
  if (groupSaving.value) return
  groupModalOpen.value = false
  modalError.value = ''
}

async function submitGroup() {
  const name = groupName.value.trim()
  if (!name) return
  groupSaving.value = true
  modalError.value = ''
  success.value = ''
  try {
    if (groupEditingId.value) {
      await api.put(`/watchlist/groups/${groupEditingId.value}`, { name })
      success.value = '分组名称已更新'
      await loadGroups(groupEditingId.value)
    } else {
      const { data } = await api.post('/watchlist/groups', { name })
      success.value = '分组已创建'
      await loadGroups(data.id)
    }
    groupModalOpen.value = false
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    groupSaving.value = false
  }
}

async function deleteGroup(group) {
  if (!confirm(`确认删除分组“${group.name}”及其自选记录吗？`)) return
  try {
    await api.delete(`/watchlist/groups/${group.id}`)
    success.value = '分组已删除'
    await loadGroups()
  } catch (err) {
    error.value = errorMessage(err)
  }
}

function openAddFund() {
  if (!activeGroup.value) return
  searchKeyword.value = ''
  searchResults.value = []
  addNotes.value = ''
  addingFundCode.value = ''
  error.value = ''
  modalError.value = ''
  success.value = ''
  addModalOpen.value = true
}

function closeAddModal() {
  if (addingFundCode.value) return
  addModalOpen.value = false
  modalError.value = ''
}

async function searchFunds() {
  if (!searchKeyword.value.trim()) return
  searching.value = true
  modalError.value = ''
  try {
    searchResults.value = (await api.get('/market/funds/search', {
      params: { keyword: searchKeyword.value.trim(), limit: 12 },
    })).data
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    searching.value = false
  }
}

async function addFund(fund) {
  if (!activeGroup.value) return
  addingFundCode.value = fund.fund_code
  modalError.value = ''
  success.value = ''
  try {
    await api.post(`/watchlist/groups/${activeGroup.value.id}/funds`, {
      fund_code: fund.fund_code,
      notes: addNotes.value,
    })
    success.value = `已加入 ${activeGroup.value.name}`
    addModalOpen.value = false
    await loadGroups(activeGroup.value.id)
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    addingFundCode.value = ''
  }
}

function openMove(item) {
  moveTarget.value = item
  moveGroupId.value = item.group_id
  error.value = ''
  modalError.value = ''
  success.value = ''
  moveModalOpen.value = true
}

function closeMoveModal() {
  if (moveSaving.value) return
  moveModalOpen.value = false
  modalError.value = ''
}

async function submitMove() {
  if (!moveTarget.value || moveGroupId.value === moveTarget.value.group_id) {
    moveModalOpen.value = false
    return
  }
  moveSaving.value = true
  modalError.value = ''
  success.value = ''
  try {
    await api.put(`/watchlist/items/${moveTarget.value.id}`, { group_id: moveGroupId.value })
    success.value = '自选基金已移动'
    moveModalOpen.value = false
    await loadGroups(activeGroupId.value)
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    moveSaving.value = false
  }
}

function openNotes(item) {
  notesTarget.value = item
  notesText.value = item.notes || ''
  error.value = ''
  modalError.value = ''
  success.value = ''
  notesModalOpen.value = true
}

function closeNotesModal() {
  if (notesSaving.value) return
  notesModalOpen.value = false
  modalError.value = ''
}

async function submitNotes() {
  if (!notesTarget.value) return
  notesSaving.value = true
  modalError.value = ''
  success.value = ''
  try {
    await api.put(`/watchlist/items/${notesTarget.value.id}`, { notes: notesText.value })
    success.value = '备注已保存'
    notesModalOpen.value = false
    await loadGroups(activeGroupId.value)
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    notesSaving.value = false
  }
}

async function removeItem(item) {
  if (!confirm(`从当前分组移除 ${item.fund_name}？`)) return
  try {
    await api.delete(`/watchlist/items/${item.id}`)
    success.value = '自选基金已移除'
    await loadGroups(activeGroupId.value)
  } catch (err) {
    error.value = errorMessage(err)
  }
}

onMounted(async () => {
  try {
    await loadGroups()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="watchlist-layout">
    <aside class="panel watchlist-groups">
      <div class="panel-head">
        <div>
          <p class="card-label">WATCHLIST GROUPS</p>
          <h3>自选分组</h3>
        </div>
        <button class="secondary-button compact" type="button" @click="openCreateGroup">新建</button>
      </div>

      <div class="group-list">
        <button
          v-for="group in groups"
          :key="group.id"
          class="group-item"
          :class="{ active: activeGroup?.id === group.id }"
          type="button"
          @click="activeGroupId = group.id"
        >
          <span>☆</span>
          <div><b>{{ group.name }}</b><small>{{ group.item_count }} 只基金</small></div>
          <i @click.stop="openRenameGroup(group)">编辑</i>
        </button>
      </div>
      <button
        v-if="activeGroup && groups.length > 1"
        class="delete-group"
        type="button"
        @click="deleteGroup(activeGroup)"
      >
        删除当前分组
      </button>
    </aside>

    <section class="watchlist-content">
      <div class="panel watchlist-toolbar">
        <div>
          <p class="card-label">ACTIVE GROUP</p>
          <h2>{{ activeGroup?.name || '我的自选' }}</h2>
        </div>
        <button class="primary-button compact" type="button" :disabled="!activeGroup" @click="openAddFund">
          添加基金
        </button>
      </div>

      <p v-if="error" class="error-box">{{ error }}</p>
      <p v-if="success" class="success-box">{{ success }}</p>
      <div v-if="loading" class="loading-state">正在读取自选基金…</div>
      <section v-else class="panel watchlist-table-panel">
        <div class="panel-head">
          <div><p class="card-label">FUND MONITOR</p><h3>分组基金监控</h3></div>
          <span class="data-tag">{{ activeGroup?.item_count || 0 }} 只</span>
        </div>
        <div v-if="!activeGroup?.items.length" class="empty-state">
          当前分组还没有基金。点击上方“添加基金”打开弹窗添加第一只自选基金。
        </div>
        <div v-else class="table-wrap">
          <table class="research-table">
            <thead>
              <tr>
                <th>基金</th><th>最新净值</th><th>当日</th>
                <th>本周</th><th>本月</th><th>近一年</th><th>近三年</th>
                <th>基金规模</th><th>分组</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in activeGroup.items" :key="item.id">
                <td><b>{{ item.fund_name }}</b><small>{{ item.fund_code }} · {{ item.notes || '暂无备注' }}</small></td>
                <td>{{ item.latest_nav?.toFixed(4) || '—' }}<small>{{ item.nav_date }}</small></td>
                <td :class="item.daily_return >= 0 ? 'positive' : 'negative'">{{ metricRate(item.daily_return) }}</td>
                <td :class="item.week_return >= 0 ? 'positive' : 'negative'">{{ metricRate(item.week_return) }}</td>
                <td :class="item.month_return >= 0 ? 'positive' : 'negative'">{{ metricRate(item.month_return) }}</td>
                <td :class="item.one_year_return >= 0 ? 'positive' : 'negative'">{{ metricRate(item.one_year_return) }}</td>
                <td :class="item.three_year_return >= 0 ? 'positive' : 'negative'">{{ metricRate(item.three_year_return) }}</td>
                <td>{{ fundSize(item.fund_size) }}<small>{{ item.scale_date || '' }}</small></td>
                <td>
                  <b>{{ groupNameById(item.group_id) }}</b>
                  <button class="text-button" type="button" @click="openMove(item)">移动</button>
                </td>
                <td>
                  <div class="row-actions">
                    <button type="button" @click="openNotes(item)">备注</button>
                    <button class="danger" type="button" @click="removeItem(item)">移除</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </section>

    <FormModal
      :show="groupModalOpen"
      :title="groupEditingId ? '编辑自选分组' : '新建自选分组'"
      eyebrow="GROUP FORM"
      @close="closeGroupModal"
    >
      <form class="stack-form" @submit.prevent="submitGroup">
        <label>
          分组名称
          <input v-model.trim="groupName" required maxlength="80" placeholder="例如：稳健观察、科技成长、短期跟踪" />
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="groupSaving" @click="closeGroupModal">取消</button>
          <button class="primary-button" :disabled="groupSaving">{{ groupSaving ? '保存中…' : '提交' }}</button>
        </div>
      </form>
    </FormModal>

    <FormModal :show="addModalOpen" title="添加自选基金" eyebrow="WATCHLIST FORM" wide @close="closeAddModal">
      <div class="stack-form">
        <form class="modal-search" @submit.prevent="searchFunds">
          <input v-model.trim="searchKeyword" placeholder="搜索代码、名称或拼音" />
          <button class="primary-button compact" :disabled="searching">{{ searching ? '搜索中…' : '搜索基金' }}</button>
        </form>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <label>
          自选备注
          <textarea v-model="addNotes" rows="2" placeholder="可选，添加后会写入选中的基金"></textarea>
        </label>
        <div v-if="searchResults.length" class="modal-results">
          <button
            v-for="fund in searchResults"
            :key="fund.fund_code"
            type="button"
            :disabled="Boolean(addingFundCode)"
            @click="addFund(fund)"
          >
            <span>{{ fund.fund_code }}</span>
            <b>{{ fund.fund_name }}</b>
            <small>{{ fund.fund_type }} · 加入 {{ activeGroup?.name }}</small>
          </button>
        </div>
        <div v-else class="empty-state compact">输入关键词并点击搜索，再选择要加入的基金。</div>
      </div>
    </FormModal>

    <FormModal :show="moveModalOpen" title="移动自选基金" eyebrow="MOVE FORM" @close="closeMoveModal">
      <form class="stack-form" @submit.prevent="submitMove">
        <label>
          目标分组
          <select v-model="moveGroupId">
            <option v-for="group in groups" :key="group.id" :value="group.id">{{ group.name }}</option>
          </select>
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="moveSaving" @click="closeMoveModal">取消</button>
          <button class="primary-button" :disabled="moveSaving">{{ moveSaving ? '移动中…' : '确认移动' }}</button>
        </div>
      </form>
    </FormModal>

    <FormModal :show="notesModalOpen" title="编辑自选备注" eyebrow="NOTES FORM" @close="closeNotesModal">
      <form class="stack-form" @submit.prevent="submitNotes">
        <label>
          备注
          <textarea v-model="notesText" rows="4" placeholder="写下你的跟踪理由、观察点或止盈止损计划"></textarea>
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="notesSaving" @click="closeNotesModal">取消</button>
          <button class="primary-button" :disabled="notesSaving">{{ notesSaving ? '保存中…' : '保存备注' }}</button>
        </div>
      </form>
    </FormModal>
  </div>
</template>
