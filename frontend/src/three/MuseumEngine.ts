/**
 * MuseumEngine —— 3D 展厅总控（纯 Three.js，不依赖 Vue）。
 *
 * 职责：组装场景、灯光、WebXR、玩家、拾取/拖拽/碎裂/重置、语音，并把状态通过回调抛给界面层。
 * Vue 页面只需要：new MuseumEngine(...) → load(sceneData) → enter()，并在卸载时 dispose()。
 *
 * 交互约定：
 *   - 未锁定鼠标：鼠标自由移动，悬停高亮文物，左键点击选中并播放讲解；点击空白处取消选中/锁定鼠标。
 *   - 锁定鼠标（PointerLock）：准星居中，鼠标控制视角，WASD/方向键移动，Shift 加速，左键选中准星指向的文物，Esc 释放鼠标。
 *   - 按下 F：拾取选中的文物（自动释放鼠标锁定以便拖拽）；按住 F 期间移动鼠标拖动文物，滚轮调节远近；松开 F 放下。
 *   - B / 破坏按钮：碎裂选中的文物；R / 重置按钮：恢复完整模型与初始位置。
 *   - WebXR：支持 immersive-vr 时显示“进入 VR”，手柄扳机选中文物、摇杆移动。
 */
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { ArtifactInfo, SceneData } from '../types'
import { AssetLoader, type LoadTask } from './AssetLoader'
import { AudioManager } from './AudioManager'
import { buildStaticCollider, type StaticCollider } from './collisions'
import { FractureEffect } from './FractureEffect'
import { PlayerController } from './PlayerController'
import type { ArtifactRuntime, EngineCallbacks, MaterialBackup, PerfInfo, XrState } from './types'

const DEG2RAD = Math.PI / 180
const HOVER_EMISSIVE = new THREE.Color(0x2b6fa8)
const SELECT_EMISSIVE = new THREE.Color(0x46c8ff)
/** 手持文物时可移动的粗略空间范围（展厅室内） */
const HOLD_BOUNDS = { minX: -10.5, maxX: 10.5, minZ: -13, maxZ: 11, minY: 0.3, maxY: 6.5 }

/** 像素预算：常规设备约 360 万像素、软件渲染设备约 135 万像素，避免高分屏填充率爆炸 */
const PIXEL_BUDGET_NORMAL = 3_600_000
const PIXEL_BUDGET_LOW = 1_350_000
/** 软件渲染（SwiftShader / llvmpipe / 基本渲染驱动）的关键词 */
const SOFTWARE_GL_RE = /swiftshader|llvmpipe|softpipe|basic render|software|mesa offscreen/i

interface GpuProfile {
  label: string
  software: boolean
}

/**
 * 在创建正式渲染器之前，用一个临时离屏上下文探测浏览器实际使用的 GPU。
 * 若浏览器关闭了硬件加速（或驱动被禁用），会拿到 SwiftShader 等软件渲染器名称，
 * 此时直接以“流畅档”初始化：关闭抗锯齿与实时阴影、降低像素预算。
 */
function detectGpuProfile(): GpuProfile {
  try {
    const probe = document.createElement('canvas')
    const gl = (probe.getContext('webgl2') || probe.getContext('webgl')) as WebGLRenderingContext | null
    if (!gl) return { label: 'WebGL 不可用', software: false }
    const ext = gl.getExtension('WEBGL_debug_renderer_info') as {
      UNMASKED_RENDERER_WEBGL: number
      UNMASKED_VENDOR_WEBGL: number
    } | null
    const renderer = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)) || ''
    const vendor = ext ? String(gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) || '') : ''
    const label = `${vendor} ${renderer}`.trim() || '未知渲染器'
    gl.getExtension('WEBGL_lose_context')?.loseContext()
    return { label, software: SOFTWARE_GL_RE.test(label) }
  } catch {
    return { label: '未知渲染器', software: false }
  }
}

interface DropAnim {
  rt: ArtifactRuntime
  target: THREE.Vector3
  vy: number
}

interface RespawnAnim {
  rt: ArtifactRuntime
  elapsed: number
}

export interface MuseumEngineOptions {
  container: HTMLElement
  callbacks: EngineCallbacks
}

export class MuseumEngine {
  private readonly container: HTMLElement
  private readonly callbacks: EngineCallbacks

  private readonly renderer: THREE.WebGLRenderer
  private readonly scene = new THREE.Scene()
  private readonly camera: THREE.PerspectiveCamera
  private readonly clock = new THREE.Clock()
  private readonly loader = new AssetLoader()
  private readonly audio = new AudioManager()
  private fracture: FractureEffect
  private readonly player: PlayerController

  private collider: StaticCollider | null = null
  private envRT: THREE.WebGLRenderTarget | null = null
  private resizeObserver: ResizeObserver | null = null
  private hallRoot: THREE.Group | null = null
  private readonly artifactsRoot = new THREE.Group()
  private readonly runtimes = new Map<number, ArtifactRuntime>()
  /** 预切碎片 GLB 模板缓存：url → 模板根节点（加载失败为 null） */
  private readonly fragmentTemplates = new Map<string, THREE.Object3D | null>()

  // ---- 交互状态 ----
  private selectedId: number | null = null
  private hoveredId: number | null = null
  private heldId: number | null = null
  private holdByKey = false
  private holdDistance = 1.6
  private dropAnim: DropAnim | null = null
  private readonly respawnAnims: RespawnAnim[] = []
  private activePickables: THREE.Mesh[] = []
  private readonly raycaster = new THREE.Raycaster()
  private readonly pointerNdc = new THREE.Vector2(0, 0)
  private pointerInside = false
  private pointerDown: { x: number; y: number; time: number } | null = null
  private readonly tmpVecA = new THREE.Vector3()
  private readonly tmpVecB = new THREE.Vector3()
  private readonly tmpMatrix = new THREE.Matrix4()
  private readonly heldTarget = new THREE.Vector3()

  // ---- XR ----
  private xrSupported = false
  private xrSession: XRSession | null = null
  private readonly xrControllers: THREE.Group[] = []
  private readonly xrRaycaster = new THREE.Raycaster()

