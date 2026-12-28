/** 3D 引擎内部的共享类型定义（与 Vue 层解耦，只依赖 src/types 的数据结构）。 */
import type * as THREE from 'three'
import type { ArtifactInfo } from '../types'

export interface MaterialBackup {
  emissive: THREE.Color
  emissiveIntensity: number
  color: THREE.Color
}

/** 一个可分解部件：obj 的初始局部位置 base + 分解满位移 offset（父节点坐标系） */
export interface ExplodePart {
  obj: THREE.Object3D
  base: THREE.Vector3
  offset: THREE.Vector3
}

/** 一件文物在运行时的全部状态 */
export interface ArtifactRuntime {
  info: ArtifactInfo
  /** 文物根节点（直接挂在 artifactsRoot 下，位置即展台世界坐标） */
  root: THREE.Group
  /** 原始模型根节点（GLB 的 gltf.scene，挂在 root 下） */
  model: THREE.Object3D
  meshes: THREE.Mesh[]
  /** 高亮前备份的材质参数（材质为每件文物独立克隆，修改互不影响） */
  materialBackup: Map<THREE.Material, MaterialBackup>
  /** 边缘泛光壳（沿法线外扩的背面壳，只在轮廓周围发光，不改变文物本体颜色） */
  glowMaterials: THREE.ShaderMaterial[]
  /** 当前基础泛光强度（手持时用于呼吸脉动） */
  glowBaseOpacity: number
  initialPosition: THREE.Vector3
  initialRotation: THREE.Euler
  initialScale: number
  /** 初始姿态下的世界包围盒（用于计算手持距离、落地偏移） */
  restBox: THREE.Box3
  /** 包围球半径（用于手持距离） */
  radius: number
  fractured: boolean
  held: boolean
  /** 是否被移动过（重置时恢复初始位置） */
  moved: boolean
  /** 结构分解：当前是否处于分解态 */
  exploded: boolean
  /** 分解进度（0 = 组合，1 = 完全展开）与目标进度 */
  explodeT: number
  explodeTarget: number
  /** 分解方案（首次点击「分解」时惰性构建；null 且 built=true 表示无法分解） */
  explodeParts: ExplodePart[] | null
  explodeBuilt: boolean
}

export type ToastType = 'info' | 'success' | 'warn' | 'error'

/** 渲染性能状态（用于界面提示：软件渲染 / 自动降分辨率） */
export interface PerfInfo {
  /** 是否检测到软件渲染（浏览器未启用 GPU 硬件加速） */
  software: boolean
  /** WebGL 报告的实际显卡 / 渲染器名称 */
  gpu: string
  /** 当前动态分辨率缩放（0.5 ~ 1，1 为基准分辨率） */
  scale: number
  /** 当前实际使用的像素比（含设备 DPR 与缩放） */
  pixelRatio: number
}

export interface XrState {
  supported: boolean
  presenting: boolean
}

/** 展厅照明模式：normal 常规暖光照明 / exhibition 仅保留照射浮雕墙与文物的展陈射灯 */
export type LightingMode = 'normal' | 'exhibition'

/** 引擎 → Vue 界面的事件回调 */
export interface EngineCallbacks {
  onLoadProgress?: (ratio: number, label: string) => void
  onReady?: () => void
  onError?: (message: string) => void
  onHoverChange?: (artifactId: number | null) => void
  onSelectChange?: (artifact: ArtifactInfo | null) => void
  onHoldChange?: (artifactId: number | null) => void
  onFractureChange?: (artifactId: number, fractured: boolean) => void
  /** 结构分解状态变化（展开 / 复原） */
  onExplodeChange?: (artifactId: number, exploded: boolean) => void
  onLockChange?: (locked: boolean) => void
  onGuideBlocked?: () => void
  onNarrationEnded?: () => void
  onXrChange?: (state: XrState) => void
  onToast?: (message: string, type?: ToastType) => void
  /** 按下/再次按下墙面灯光开关时触发（常规照明 ↔ 展陈射灯） */
  onLightingChange?: (mode: LightingMode) => void
  /** 准星/指针悬停在墙面灯光开关上 */
  onSwitchHoverChange?: (hovered: boolean) => void
  /** 渲染画质/性能状态变化（初始化、探测到软件渲染、动态降分辨率时触发） */
  onPerfChange?: (info: PerfInfo) => void
}
