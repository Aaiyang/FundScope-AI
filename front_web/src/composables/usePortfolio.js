import { ref } from 'vue'
import api from '../api/client'

export function usePortfolio() {
  const portfolio = ref(null)
  const summary = ref(null)

  async function loadPortfolio() {
    const { data } = await api.get('/portfolios')
    portfolio.value = data[0] || null
    return portfolio.value
  }

  async function loadSummary() {
    if (!portfolio.value) await loadPortfolio()
    if (!portfolio.value) return null
    const { data } = await api.get(`/portfolios/${portfolio.value.id}/summary`, { timeout: 60000 })
    summary.value = data
    return data
  }

  return { portfolio, summary, loadPortfolio, loadSummary }
}
