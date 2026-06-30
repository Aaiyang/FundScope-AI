<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from './stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const pageTitle = computed(() => route.meta.title || 'FundScope AI')
const navItems = [
  { path: '/', icon: '◆', label: '组合总览' },
  { path: '/holdings', icon: '▣', label: '持仓管理' },
  { path: '/transactions', icon: '↔', label: '交易记录' },
  { path: '/funds', icon: '⌁', label: '基金研究' },
  { path: '/watchlist', icon: '☆', label: '我的自选' },
  { path: '/news', icon: '◈', label: '资讯影响' },
  { path: '/tasks', icon: '☷', label: '任务与提醒' },
  { path: '/rag-docs', icon: '▤', label: 'RAG 文档库' },
  { path: '/agent', icon: '✦', label: 'AI 研究助手' },
  { path: '/traces', icon: '⌘', label: 'Agent Trace' },
  { path: '/agent-monitor', icon: '◎', label: 'Agent 监控' },
]

function logout() {
  auth.logout()
  router.push('/login')
}
</script>

<template>
  <router-view v-if="route.meta.public" />
  <div v-else class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">F</div>
        <div>
          <strong>FundScope</strong>
          <span>AI RESEARCH</span>
        </div>
      </div>

      <nav class="nav-list">
        <router-link v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          <span class="nav-icon">{{ item.icon }}</span>
          {{ item.label }}
        </router-link>
      </nav>

      <div class="side-note">
        <span class="dot"></span>
        <div>
          <b>MVP 演示模式</b>
          <p>真实净值已接入，研究文档含演示资料</p>
        </div>
      </div>
    </aside>

    <main class="main-area">
      <header class="topbar">
        <div>
          <p class="eyebrow">FUND INTELLIGENCE</p>
          <h1>{{ pageTitle }}</h1>
        </div>
        <div class="user-menu">
          <div class="avatar">{{ auth.user?.username?.slice(0, 1).toUpperCase() }}</div>
          <div>
            <strong>{{ auth.user?.username }}</strong>
            <span>{{ auth.user?.risk_preference === 'balanced' ? '稳健平衡型' : auth.user?.risk_preference }}</span>
          </div>
          <button class="icon-button" title="退出登录" @click="logout">↪</button>
        </div>
      </header>
      <section class="page-content">
        <router-view />
      </section>
    </main>
  </div>
</template>
