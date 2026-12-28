export type Role = 'user' | 'admin'

export interface UserInfo {
  id: number
  username: string
  nickname: string
  email?: string | null
  role: Role
  status: number
  last_login_at?: string | null
  created_at?: string | null
}

export interface AudioInfo {
  id: number
  name: string
  url: string
  duration_sec: number
  audio_type?: 'hall_guide' | 'artifact'
  file_path?: string
  file_size_bytes?: number
  mime_type?: string
  status?: number
  referenced_count?: number
  is_active_guide?: boolean
  created_at?: string | null
  updated_at?: string | null
}

export type Vec3 = [number, number, number]

export interface ArtifactTransform {
  position: Vec3
  rotation: Vec3
  scale: number
}

export interface ArtifactCollider {
  size: Vec3
  offset: Vec3
}

export interface ArtifactInteract {
  pickable: boolean
  fracturable: boolean
  /** 是否可在展厅中展开结构分解（缺省视为允许） */
  explodable?: boolean
  /** 是否可按 F 拾取移动（缺省视为允许；固定展品为 false，仍可点选查看） */
  movable?: boolean
  click_distance: number
}

/** 展厅接口与后台接口共用的文物结构 */
export interface ArtifactInfo {
  id: number
  code: string
  name: string
  category: string
  era: string
  summary: string
  description: string
  cover_image_path: string | null
  cover_url: string | null
  model_path: string
  model_url: string
  fragment_model_path: string | null
  fragment_model_url: string | null
  audio_id: number | null
  audio: AudioInfo | null
  transform: ArtifactTransform
  collider: ArtifactCollider | null
  interact: ArtifactInteract
  status: number
  sort_order: number
  created_at?: string | null
  updated_at?: string | null
}

/** 新增 / 编辑文物的请求体 */
export interface ArtifactPayload {
  code: string
  name: string
  category: string
  era: string
  summary: string
  description: string
  cover_image_path: string | null
  model_path: string
  fragment_model_path: string | null
  audio_id: number | null
  transform: ArtifactTransform
  collider: ArtifactCollider | null
  interact: ArtifactInteract
  status: number
  sort_order: number
}

export interface SceneData {
  scene_version: string
  hall: { name: string; model_url: string; spawn: Vec3 }
  hall_guide: { id: number; name: string; url: string; duration_sec: number } | null
  artifacts: ArtifactInfo[]
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface AdminStats {
  artifact_total: number
  artifact_online: number
  audio_total: number
  user_total: number
  categories: string[]
  recent_artifacts: Array<{
    id: number
    code: string
    name: string
    category: string
    status: number
    updated_at: string | null
  }>
}
