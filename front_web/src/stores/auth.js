import { defineStore } from 'pinia'
import api from '../api/client'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('fund_token') || '',
    user: JSON.parse(localStorage.getItem('fund_user') || 'null'),
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token),
  },
  actions: {
    saveSession(data) {
      this.token = data.access_token
      this.user = data.user
      localStorage.setItem('fund_token', data.access_token)
      localStorage.setItem('fund_user', JSON.stringify(data.user))
    },
    async login(payload) {
      const { data } = await api.post('/auth/login', payload)
      this.saveSession(data)
    },
    async register(payload) {
      const { data } = await api.post('/auth/register', payload)
      this.saveSession(data)
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('fund_token')
      localStorage.removeItem('fund_user')
    },
  },
})