  private started = false
  private disposed = false
  private flashLight: THREE.PointLight | null = null
  private ambientTime = 0

  // ---- 渲染性能（GPU 探测 + 像素预算 + 动态分辨率） ----
  /** 浏览器实际使用的 GPU（软件渲染时自动切流畅档） */
  private readonly gpu: GpuProfile
  /** 是否为低性能档（软件渲染 / 无硬件加速） */
  private readonly lowTier: boolean
  /** 基准像素比上限：综合设备 DPR 与屏幕像素预算 */
  private basePixelRatio = 1
  /** 动态分辨率缩放（0.5 ~ 1）：帧率持续偏低时逐级降低，富余时缓慢回升 */
  private renderScale = 1
  private readonly minRenderScale: number
  private perfFrames = 0
  private perfTime = 0
  private perfCooldown = 0
  private lastPerfEmit = ''

  constructor(options: MuseumEngineOptions) {
    this.container = options.container
    this.callbacks = options.callbacks

    // ---------- 渲染器 ----------
    this.gpu = detectGpuProfile()
    this.lowTier = this.gpu.software
    this.minRenderScale = this.lowTier ? 0.5 : 0.65
    this.renderScale = this.lowTier ? 0.7 : 1
    this.updateBasePixelRatio()

    // 软件渲染时关闭 MSAA 与实时阴影，尽量保住交互帧率
    this.renderer = new THREE.WebGLRenderer({
      antialias: !this.lowTier,
      powerPreference: 'high-performance',
    })
    this.renderer.setPixelRatio(this.effectivePixelRatio())
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 0.92
    this.renderer.shadowMap.enabled = !this.lowTier
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.xr.enabled = true
    this.renderer.domElement.classList.add('museum-canvas')
    this.renderer.domElement.style.display = 'block'
    this.renderer.domElement.style.width = '100%'
    this.renderer.domElement.style.height = '100%'
    this.renderer.domElement.tabIndex = 0
    this.container.appendChild(this.renderer.domElement)

    // ---------- 相机 ----------
    const width = Math.max(this.container.clientWidth, 1)
    const height = Math.max(this.container.clientHeight, 1)
    this.camera = new THREE.PerspectiveCamera(62, width / height, 0.08, 400)
    this.camera.position.set(0, 1.62, 8)

    this.setupScene()
    this.setupLights()

    // ---------- 玩家 / 碎裂 / 音量 ----------
    this.player = new PlayerController(this.camera, this.renderer.domElement, {
      spawn: new THREE.Vector3(0, 0, 7.2),
    })
    this.scene.add(this.player.rig)
    this.player.onLockChange = (locked) => this.callbacks.onLockChange?.(locked)
    this.player.onRespawn = () => this.callbacks.onToast?.('已回到展厅入口', 'info')

    this.fracture = new FractureEffect(this.scene, null)

    this.audio.onGuideBlocked = () => this.callbacks.onGuideBlocked?.()
    this.audio.onNarrationEnded = () => this.callbacks.onNarrationEnded?.()

    this.setupXrControllers()
    this.bindEvents()
    this.resize()
    this.renderer.setAnimationLoop(this.tick)
    // 把 GPU 档位与初始像素比告知界面层（软件渲染时提示开启硬件加速）
    this.emitPerf()

    // 仅开发 / 端到端测试：暴露引擎实例，便于自动化脚本驱动交互（生产构建会被裁剪）
    if (import.meta.env.DEV) {
      ;(window as unknown as { __museumEngine?: MuseumEngine }).__museumEngine = this
    }
  }

  // ======================================================================
  // 渲染性能：像素预算 / 动态分辨率
  // ======================================================================
  /** 综合设备 DPR 与窗口 CSS 尺寸，计算基准像素比上限 */
  private updateBasePixelRatio(): void {
    const dpr = Math.max(window.devicePixelRatio || 1, 0.5)
    const w = Math.max(this.container.clientWidth, 1)
    const h = Math.max(this.container.clientHeight, 1)
    const budget = this.lowTier ? PIXEL_BUDGET_LOW : PIXEL_BUDGET_NORMAL
    const budgetRatio = Math.sqrt(budget / (w * h))
    // 下限 0.6：避免极小窗口把画面降得过糊；上限 2：与设备 DPR 对齐
    this.basePixelRatio = Math.min(dpr, 2, Math.max(0.6, budgetRatio))
  }

  private effectivePixelRatio(): number {
    return Math.max(0.45, this.basePixelRatio * this.renderScale)
  }

  private applyPixelRatio(): void {
    if (this.disposed || this.renderer.xr.isPresenting) return
    this.renderer.setPixelRatio(this.effectivePixelRatio())
  }

  private emitPerf(): void {
    const pixelRatio = this.effectivePixelRatio()
    const key = `${this.lowTier ? 1 : 0}|${Math.round(this.renderScale * 100)}|${pixelRatio.toFixed(2)}`
    if (key === this.lastPerfEmit) return
    this.lastPerfEmit = key
    const info: PerfInfo = {
      software: this.lowTier,
      gpu: this.gpu.label,
      scale: this.renderScale,
      pixelRatio,
    }
    this.callbacks.onPerfChange?.(info)
  }

  /**
   * 帧耗时驱动的动态分辨率：每约 1 秒统计一次平均 FPS。
   * 低于 45 FPS 时逐级降低 renderScale（每次 -0.15）；高于 58 FPS 且有余量时缓慢回升（+0.1）。
   * 带冷却窗口避免反复抖动；切换标签页等长卡顿帧会被忽略。
   */
  private updateAdaptiveQuality(rawDt: number): void {
    if (!this.started || this.renderer.xr.isPresenting || rawDt > 0.25) {
      this.perfFrames = 0
      this.perfTime = 0
      return
    }
    this.perfFrames += 1
    this.perfTime += rawDt
    if (this.perfTime < 1) return
    const fps = this.perfFrames / this.perfTime
    this.perfFrames = 0
    this.perfTime = 0
    if (this.perfCooldown > 0) {
      this.perfCooldown -= 1
      return
    }
    if (fps < 45 && this.renderScale > this.minRenderScale + 0.001) {
      this.renderScale = Math.max(this.minRenderScale, this.renderScale - 0.15)
      this.perfCooldown = 1
      this.applyPixelRatio()
      this.emitPerf()
    } else if (fps > 58 && this.renderScale < 1) {
      this.renderScale = Math.min(1, this.renderScale + 0.1)
      this.perfCooldown = 2
      this.applyPixelRatio()
      this.emitPerf()
    }
  }

