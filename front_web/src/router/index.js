import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/LoginView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: LoginView, meta: { public: true } },
    { path: '/', component: () => import('../views/DashboardView.vue'), meta: { title: '组合总览' } },
    { path: '/holdings', component: () => import('../views/HoldingsView.vue'), meta: { title: '持仓管理' } },
    { path: '/transactions', component: () => import('../views/TransactionsView.vue'), meta: { title: '交易记录' } },
    { path: '/funds', component: () => import('../views/FundsView.vue'), meta: { title: '基金研究' } },
    { path: '/watchlist', component: () => import('../views/WatchlistView.vue'), meta: { title: '我的自选' } },
    { path: '/news', component: () => import('../views/NewsView.vue'), meta: { title: '资讯影响' } },
    { path: '/tasks', component: () => import('../views/TaskCenterView.vue'), meta: { title: '任务与提醒' } },
    { path: '/rag-docs', component: () => import('../views/RagDocumentsView.vue'), meta: { title: 'RAG 文档库' } },
    { path: '/agent', component: () => import('../views/AgentView.vue'), meta: { title: 'AI 研究助手' } },
    { path: '/traces', component: () => import('../views/TraceView.vue'), meta: { title: 'Agent Trace' } },
    { path: '/agent-monitor', component: () => import('../views/AgentMonitorView.vue'), meta: { title: 'Agent 监控' } },
  ],
})

router.beforeEach((to) => {
  const loggedIn = Boolean(localStorage.getItem('fund_token'))
  if (!to.meta.public && !loggedIn) return '/login'
  if (to.path === '/login' && loggedIn) return '/'
})

export default router
