import { http } from './http'
import type {
  AdminStats,
  ArtifactInfo,
  ArtifactPayload,
  AudioInfo,
  PageResult,
  SceneData,
  UserInfo,
} from '../types'

// ------------------------------ 认证 ------------------------------
export const authApi = {
  config: () => http.get<{ allow_register: boolean; app_name: string }>('/auth/config'),
  login: (username: string, password: string) =>
    http.post<{ access_token: string; token_type: string; expires_in: number; user: UserInfo }>(
      '/auth/login',
      { username, password },
    ),
  register: (payload: { username: string; password: string; nickname?: string }) =>
    http.post<UserInfo>('/auth/register', payload),
  me: () => http.get<UserInfo>('/auth/me'),
  changePassword: (old_password: string, new_password: string) =>
    http.put<null>('/auth/password', { old_password, new_password }),
}

// ------------------------------ 展厅 ------------------------------
export const exhibitionApi = {
  scene: () => http.get<SceneData>('/exhibition/scene'),
  artifact: (id: number) => http.get<ArtifactInfo>(`/exhibition/artifacts/${id}`),
}

// ------------------------------ 管理后台：文物 ------------------------------
export interface ArtifactQuery {
  keyword?: string
  category?: string
  status?: number | ''
  page?: number
  page_size?: number
}

export const adminArtifactApi = {
  list: (params: ArtifactQuery) => http.get<PageResult<ArtifactInfo>>('/admin/artifacts', params),
  detail: (id: number) => http.get<ArtifactInfo>(`/admin/artifacts/${id}`),
  create: (payload: ArtifactPayload) => http.post<ArtifactInfo>('/admin/artifacts', payload),
  update: (id: number, payload: ArtifactPayload) =>
    http.put<ArtifactInfo>(`/admin/artifacts/${id}`, payload),
  setStatus: (id: number, status: number) =>
    http.patch<{ id: number; status: number }>(`/admin/artifacts/${id}/status`, { status }),
  remove: (id: number) => http.delete<{ id: number; status: number }>(`/admin/artifacts/${id}`),
}

// ------------------------------ 管理后台：语音 ------------------------------
export interface AudioQuery {
  keyword?: string
  audio_type?: string
  status?: number | ''
  page?: number
  page_size?: number
}

export const adminAudioApi = {
  list: (params: AudioQuery) => http.get<PageResult<AudioInfo>>('/admin/audios', params),
  create: (form: FormData, onProgress?: (percent: number) => void) =>
    http.post<AudioInfo>('/admin/audios', form, {
      timeout: 120000,
      onUploadProgress: (e) => {
        if (e.total) onProgress?.(Math.round((e.loaded / e.total) * 100))
      },
    }),
  update: (id: number, payload: { name?: string; audio_type?: string; status?: number }) =>
    http.put<AudioInfo>(`/admin/audios/${id}`, payload),
  remove: (id: number) => http.delete<{ id: number }>(`/admin/audios/${id}`),
}

// ------------------------------ 管理后台：上传与用户 ------------------------------
export const adminUploadApi = {
  model: (file: File, onProgress?: (percent: number) => void) => {
    const form = new FormData()
    form.append('file', file)
    return http.post<{ path: string; url: string; file_name: string; size_bytes: number }>(
      '/admin/uploads/model',
      form,
      {
        timeout: 300000,
        onUploadProgress: (e) => {
          if (e.total) onProgress?.(Math.round((e.loaded / e.total) * 100))
        },
      },
    )
  },
  image: (file: File, onProgress?: (percent: number) => void) => {
    const form = new FormData()
    form.append('file', file)
    return http.post<{
      path: string
      url: string
      file_name: string
      size_bytes: number
      width: number
      height: number
    }>('/admin/uploads/image', form, {
      timeout: 120000,
      onUploadProgress: (e) => {
        if (e.total) onProgress?.(Math.round((e.loaded / e.total) * 100))
      },
    })
  },
}

export const adminUserApi = {
  list: (params: { keyword?: string; role?: string; status?: number | ''; page?: number; page_size?: number }) =>
    http.get<PageResult<UserInfo>>('/admin/users', params),
  setStatus: (id: number, status: number) =>
    http.patch<UserInfo>(`/admin/users/${id}/status`, { status }),
  setRole: (id: number, role: string) => http.patch<UserInfo>(`/admin/users/${id}/role`, { role }),
}

export const adminStatsApi = {
  get: () => http.get<AdminStats>('/admin/stats'),
}