  // ======================================================================
  // 场景搭建
  // ======================================================================
  private setupScene(): void {
    this.scene.background = new THREE.Color(0x03060e)
    this.scene.fog = new THREE.FogExp2(0x03060e, 0.0075)

    // 环境贴图：让金属 / 玻璃材质有柔和反射（强度压低，保持深空氛围）
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.envRT = pmrem.fromScene(new RoomEnvironment(), 0.04)
    this.scene.environment = this.envRT.texture
    this.scene.environmentIntensity = 0.24
    pmrem.dispose()

    this.artifactsRoot.name = 'artifacts-root'
    this.scene.add(this.artifactsRoot)

    // 星空：半径 90~170 的球面上撒点（关闭雾效，始终清晰）
    const starCount = 1100
    const positions = new Float32Array(starCount * 3)
    for (let i = 0; i < starCount; i++) {
      const theta = Math.random() * Math.PI * 2
      const phi = Math.acos(2 * Math.random() - 1)
      const r = 90 + Math.random() * 80
      positions[i * 3] = Math.sin(phi) * Math.cos(theta) * r
      positions[i * 3 + 1] = Math.cos(phi) * r
      positions[i * 3 + 2] = Math.sin(phi) * Math.sin(theta) * r
    }
    const starGeo = new THREE.BufferGeometry()
    starGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    const starMat = new THREE.PointsMaterial({
      color: 0xcfe6ff,
      size: 1.5,
      sizeAttenuation: false,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
      fog: false,
    })
    const stars = new THREE.Points(starGeo, starMat)
    stars.name = 'starfield'
    stars.frustumCulled = false
    this.scene.add(stars)
  }

  private setupLights(): void {
    // 半球环境光：上方冷蓝，地面深黑
    const hemi = new THREE.HemisphereLight(0x9cc8ff, 0x0a1220, 0.34)
    this.scene.add(hemi)

    // 主光：从右前上方打下，负责文物与展台的阴影
    const key = new THREE.DirectionalLight(0xd6e8ff, 1.35)
    key.position.set(7, 15, 9)
    key.target.position.set(0, 0.8, -2)
    key.castShadow = !this.lowTier
    key.shadow.mapSize.set(2048, 2048)
    key.shadow.camera.left = -15
    key.shadow.camera.right = 15
    key.shadow.camera.top = 16
    key.shadow.camera.bottom = -14
    key.shadow.camera.near = 1
    key.shadow.camera.far = 45
    key.shadow.bias = -0.0004
    key.shadow.normalBias = 0.03
    this.scene.add(key)
    this.scene.add(key.target)

    // 轮廓光：从后方打亮文物边缘
    const rim = new THREE.DirectionalLight(0x4f9dff, 0.75)
    rim.position.set(-9, 7, -12)
    this.scene.add(rim)

    // 展台气氛光：中央青色 + 两侧暖色
    const centerLight = new THREE.PointLight(0x46c8ff, 14, 18, 2)
    centerLight.position.set(0, 2.7, -2.5)
    this.scene.add(centerLight)
    this.flashLight = centerLight

    const warmLeft = new THREE.PointLight(0xffb454, 9, 13, 2)
    warmLeft.position.set(-5.2, 2.4, 2.7)
    this.scene.add(warmLeft)
    const warmRight = new THREE.PointLight(0xffb454, 9, 13, 2)
    warmRight.position.set(5.2, 2.4, 2.7)
    this.scene.add(warmRight)
  }

