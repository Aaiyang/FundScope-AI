<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { errorMessage } from '../api/client'

const router = useRouter()
const auth = useAuthStore()
const mode = ref('login')
const loading = ref(false)
const error = ref('')
const form = reactive({
  username: 'demo',
  email: '',
  password: 'demo123456',
  risk_preference: 'balanced',
})

async function submit() {
  loading.value = true
  error.value = ''
  try {
    if (mode.value === 'login') {
      await auth.login({ username: form.username, password: form.password })
    } else {
      await auth.register(form)
    }
    router.push('/')
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <section class="login-story">
      <div class="brand light">
        <div class="brand-mark">F</div>
        <div><strong>FundScope</strong><span>AI RESEARCH</span></div>
      </div>
      <div class="story-copy">
        <p class="eyebrow">LANGGRAPH · RAG · PORTFOLIO</p>
        <h1>让基金数据，<br />变成可追溯的判断。</h1>
        <p>管理持仓、理解收益、检索报告，并查看每一次 Agent 分析的完整执行轨迹。</p>
      </div>
      <div class="story-stats">
        <div><strong>4</strong><span>Agent 节点</span></div>
        <div><strong>6</strong><span>核心模块</span></div>
        <div><strong>100%</strong><span>来源可追溯</span></div>
      </div>
    </section>

    <section class="login-panel">
      <form class="login-card" @submit.prevent="submit">
        <div>
          <p class="eyebrow">WELCOME BACK</p>
          <h2>{{ mode === 'login' ? '登录研究工作台' : '创建你的研究账户' }}</h2>
          <p class="muted">{{ mode === 'login' ? '使用演示账户，立即查看完整 MVP。' : '注册后会自动创建默认基金组合。' }}</p>
        </div>

        <label>
          用户名或邮箱
          <input v-model.trim="form.username" required minlength="3" placeholder="输入用户名" />
        </label>
        <label v-if="mode === 'register'">
          邮箱
          <input v-model.trim="form.email" required type="email" placeholder="name@example.com" />
        </label>
        <label>
          密码
          <input v-model="form.password" required minlength="6" type="password" placeholder="至少 6 位" />
        </label>

        <p v-if="error" class="error-box">{{ error }}</p>
        <button class="primary-button full" :disabled="loading">
          {{ loading ? '正在验证…' : mode === 'login' ? '进入工作台' : '创建账户' }}
        </button>

        <button type="button" class="text-button" @click="mode = mode === 'login' ? 'register' : 'login'">
          {{ mode === 'login' ? '没有账户？立即注册' : '已有账户？返回登录' }}
        </button>
        <div v-if="mode === 'login'" class="demo-credentials">
          <span>演示账户</span><b>demo</b><span>/</span><b>demo123456</b>
        </div>
      </form>
    </section>
  </div>
</template>
