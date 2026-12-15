import { defineStore } from 'pinia'
import { authApi } from '../api'
import { TOKEN_KEY, USER_KEY } from '../api/http'
import type { UserInfo } from '../types'

function readStoredUser(): UserInfo | null {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

/** 登录态：token + 用户信息（同时持久化到 localStorage） */
export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem(TOKEN_KEY) || '',
    user: readStoredUser() as UserInfo | null,
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token),
    isAdmin: (state) => state.user?.role === 'admin',
  },
  actions: {
    persist() {
      if (this.token) localStorage.setItem(TOKEN_KEY, this.token)
      else localStorage.removeItem(TOKEN_KEY)
      if (this.user) localStorage.setItem(USER_KEY, JSON.stringify(this.user))
      else localStorage.removeItem(USER_KEY)
    },
    async login(username: string, password: string) {
      const data = await authApi.login(username, password)
      this.token = data.access_token
      this.user = data.user
      this.persist()
      return data.user
    },
    async register(payload: { username: string; password: string; nickname?: string }) {
      return authApi.register(payload)
    },
    async fetchMe() {
      const user = await authApi.me()
      this.user = user
      this.persist()
      return user
    },
    clear() {
      this.token = ''
      this.user = null
      this.persist()
    },
  },
})
