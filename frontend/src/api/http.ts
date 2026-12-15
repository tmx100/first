import axios, { type AxiosRequestConfig } from 'axios'

/** 后端统一响应结构：{ code, message, data } */
interface ApiEnvelope<T = unknown> {
  code: number
  message: string
  data: T
}

/** 业务错误：message 可直接展示给用户，status 为 HTTP 状态码 */
export class ApiError extends Error {
  status?: number
  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const TOKEN_KEY = 'srh_token'
const USER_KEY = 'srh_user'

const instance = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

// 请求拦截：自动携带 JWT
instance.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers = config.headers || ({} as any)
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截：解包 data；统一错误提示与 401 处理
instance.interceptors.response.use(
  (response) => {
    const body = response.data as ApiEnvelope
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code !== 0) {
        return Promise.reject(new ApiError(body.message || '请求失败', response.status))
      }
      return body.data as any
    }
    return response.data
  },
  (error) => {
    const status: number | undefined = error.response?.status
    const url: string = error.config?.url || ''
    let message: string = error.response?.data?.message
    if (!message) {
      if (error.code === 'ECONNABORTED') message = '请求超时，请稍后重试'
      else if (!error.response) message = '无法连接服务器，请确认后端服务已启动'
      else message = `请求失败（${status}）`
    }

    // Token 失效：清理登录态并跳转登录页（登录接口本身的 401 不跳转）
    if (status === 401 && !url.includes('/auth/login')) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      if (!window.location.pathname.startsWith('/login')) {
        const redirect = encodeURIComponent(window.location.pathname + window.location.search)
        window.location.href = `/login?expired=1&redirect=${redirect}`
      }
    }
    return Promise.reject(new ApiError(message, status))
  },
)

/** 类型友好的请求封装：返回值已是后端 data 字段 */
export const http = {
  get<T = any>(url: string, params?: Record<string, any>, config?: AxiosRequestConfig): Promise<T> {
    return instance.get(url, { ...config, params }) as unknown as Promise<T>
  },
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> {
    return instance.post(url, data, config) as unknown as Promise<T>
  },
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> {
    return instance.put(url, data, config) as unknown as Promise<T>
  },
  patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> {
    return instance.patch(url, data, config) as unknown as Promise<T>
  },
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T> {
    return instance.delete(url, config) as unknown as Promise<T>
  },
}

export { TOKEN_KEY, USER_KEY }
