import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('fund_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('fund_token')
      localStorage.removeItem('fund_user')
      if (location.pathname !== '/login') location.href = '/login'
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error) {
  if (error.code === 'ECONNABORTED') {
    return '请求超时：当前任务耗时较长，请确认后端、Embedding 服务和大模型服务正常后重试。'
  }
  const detail = error.response?.data?.detail
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join('；')
  return detail || error.message || '请求失败'
}

export default api
