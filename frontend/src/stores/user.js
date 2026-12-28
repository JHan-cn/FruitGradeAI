import { defineStore } from 'pinia'
import { api } from '../api'

export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: null,
    roles: [],
    permissions: []
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token),
    isAdmin: (state) => state.roles.includes('SUPER_ADMIN') || state.roles.includes('ADMIN'),
    mustChangePassword: (state) => Boolean(state.user?.must_change_password),
    displayName: (state) => state.user?.real_name || state.user?.username || '未登录'
  },
  actions: {
    async login(username, password) {
      const res = await api.login({ username, password })
      const data = res.data
      this.token = data.access_token
      this.user = data.user
      this.roles = data.roles || []
      localStorage.setItem('token', data.access_token)
      return data
    },
    async fetchMe() {
      const res = await api.me()
      this.user = res.data.user
      this.roles = res.data.roles || []
      this.permissions = res.data.permissions || []
      return res.data
    },
    async logout() {
      try {
        await api.logout()
      } catch (e) {
        /* 忽略登出接口异常 */
      }
      this.token = ''
      this.user = null
      this.roles = []
      this.permissions = []
      localStorage.removeItem('token')
    }
  }
})