  private setupXrControllers(): void {
    for (let i = 0; i < 2; i++) {
      const controller = this.renderer.xr.getController(i)
      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(0, 0, 0),
        new THREE.Vector3(0, 0, -1),
      ])
      const line = new THREE.Line(
        lineGeo,
        new THREE.LineBasicMaterial({ color: 0x46c8ff, transparent: true, opacity: 0.85 }),
      )
      line.name = 'xr-pointer'
      line.scale.z = 6
      controller.add(line)
      controller.addEventListener('selectstart', () => this.handleXrSelect(controller))
      this.player.rig.add(controller)
      this.xrControllers.push(controller)
    }
  }

  // ======================================================================
  // 事件绑定
  // ======================================================================
  private bindEvents(): void {
    const canvas = this.renderer.domElement
    canvas.addEventListener('pointerdown', this.onPointerDown)
    canvas.addEventListener('pointermove', this.onPointerMove)
    canvas.addEventListener('pointerleave', this.onPointerLeave)
    canvas.addEventListener('pointerup', this.onPointerUp)
    canvas.addEventListener('wheel', this.onWheel, { passive: false })
    canvas.addEventListener('contextmenu', this.onContextMenu)
    window.addEventListener('keydown', this.onKeyDown)
    window.addEventListener('keyup', this.onKeyUp)

    if (typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.resize())
      this.resizeObserver.observe(this.container)
    } else {
      window.addEventListener('resize', this.resize)
    }
  }

  private onContextMenu = (event: Event): void => {
    event.preventDefault()
  }

  private updatePointerNdc(event: PointerEvent): void {
    const rect = this.renderer.domElement.getBoundingClientRect()
    if (rect.width < 1 || rect.height < 1) return
    this.pointerNdc.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    this.pointerNdc.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
  }

  private onPointerDown = (event: PointerEvent): void => {
    this.updatePointerNdc(event)
    if (event.button === 0) {
      this.pointerDown = { x: event.clientX, y: event.clientY, time: performance.now() }
    }
  }

  private onPointerMove = (event: PointerEvent): void => {
    this.updatePointerNdc(event)
    this.pointerInside = true
  }

  private onPointerLeave = (): void => {
    this.pointerInside = false
  }

  private onPointerUp = (event: PointerEvent): void => {
    if (event.button !== 0) return
    this.updatePointerNdc(event)
    // 指针锁定时：mousedown/mouseup 的坐标不再变化，直接用准星当前指向
    if (this.player.isLocked) {
      if (this.heldId === null) {
        if (this.hoveredId !== null) this.selectArtifact(this.hoveredId)
      }
      return
    }

    const down = this.pointerDown
    this.pointerDown = null
    const moved = down ? Math.hypot(event.clientX - down.x, event.clientY - down.y) : 0
    const elapsed = down ? performance.now() - down.time : 0
    // 拖动视角/物体超过阈值不算点击
    if (moved > 6 || elapsed > 450) return

    if (this.heldId !== null) {
      // 手持状态下单击左键 = 放下
      this.putDown()
      return
    }

    const hit = this.pickAtPointer()
    if (hit) {
      this.selectArtifact(hit.id)
    } else if (this.selectedId !== null) {
      this.selectArtifact(null)
    } else {
      // 空白处单击且当前没有选中：进入鼠标锁定漫游
      this.player.lock()
    }
    this.renderer.domElement.focus({ preventScroll: true })
  }

  private onWheel = (event: WheelEvent): void => {
    if (this.heldId === null) return
    event.preventDefault()
    this.holdDistance = THREE.MathUtils.clamp(this.holdDistance + event.deltaY * 0.0016, 0.75, 3.6)
  }

  private isTypingTarget(target: EventTarget | null): boolean {
    const el = target as HTMLElement | null
    if (!el || !el.tagName) return false
    const tag = el.tagName.toLowerCase()
    return tag === 'input' || tag === 'textarea' || tag === 'select' || el.isContentEditable
  }

  private onKeyDown = (event: KeyboardEvent): void => {
    if (this.disposed || this.isTypingTarget(event.target)) return
    switch (event.code) {
      case 'KeyF':
        if (event.repeat) return
        event.preventDefault()
        if (this.heldId === null) {
          if (this.pickUp()) this.holdByKey = true
        }
        break
      case 'KeyB':
        if (event.repeat) return
        event.preventDefault()
        this.fractureSelected()
        break
      case 'KeyR':
        if (event.repeat) return
        event.preventDefault()
        this.resetSelected()
        break
      case 'KeyM':
        if (event.repeat) return
        event.preventDefault()
        this.toggleMute()
        break
      case 'Escape':
        if (this.heldId !== null) this.putDown()
        break
      default:
        break
    }
  }

  private onKeyUp = (event: KeyboardEvent): void => {
    if (event.code === 'KeyF' && this.holdByKey && this.heldId !== null) {
      this.holdByKey = false
      this.putDown()
    }
  }

  private resize = (): void => {
    if (this.disposed || this.renderer.xr.isPresenting) return
    const width = Math.max(this.container.clientWidth, 1)
    const height = Math.max(this.container.clientHeight, 1)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
    // 窗口尺寸变化会改变像素预算 → 重算基准像素比（同时保留动态分辨率缩放）
    this.updateBasePixelRatio()
    this.applyPixelRatio()
    this.renderer.setSize(width, height, false)
  }

  // ======================================================================
  // 场景数据加载
  // ======================================================================
  async load(sceneData: SceneData): Promise<void> {
    this.callbacks.onLoadProgress?.(0.02, '正在下载展厅模型…')

    // 1. 任务清单：展厅（权重高）+ 每件文物 + 预切碎片（可选）
    const tasks: LoadTask[] = [{ url: sceneData.hall.model_url, weight: 8 }]
    const artifactTasks: Array<{ info: ArtifactInfo; index: number }> = []
    const fragmentTasks: Array<{ url: string; index: number }> = []
    for (const info of sceneData.artifacts) {
      artifactTasks.push({ info, index: tasks.length })
      tasks.push({ url: info.model_url, weight: 2 })
    }
    for (const info of sceneData.artifacts) {
      const url = info.fragment_model_url
      if (url && !this.fragmentTemplates.has(url) && !fragmentTasks.some((t) => t.url === url)) {
        fragmentTasks.push({ url, index: tasks.length })
        tasks.push({ url, weight: 0.4 })
      }
    }

    const results = await this.loader.loadBatch(tasks, (ratio) => {
      const label = ratio < 0.8 ? '正在下载展厅与文物模型…' : '正在解析模型与构建碰撞体…'
      this.callbacks.onLoadProgress?.(Math.min(0.95, 0.02 + ratio * 0.93), label)
    })
    if (this.disposed) return

    // 2. 展厅模型 + 静态碰撞体
    const hallGltf = results[0]
    if (!hallGltf) throw new Error('展厅模型加载失败，请检查 hall.glb 是否存在')
    const hallRoot = new THREE.Group()
    hallRoot.name = 'hall'
    hallRoot.add(hallGltf.scene)
    hallGltf.scene.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.receiveShadow = true
      mesh.castShadow = false
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      for (const mat of mats) {
        if (mat && mat.transparent) mat.depthWrite = false
        if (mat && 'envMapIntensity' in mat) (mat as THREE.MeshStandardMaterial).envMapIntensity = 0.9
      }
    })
    this.scene.add(hallRoot)
    this.hallRoot = hallRoot

    try {
      this.collider = buildStaticCollider(hallRoot)
      this.player.attachCollider(this.collider)
      console.info(`[MuseumEngine] 碰撞体构建完成：${this.collider.triangleCount} 个三角形`)
    } catch (error) {
      console.warn('[MuseumEngine] 碰撞体构建失败，将禁用角色碰撞', error)
      this.collider = null
    }
    // 重建碎裂控制器，注入碰撞体（用于碎片落地）
    this.fracture.dispose()
    this.fracture = new FractureEffect(this.scene, this.collider)

    // 3. 文物模型
    for (const task of artifactTasks) {
      const gltf = results[task.index]
      if (!gltf) {
        this.callbacks.onToast?.(`文物「${task.info.name}」模型加载失败，已跳过`, 'error')
        continue
      }
      this.prepareArtifact(task.info, gltf.scene)
    }
    for (const task of fragmentTasks) {
      const gltf = results[task.index]
      this.fragmentTemplates.set(task.url, gltf ? gltf.scene : null)
    }

    // 4. 出生点 + 引导语音
    this.player.setSpawn(new THREE.Vector3().fromArray(sceneData.hall.spawn))
    this.audio.setGuide(sceneData.hall_guide?.url ?? null, sceneData.hall_guide?.duration_sec ?? 0)

    this.refreshPickables()
    this.callbacks.onLoadProgress?.(1, '加载完成')
    this.started = true
    this.callbacks.onReady?.()
    void this.checkXrSupport()
  }

  private prepareArtifact(info: ArtifactInfo, model: THREE.Object3D): void {
    const root = new THREE.Group()
    root.name = `artifact-${info.id}`
    root.add(model)
    root.position.fromArray(info.transform.position)
    root.rotation.set(
      info.transform.rotation[0] * DEG2RAD,
      info.transform.rotation[1] * DEG2RAD,
      info.transform.rotation[2] * DEG2RAD,
    )
    root.scale.setScalar(info.transform.scale || 1)
    this.artifactsRoot.add(root)
    root.updateMatrixWorld(true)

    const meshes: THREE.Mesh[] = []
    const materialBackup = new Map<THREE.Material, MaterialBackup>()
    model.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.castShadow = true
      mesh.receiveShadow = true
      mesh.userData.artifactId = info.id
      // 克隆材质：单件文物高亮不影响其它文物与模板
      const source = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      const cloned = source.map((mat) => {
        const copy = mat.clone()
        const std = copy as THREE.MeshStandardMaterial
        if ('emissive' in std && std.emissive) {
          materialBackup.set(copy, {
            emissive: std.emissive.clone(),
            emissiveIntensity: std.emissiveIntensity ?? 1,
            color: std.color ? std.color.clone() : new THREE.Color(0xffffff),
          })
        }
        return copy
      })
      mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0]
      meshes.push(mesh)
    })

    const restBox = new THREE.Box3().setFromObject(root)
    const sphere = restBox.getBoundingSphere(new THREE.Sphere())
    const runtime: ArtifactRuntime = {
      info,
      root,
      meshes,
      materialBackup,
      initialPosition: root.position.clone(),
      initialRotation: root.rotation.clone(),
      initialScale: root.scale.x,
      restBox,
      radius: Math.max(sphere.radius, 0.15),
      fractured: false,
      held: false,
      moved: false,
    }
    this.runtimes.set(info.id, runtime)
  }

  // ======================================================================
  // 高亮与拾取
  // ======================================================================
  private applyHighlight(rt: ArtifactRuntime, level: 'none' | 'hover' | 'select'): void {
    for (const [mat, base] of rt.materialBackup) {
      const std = mat as THREE.MeshStandardMaterial
      if (!std.emissive) continue
      if (level === 'none') {
        std.emissive.copy(base.emissive)
        std.emissiveIntensity = base.emissiveIntensity
      } else {
        // 在原有自发光基础上叠加冷青色高亮，保留晶体 / 金属本身的明暗层次
        const target = level === 'select' ? SELECT_EMISSIVE : HOVER_EMISSIVE
        std.emissive.copy(base.emissive).lerp(target, level === 'select' ? 0.5 : 0.3)
        std.emissiveIntensity =
          level === 'select'
            ? Math.max(base.emissiveIntensity, 0.6) * 1.15
            : Math.max(base.emissiveIntensity, 0.4) * 0.85
      }
    }
  }

  private refreshPickables(): void {
    const list: THREE.Mesh[] = []
    for (const rt of this.runtimes.values()) {
      if (rt.fractured || rt.held) continue
      if (!rt.info.interact.pickable) continue
      list.push(...rt.meshes)
    }
    this.activePickables = list
  }

  /** 从鼠标位置（或准星）拾取文物，返回命中的文物与交点 */
  private pickAtPointer():
    | { id: number; point: THREE.Vector3; distance: number }
    | null {
    if (this.activePickables.length === 0) return null
    const ndc = this.player.isLocked ? this._centerNdc : this.pointerNdc
    this.raycaster.setFromCamera(ndc, this.camera)
    this.raycaster.far = 12
    const hits = this.raycaster.intersectObjects(this.activePickables, false)
    for (const hit of hits) {
      const id = hit.object.userData.artifactId as number | undefined
      if (id === undefined) continue
      const rt = this.runtimes.get(id)
      if (!rt) continue
      if (hit.distance > (rt.info.interact.click_distance || 5)) continue
      return { id, point: hit.point.clone(), distance: hit.distance }
    }
    return null
  }

  private readonly _centerNdc = new THREE.Vector2(0, 0)

  // ======================================================================
  // 选中 / 取消选中
  // ======================================================================
  selectArtifact(id: number | null): void {
    if (id === this.selectedId) return
    const prev = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    if (prev) {
      // 若正在手持旧文物，先放下
      if (this.heldId === prev.info.id) this.putDown(true)
      this.applyHighlight(prev, prev.info.id === this.hoveredId ? 'hover' : 'none')
      if (this.audio.currentNarrationId === prev.info.id) this.audio.stopNarration(true)
    }

    this.selectedId = id
    const rt = id !== null ? this.runtimes.get(id) : undefined
    if (rt) {
      if (!rt.fractured) this.applyHighlight(rt, 'select')
      this.callbacks.onSelectChange?.(rt.info)
      // 点击文物后立即播放讲解语音（若配置且启用）
      if (rt.info.audio) {
        void this.audio.playNarration(rt.info.id, rt.info.audio.url, rt.info.audio.duration_sec)
      }
    } else {
      this.callbacks.onSelectChange?.(null)
    }
  }

  // ======================================================================
  // 拾取 / 拖拽 / 放下
  // ======================================================================
  /** 拾取当前选中的文物（F 键按下或 HUD 按钮）。成功返回 true */
  pickUp(): boolean {
    if (this.heldId !== null) return false
    const rt = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    if (!rt) {
      this.callbacks.onToast?.('先用准星或鼠标点击选中一件文物，再按 F 拾取', 'warn')
      return false
    }
    if (rt.fractured) {
      this.callbacks.onToast?.('文物已碎裂，请先点击“重置”恢复完整模型', 'warn')
      return false
    }
    if (!rt.info.interact.pickable) {
      this.callbacks.onToast?.('这件文物被固定在展台上，无法拾取', 'warn')
      return false
    }
    if (this.dropAnim) this.finishDrop()

    // 释放鼠标锁定，改为自由鼠标拖拽
    this.player.unlock()
    rt.held = true
    rt.moved = true
    if (rt.info.id === this.hoveredId) {
      this.hoveredId = null
      this.callbacks.onHoverChange?.(null)
    }
    this.heldId = rt.info.id
    this.holdDistance = THREE.MathUtils.clamp(rt.radius * 2.4, 0.9, 2.8)
    if (!this.pointerInside) {
      // 指针离开画布时以屏幕中心为起点
      this.pointerNdc.set(0, 0)
    }
    this.refreshPickables()
    this.callbacks.onHoldChange?.(rt.info.id)
    this.callbacks.onToast?.(`已拾取「${rt.info.name}」：移动鼠标拖动，滚轮调节距离，松开 F 或点击左键放下`, 'info')
    return true
  }

  /** 放下当前手持的文物（松开 F / 再次点击按钮 / 左键单击） */
  putDown(silent = false): void {
    if (this.heldId === null) return
    const rt = this.runtimes.get(this.heldId)
    if (!rt) return
    rt.held = false
    this.heldId = null
    this.holdByKey = false
    this.callbacks.onHoldChange?.(null)

    const origin = rt.root.position.clone()
    // 从物体上方往下找落点（展台面 / 地面）
    const probe = this.tmpVecA.set(origin.x, Math.max(origin.y, 0) + 1.0, origin.z)
    const ground = this.collider?.raycastDown(probe, 60) ?? null
    const insideBounds =
      origin.x > -15 && origin.x < 15 && origin.z > -18 && origin.z < 16 && origin.y > 0.05 && origin.y < 12

    let target: THREE.Vector3 | null = null
    if (ground && insideBounds && ground.y > -0.5) {
      const bottomOffset = rt.initialPosition.y - rt.restBox.min.y
      target = new THREE.Vector3(origin.x, ground.y + bottomOffset, origin.z)
    }

    if (target) {
      this.dropAnim = { rt, target, vy: 0 }
    } else {
      // 找不到有效落点：平滑放回原位
      this.dropAnim = { rt, target: rt.initialPosition.clone(), vy: 0 }
      if (!silent) this.callbacks.onToast?.('此处无法放置，文物已放回原位', 'warn')
    }
    this.refreshPickables()
  }

  private finishDrop(): void {
    const anim = this.dropAnim
    if (!anim) return
    anim.rt.root.position.copy(anim.target)
    anim.rt.root.rotation.x = 0
    anim.rt.root.rotation.z = 0
    anim.vy = 0
    this.dropAnim = null
  }

  // ======================================================================
  // 碎裂 / 重置
  // ======================================================================
  fractureSelected(): boolean {
    if (this.heldId !== null) this.putDown()
    const rt = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    if (!rt) {
      this.callbacks.onToast?.('请先选中一件要破坏的文物', 'warn')
      return false
    }
    if (rt.fractured) {
      this.callbacks.onToast?.('文物已经碎裂，点击“重置”可恢复原样', 'info')
      return false
    }
    if (!rt.info.interact.fracturable) {
      this.callbacks.onToast?.('这件文物受到力场保护，无法破坏', 'warn')
      return false
    }
    if (this.dropAnim) this.finishDrop()

    const impact = new THREE.Vector3().setFromMatrixPosition(rt.root.matrixWorld)
    const templateUrl = rt.info.fragment_model_url
    const template = templateUrl ? this.fragmentTemplates.get(templateUrl) ?? null : null

    const ok = this.fracture.shatter(rt, { impact, fragmentTemplate: template })
    if (!ok) {
      this.callbacks.onToast?.('碎裂效果初始化失败，请重试', 'error')
      return false
    }
    rt.fractured = true
    rt.root.visible = false
    if (rt.info.id === this.hoveredId) {
      this.hoveredId = null
      this.callbacks.onHoverChange?.(null)
    }
    this.refreshPickables()
    this.callbacks.onFractureChange?.(rt.info.id, true)
    this.callbacks.onToast?.(`「${rt.info.name}」已碎裂！碎片散落一地，点击“重置”可恢复原样`, 'success')
    return true
  }

  /** 重置：选中文物 → 只重置它；未选中 → 重置所有被破坏/移动的文物 */
  resetSelected(): void {
    if (this.heldId !== null) this.putDown(true)
    if (this.dropAnim) this.finishDrop()

    const targets: ArtifactRuntime[] = []
    if (this.selectedId !== null) {
      const rt = this.runtimes.get(this.selectedId)
      if (rt) targets.push(rt)
    } else {
      for (const rt of this.runtimes.values()) {
        if (rt.fractured || rt.moved) targets.push(rt)
      }
    }
    if (targets.length === 0) {
      this.callbacks.onToast?.('没有需要重置的文物', 'info')
      return
    }
    for (const rt of targets) {
      const wasFractured = rt.fractured
      rt.moved = false
      rt.root.position.copy(rt.initialPosition)
      rt.root.rotation.copy(rt.initialRotation)
      rt.held = false
      if (wasFractured) {
        this.fracture.restore(rt.info.id)
        rt.fractured = false
        rt.root.visible = true
        // 重新出现的弹性放大动画（从 0.05 倍弹回原尺寸）
        rt.root.scale.setScalar(rt.initialScale * 0.05)
        this.respawnAnims.push({ rt, elapsed: 0 })
        this.callbacks.onFractureChange?.(rt.info.id, false)
      } else {
        rt.root.scale.setScalar(rt.initialScale)
      }
    }
    // 重新计算高亮（重置后选中文物恢复选中光效）
    if (this.selectedId !== null) {
      const rt = this.runtimes.get(this.selectedId)
      if (rt) this.applyHighlight(rt, 'select')
    }
    this.refreshPickables()
    const names = targets.map((t) => `「${t.info.name}」`).join('、')
    this.callbacks.onToast?.(`已重置 ${names}`, 'success')
  }

  // ======================================================================
  // 语音接口（供 HUD 调用）
  // ======================================================================
  get audioManager(): AudioManager {
    return this.audio
  }

  /** 场景加载完成后立即尝试自动播放引导语音（浏览器允许自动播放时直接生效） */
  async autoStartGuide(): Promise<boolean> {
    return this.audio.playGuide(true)
  }

  /** 进入展厅（必须在用户点击手势中调用）：发起播放引导语音并锁定鼠标 */
  async enter(): Promise<void> {
    // 先同步发起指针锁定（依赖用户手势），再等待音频 Promise
    const playPromise = this.audio.playGuide(true)
    this.player.lock()
    this.renderer.domElement.focus({ preventScroll: true })
    await playPromise
  }

  /** HUD“拾取/放下”按钮：切换手持状态 */
  togglePickup(): void {
    if (this.heldId !== null) this.putDown()
    else {
      this.holdByKey = false
      this.pickUp()
    }
  }

  async toggleGuide(): Promise<void> {
    const playingNarration = this.audio.narrationState().playing || this.audio.currentNarrationId !== null
    if (playingNarration) {
      // 讲解进行中：切断讲解并从头播放引导
      this.audio.stopNarration(false)
      await this.audio.playGuide(true)
      return
    }
    const wasPlaying = this.audio.guideState().playing
    if (wasPlaying) this.audio.pauseGuide()
    else await this.audio.playGuide(false)
  }

  async replayGuide(): Promise<void> {
    this.audio.stopNarration(false)
    const ok = await this.audio.playGuide(true)
    if (ok) this.callbacks.onToast?.('正在从头播放展厅引导语音', 'info')
  }

  async toggleNarration(): Promise<void> {
    if (this.selectedId === null) return
    const rt = this.runtimes.get(this.selectedId)
    if (!rt?.info.audio) return
    if (this.audio.currentNarrationId === rt.info.id) {
      await this.audio.toggleNarration()
    } else {
      const ok = await this.audio.playNarration(rt.info.id, rt.info.audio.url, rt.info.audio.duration_sec)
      if (!ok) this.callbacks.onToast?.('讲解语音播放失败', 'error')
    }
  }

  toggleMute(): void {
    const muted = this.audio.toggleMute()
    this.callbacks.onToast?.(muted ? '已静音' : '已恢复声音', 'info')
  }

  // ======================================================================
  // WebXR
  // ======================================================================
  private emitXr(): void {
    const state: XrState = { supported: this.xrSupported, presenting: this.renderer.xr.isPresenting }
    this.callbacks.onXrChange?.(state)
  }

  async checkXrSupport(): Promise<void> {
    let supported = false
    try {
      const xr = (navigator as Navigator & { xr?: XRSystem }).xr
      if (xr && typeof xr.isSessionSupported === 'function' && window.isSecureContext) {
        supported = await xr.isSessionSupported('immersive-vr')
      }
    } catch {
      supported = false
    }
    this.xrSupported = supported
    this.emitXr()
  }

  async toggleXr(): Promise<void> {
    if (this.renderer.xr.isPresenting) {
      const session = this.renderer.xr.getSession()
      await session?.end().catch(() => undefined)
      return
    }
    const xr = (navigator as Navigator & { xr?: XRSystem }).xr
    if (!xr || !this.xrSupported) {
      this.callbacks.onToast?.('当前浏览器或设备不支持 WebXR，请使用支持 WebXR 的浏览器与头显（需 HTTPS 或 localhost）', 'warn')
      return
    }
    try {
      const session = await xr.requestSession('immersive-vr', {
        optionalFeatures: ['local-floor', 'bounded-floor', 'hand-tracking'],
      })
      this.xrSession = session
      this.player.unlock()
      this.renderer.xr.setReferenceSpaceType('local-floor')
      await this.renderer.xr.setSession(session)
      // 进入 VR 时让玩家面向展厅中央
      this.player.resetView()
      session.addEventListener('end', () => {
        this.xrSession = null
        this.player.resetView()
        this.resize()
        this.emitXr()
        this.callbacks.onToast?.('已退出 VR 模式', 'info')
      })
      this.emitXr()
      this.callbacks.onToast?.('已进入 VR：扳机键选中文物，摇杆移动', 'success')
    } catch (error) {
      console.warn('[MuseumEngine] 启动 WebXR 会话失败', error)
      this.callbacks.onToast?.('无法启动 VR 会话：' + ((error as Error)?.message || '设备未连接'), 'error')
    }
  }

  private handleXrSelect(controller: THREE.Group): void {
    if (!this.started) return
    controller.updateMatrixWorld(true)
    this.tmpMatrix.identity().extractRotation(controller.matrixWorld)
    this.xrRaycaster.ray.origin.setFromMatrixPosition(controller.matrixWorld)
    this.xrRaycaster.ray.direction.set(0, 0, -1).applyMatrix4(this.tmpMatrix).normalize()
    this.xrRaycaster.far = 8
    const targets = this.activePickables
    if (targets.length === 0) return
    const hits = this.xrRaycaster.intersectObjects(targets, false)
    for (const hit of hits) {
      const id = hit.object.userData.artifactId as number | undefined
      if (id === undefined) continue
      const rt = this.runtimes.get(id)
      if (!rt || hit.distance > (rt.info.interact.click_distance || 5)) continue
      this.selectArtifact(id)
      return
    }
  }

  // ======================================================================
  // 每帧更新
  // ======================================================================
  private tick = (): void => {
    if (this.disposed) return
    const rawDt = this.clock.getDelta()
    const dt = Math.min(rawDt, 0.05)

    this.player.update(dt, this.xrSession)
    this.updateInteraction(dt)
    this.fracture.update(dt)
    this.updateAdaptiveQuality(rawDt)

    // 中央展台呼吸光效
    if (this.flashLight) {
      this.ambientTime += dt
      this.flashLight.intensity = 24 + Math.sin(this.ambientTime * 1.4) * 6
    }

    this.renderer.render(this.scene, this.camera)
  }

  private updateInteraction(dt: number): void {
    // ---------- 1. 放下 / 复位动画 ----------
    if (this.dropAnim) {
      const { rt, target } = this.dropAnim
      const pos = rt.root.position
      const horizK = 1 - Math.exp(-14 * dt)
      pos.x += (target.x - pos.x) * horizK
      pos.z += (target.z - pos.z) * horizK
      if (pos.y > target.y + 0.001) {
        this.dropAnim.vy -= 22 * dt
        pos.y = Math.max(target.y, pos.y + this.dropAnim.vy * dt)
      } else {
        pos.y = target.y
      }
      rt.root.rotation.x += (0 - rt.root.rotation.x) * (1 - Math.exp(-10 * dt))
      rt.root.rotation.z += (0 - rt.root.rotation.z) * (1 - Math.exp(-10 * dt))
      if (Math.abs(pos.y - target.y) < 0.002 && Math.abs(pos.x - target.x) < 0.01 && Math.abs(pos.z - target.z) < 0.01) {
        this.finishDrop()
      }
    }
    for (let i = this.respawnAnims.length - 1; i >= 0; i--) {
      const anim = this.respawnAnims[i]
      anim.elapsed += dt
      const t = Math.min(1, anim.elapsed / 0.5)
      // easeOutBack：从 0.05 倍弹到 1 倍
      const c1 = 1.70158
      const c3 = c1 + 1
      const eased = 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2)
      anim.rt.root.scale.setScalar(anim.rt.initialScale * (0.05 + 0.95 * eased))
      if (t >= 1) {
        anim.rt.root.scale.setScalar(anim.rt.initialScale)
        this.respawnAnims.splice(i, 1)
      }
    }

    // ---------- 2. 手持拖拽 ----------
    if (this.heldId !== null) {
      const rt = this.runtimes.get(this.heldId)
      if (!rt) {
        this.heldId = null
      } else {
        // 指针未锁定：用鼠标位置发射射线；若指针不在画布内则用屏幕中心
        const ndc = this.pointerInside ? this.pointerNdc : this._centerNdc
        this.raycaster.setFromCamera(ndc, this.camera)
        this.raycaster.far = 30
        this.raycaster.ray.at(this.holdDistance, this.heldTarget)
        this.heldTarget.x = THREE.MathUtils.clamp(this.heldTarget.x, HOLD_BOUNDS.minX, HOLD_BOUNDS.maxX)
        this.heldTarget.y = THREE.MathUtils.clamp(this.heldTarget.y, HOLD_BOUNDS.minY, HOLD_BOUNDS.maxY)
        this.heldTarget.z = THREE.MathUtils.clamp(this.heldTarget.z, HOLD_BOUNDS.minZ, HOLD_BOUNDS.maxZ)
        rt.root.position.lerp(this.heldTarget, 1 - Math.exp(-16 * dt))
        rt.root.rotation.y += dt * 0.6
        // 手持时目标位置也要随相机移动实时跟随
        rt.root.updateMatrixWorld(true)
        return
      }
    }

    // ---------- 3. 悬停检测 ----------
    let nextHover: number | null = null
    if (this.started && (this.pointerInside || this.player.isLocked)) {
      const hit = this.pickAtPointer()
      nextHover = hit ? hit.id : null
    }
    if (nextHover !== this.hoveredId) {
      const prev = this.hoveredId !== null ? this.runtimes.get(this.hoveredId) : undefined
      if (prev && !prev.fractured) {
        this.applyHighlight(prev, prev.info.id === this.selectedId ? 'select' : 'none')
      }
      this.hoveredId = nextHover
      const next = nextHover !== null ? this.runtimes.get(nextHover) : undefined
      if (next && !next.fractured) {
        this.applyHighlight(next, next.info.id === this.selectedId ? 'select' : 'hover')
      }
      this.callbacks.onHoverChange?.(nextHover)
    }
  }

  // ======================================================================
  // 清理
  // ======================================================================
  dispose(): void {
    if (this.disposed) return
    this.disposed = true
    this.renderer.setAnimationLoop(null)
    if (import.meta.env.DEV) {
      const holder = window as unknown as { __museumEngine?: MuseumEngine }
      if (holder.__museumEngine === this) delete holder.__museumEngine
    }

    const canvas = this.renderer.domElement
    canvas.removeEventListener('pointerdown', this.onPointerDown)
    canvas.removeEventListener('pointermove', this.onPointerMove)
    canvas.removeEventListener('pointerleave', this.onPointerLeave)
    canvas.removeEventListener('pointerup', this.onPointerUp)
    canvas.removeEventListener('wheel', this.onWheel)
    canvas.removeEventListener('contextmenu', this.onContextMenu)
    window.removeEventListener('keydown', this.onKeyDown)
    window.removeEventListener('keyup', this.onKeyUp)
    window.removeEventListener('resize', this.resize)
    this.resizeObserver?.disconnect()

    const session = this.renderer.xr.getSession()
    if (session) void session.end().catch(() => undefined)

    this.fracture.dispose()
    this.audio.dispose()
    this.player.dispose()
    this.collider?.dispose()

    // 释放场景中的几何体 / 材质 / 贴图
    this.scene.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (mesh.geometry) mesh.geometry.dispose()
      const material = (mesh as unknown as { material?: THREE.Material | THREE.Material[] }).material
      const mats = Array.isArray(material) ? material : material ? [material] : []
      for (const mat of mats) {
        for (const value of Object.values(mat)) {
          if (value && (value as THREE.Texture).isTexture) (value as THREE.Texture).dispose()
        }
        mat.dispose()
      }
    })
    this.envRT?.dispose()
    this.renderer.dispose()
    canvas.remove()
    this.callbacks.onSelectChange?.(null)
  }
}
