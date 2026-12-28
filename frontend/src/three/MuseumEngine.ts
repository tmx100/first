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
import { buildExplodePlan } from './ExplodePlan'
import { FractureEffect } from './FractureEffect'
import { OceanEnvironment } from './OceanEnvironment'
import { PlayerController } from './PlayerController'
import type { ArtifactRuntime, EngineCallbacks, MaterialBackup, PerfInfo, XrState } from './types'

const DEG2RAD = Math.PI / 180
/** 文物交互高亮：不再给本体染蓝，改为暖金色边缘泛光（hover / select / held 三档，held 略强并缓慢呼吸） */
const RIM_GLOW_COLOR = new THREE.Color(0xffc470)
const RIM_GLOW_OPACITY = { hover: 0.22, select: 0.36, held: 0.50 } as const
const RIM_GLOW_VERT = /* glsl */ `
  uniform float uThickness;
  varying vec3 vGlowNormal;
  varying vec3 vGlowView;
  void main() {
    vec3 displaced = position + normal * uThickness;
    vec4 mvPosition = modelViewMatrix * vec4(displaced, 1.0);
    vGlowNormal = normalize(normalMatrix * normal);
    vGlowView = normalize(-mvPosition.xyz);
    gl_Position = projectionMatrix * mvPosition;
  }
`
const RIM_GLOW_FRAG = /* glsl */ `
  uniform vec3 uColor;
  uniform float uOpacity;
  varying vec3 vGlowNormal;
  varying vec3 vGlowView;
  void main() {
    float rim = 1.0 - abs(dot(normalize(vGlowNormal), normalize(vGlowView)));
    float edge = pow(clamp(rim, 0.0, 1.0), 2.4);
    gl_FragColor = vec4(uColor, uOpacity * (0.16 + 0.84 * edge));
  }
`

function createRimGlowMaterial(thickness: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: RIM_GLOW_COLOR.clone() },
      uOpacity: { value: 0 },
      uThickness: { value: thickness },
    },
    vertexShader: RIM_GLOW_VERT,
    fragmentShader: RIM_GLOW_FRAG,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.BackSide,
  })
}

/** 手持文物时可移动的粗略空间范围（展厅室内） */
const HOLD_BOUNDS = { minX: -10.5, maxX: 10.5, minZ: -13, maxZ: 11, minY: 0.3, maxY: 6.5 }
/** 拾取射线最远距离（覆盖大型文物的 click_distance 上限 15 m 及少量余量；实际命中仍按各文物 click_distance 过滤） */
const PICK_RAY_FAR = 24

/** 墙面灯光开关：hall.glb 中以独立材质网格导出，按材质名定位按键与指示灯 */
const SWITCH_BUTTON_MATERIAL = 'MAT_Hall_SwitchButton'
const SWITCH_EMISSIVE_OFF = new THREE.Color(0x5a3414)
const SWITCH_EMISSIVE_ON = new THREE.Color(0xffae45)
/** 六个浮雕墙扇区的中心角（Blender 极角 θ，度），与 assets/tmp/hall_layout.json 一致 */
const WALL_SPOT_CENTERS_DEG = [320.4, 25.2, 90.0, 154.8, 219.6, 270.0] as const
/** 常规照明基准（暖金博物馆光） */
const NORMAL_LIGHT = { hemi: 1.1, key: 1.15, fill: 0.5, center: 44, pool: 15, env: 0.55, exposure: 1.12 } as const
/** 展陈模式：关闭基础漫射照明，只保留掠射浮雕墙与文物重点的暖色射灯 */
const EXHIBIT_LIGHT = {
  hemi: 0.12,
  key: 0,
  fill: 0,
  center: 2.2,
  pool: 0,
  env: 0.14,
  exposure: 1.06,
  wallSpot: 120,
  artifactSpot: 85,
} as const

/** 极坐标（Blender θ 度）→ three.js 坐标（x = r·cosθ，z = -r·sinθ） */
function hallPoint(radius: number, thetaDeg: number, y: number, out: THREE.Vector3): THREE.Vector3 {
  const a = thetaDeg * DEG2RAD
  return out.set(radius * Math.cos(a), y, -radius * Math.sin(a))
}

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
  /** 海底展厅环境：透明穹顶、外部海水、鱼群与厅心潮池 */
  private ocean: OceanEnvironment | null = null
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
  /** 海底环境动画累计时间（真实时间，低帧率下鱼群 / 水波速度保持一致） */
  private oceanTime = 0

  // ---- 灯光模式（墙面开关：常规照明 ↔ 仅展陈射灯） ----
  private hallHemi: THREE.HemisphereLight | null = null
  private hallKey: THREE.DirectionalLight | null = null
  private hallFill: THREE.DirectionalLight | null = null
  private readonly hallPools: THREE.PointLight[] = []
  /** 掠射六面浮雕墙的展陈射灯（常规模式强度为 0） */
  private readonly wallWashSpots: THREE.SpotLight[] = []
  /** 每件在展文物的重点射灯 */
  private readonly artifactSpots = new Map<number, THREE.SpotLight>()
  private readonly switchButtonMaterials: THREE.MeshStandardMaterial[] = []
  private readonly switchMeshes: THREE.Mesh[] = []
  private switchHovered = false
  private exhibitionLighting = false
  /** 0 = 常规照明，1 = 展陈射灯，切换时平滑过渡 */
  private lightingMix = 0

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
    this.renderer.toneMappingExposure = 1.12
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
      spawn: new THREE.Vector3(0, 0, 9.3),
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
    // 暖调博物馆氛围：背景 / 远雾取深暖棕（室内封闭空间，仅作缝隙兜底）
    this.scene.background = new THREE.Color(0x0f0a06)
    this.scene.fog = new THREE.FogExp2(0x150e08, 0.0055)

    // 环境贴图：让黄铜、青铜与光面展台有柔和反射（中性环境光，强度压低避免整体发灰）
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.envRT = pmrem.fromScene(new RoomEnvironment(), 0.04)
    this.scene.environment = this.envRT.texture
    this.scene.environmentIntensity = 0.55
    pmrem.dispose()

    this.artifactsRoot.name = 'artifacts-root'
    this.scene.add(this.artifactsRoot)
    // 海底展厅：穹顶外海水天球 / 水面焦散 / 光柱 / 鱼群 / 厅心潮池（穹顶玻璃化在展厅模型载入后完成）
    this.ocean = new OceanEnvironment(this.scene, { lowTier: this.lowTier })
  }

  private setupLights(): void {
    // 半球环境光：上方暖白（天光 + 筒灯漫射），下方暖棕（胡桃木地板反光）
    const hemi = new THREE.HemisphereLight(0xfff4e8, 0x6b4a30, NORMAL_LIGHT.hemi)
    this.scene.add(hemi)
    this.hallHemi = hemi

    // 主光：暖白高位斜射，负责文物与展台的主要阴影
    const key = new THREE.DirectionalLight(0xfff1dc, NORMAL_LIGHT.key)
    key.position.set(5.5, 13.5, 6.5)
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
    this.hallKey = key

    // 补光：从后方高位柔和回照，模拟穹顶与檐口漫反射，避免背光面死黑
    const fill = new THREE.DirectionalLight(0xffe0bc, NORMAL_LIGHT.fill)
    fill.position.set(-8, 9, -11)
    this.scene.add(fill)
    this.hallFill = fill

    // 厅心恒照（缓慢呼吸，不闪烁）：高位暖白点光，柔和提亮整个环形展厅（略偏向后墙）
    const centerLight = new THREE.PointLight(0xffe8c8, NORMAL_LIGHT.center, 30, 2)
    centerLight.position.set(0, 5.8, -1.6)
    this.scene.add(centerLight)
    this.flashLight = centerLight

    // 展区暖光池：覆盖五座篇章展区与入口洗墙，让两侧浮雕墙都落在暖光里
    // （低配仅保留厅心灯，控制实时光源数量；展陈射灯模式仍可用）
    if (!this.lowTier) {
      for (const [x, z] of [
        [-7.4, -3.8], [7.4, -3.8], [-7.4, 3.8], [7.4, 3.8], [0, 7.6],
      ]) {
        const pool = new THREE.PointLight(0xffd2a0, NORMAL_LIGHT.pool, 20, 2)
        pool.position.set(x, 4.6, z)
        this.scene.add(pool)
        this.hallPools.push(pool)
      }
    }

    this.setupExhibitionLights()
  }

  /**
   * 展陈射灯组：仅用于「按下墙面开关」后的展陈氛围模式。
   *  · 六盏掠射射灯：从吊顶内侧斜向压向六面浮雕墙，左右交替偏移，凸显砂岩浮雕的凹凸层次；
   *  · 文物重点射灯：每件文物载入后单独创建（见 prepareArtifact），从厅内上方打向展台。
   * 常规照明下强度为 0，不形成额外视觉影响。
   */
  private setupExhibitionLights(): void {
    const pos = new THREE.Vector3()
    const tgt = new THREE.Vector3()
    WALL_SPOT_CENTERS_DEG.forEach((centerDeg, i) => {
      const rake = i % 2 === 0 ? 10.0 : -10.0
      hallPoint(11.35, centerDeg + rake, 5.62, pos)
      hallPoint(13.18, centerDeg, 2.45, tgt)
      const spot = new THREE.SpotLight(0xffd7a0, 0, 22, 0.95, 0.95, 2)
      spot.name = `wall-wash-${i}`
      spot.position.copy(pos)
      spot.target.position.copy(tgt)
      spot.castShadow = false
      this.scene.add(spot)
      this.scene.add(spot.target)
      this.wallWashSpots.push(spot)
    })
  }

  /** 收集 hall.glb 中的开关按键网格（独立材质），并记录其用于状态发光的材质 */
  private setupLightSwitch(hallRoot: THREE.Object3D): void {
    this.switchButtonMaterials.length = 0
    this.switchMeshes.length = 0
    hallRoot.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh) return
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      if (!mats.some((m) => m && m.name === SWITCH_BUTTON_MATERIAL)) return
      this.switchMeshes.push(mesh)
      for (const m of mats) {
        const std = m as THREE.MeshStandardMaterial
        if (std && std.isMeshStandardMaterial) {
          std.emissive.copy(SWITCH_EMISSIVE_OFF)
          std.emissiveIntensity = 0.32
          this.switchButtonMaterials.push(std)
        }
      }
      // 开关很小，不参与角色碰撞（避免贴墙时被 5cm 的按键卡住）
      mesh.userData.isLightSwitch = true
    })
    console.info(`[MuseumEngine] 展厅灯光开关：${this.switchMeshes.length} 个可交互网格`)
  }

  /** 切换展厅照明：true = 仅保留照射浮雕墙与文物的展陈射灯；false = 常规暖光照明 */
  setExhibitionLighting(enabled: boolean): void {
    if (this.exhibitionLighting === enabled) return
    this.exhibitionLighting = enabled
    this.callbacks.onLightingChange?.(enabled ? 'exhibition' : 'normal')
  }

  /** 按下墙面灯光开关（切换照明模式） */
  toggleExhibitionLighting(): void {
    this.setExhibitionLighting(!this.exhibitionLighting)
  }

  get lightingMode(): 'normal' | 'exhibition' {
    return this.exhibitionLighting ? 'exhibition' : 'normal'
  }

  /** 逐帧平滑过渡灯光混合比例，并把结果应用到所有灯与开关按键自发光 */
  private updateLighting(dt: number): void {
    const target = this.exhibitionLighting ? 1 : 0
    if (this.lightingMix !== target) {
      this.lightingMix += (target - this.lightingMix) * (1 - Math.exp(-5.5 * dt))
      if (Math.abs(target - this.lightingMix) < 0.0015) this.lightingMix = target
    }
    const m = this.lightingMix
    // 平滑曲线让切换起始更柔和
    const ease = m * m * (3 - 2 * m)
    if (this.hallHemi) this.hallHemi.intensity = THREE.MathUtils.lerp(NORMAL_LIGHT.hemi, EXHIBIT_LIGHT.hemi, ease)
    if (this.hallKey) this.hallKey.intensity = THREE.MathUtils.lerp(NORMAL_LIGHT.key, EXHIBIT_LIGHT.key, ease)
    if (this.hallFill) this.hallFill.intensity = THREE.MathUtils.lerp(NORMAL_LIGHT.fill, EXHIBIT_LIGHT.fill, ease)
    for (const pool of this.hallPools) {
      pool.intensity = THREE.MathUtils.lerp(NORMAL_LIGHT.pool, EXHIBIT_LIGHT.pool, ease)
    }
    // 展陈射灯只在需要时参与渲染（常规照明下隐藏，避免所有像素都额外计算 6 盏聚光灯）
    const spotsActive = m > 0.0005 || this.exhibitionLighting
    for (const spot of this.wallWashSpots) {
      spot.visible = spotsActive
      spot.intensity = EXHIBIT_LIGHT.wallSpot * ease
    }
    for (const spot of this.artifactSpots.values()) {
      spot.visible = spotsActive
      spot.intensity = EXHIBIT_LIGHT.artifactSpot * ease
    }
    this.scene.environmentIntensity = THREE.MathUtils.lerp(NORMAL_LIGHT.env, EXHIBIT_LIGHT.env, ease)
    this.renderer.toneMappingExposure = THREE.MathUtils.lerp(NORMAL_LIGHT.exposure, EXHIBIT_LIGHT.exposure, ease)

    // 开关按键与指示灯：常规状态暗琥珀微光，展陈模式亮起暖金光；悬停时再亮一点作为可点击反馈
    if (this.switchButtonMaterials.length > 0) {
      const hover = this.switchHovered && !this.player.isLocked ? 0.3 : 0
      for (const mat of this.switchButtonMaterials) {
        mat.emissive.lerpColors(SWITCH_EMISSIVE_OFF, SWITCH_EMISSIVE_ON, ease)
        mat.emissiveIntensity = THREE.MathUtils.lerp(0.32, 1.6, ease) + hover
      }
    }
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
    if (this.switchHovered) {
      this.switchHovered = false
      this.callbacks.onSwitchHoverChange?.(false)
      this.renderer.domElement.style.cursor = ''
    }
  }

  private onPointerUp = (event: PointerEvent): void => {
    if (event.button !== 0) return
    this.updatePointerNdc(event)
    // 指针锁定时：mousedown/mouseup 的坐标不再变化，直接用准星当前指向
    if (this.player.isLocked) {
      if (this.heldId === null) {
        if (this.hoveredId !== null) this.selectArtifact(this.hoveredId)
        else if (this.pickSwitchAtPointer(this._centerNdc)) this.toggleExhibitionLighting()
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
    } else if (this.pickSwitchAtPointer()) {
      // 点击墙面灯光开关：切换展陈射灯模式，不影响当前选中的文物
      this.toggleExhibitionLighting()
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
      case 'KeyE':
        if (event.repeat) return
        event.preventDefault()
        this.toggleExplodeSelected()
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
    this.setupLightSwitch(hallRoot)
    // 海底展厅改造：穹顶换玻璃材质，潮池池沿 / 挡板加入 hallRoot（随后一并构建静态碰撞体）
    this.ocean?.attachToHall(hallRoot)
    this.scene.add(hallRoot)
    this.hallRoot = hallRoot

    try {
      // 开关按键凸出墙面、玻璃穹顶高悬空中、不可见挡板以外的池体装饰，均不纳入角色碰撞
      this.collider = buildStaticCollider(
        hallRoot,
        (mesh) => !mesh.userData.isLightSwitch && !mesh.userData.skipCollider && !mesh.userData.noCollider,
      )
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
    model.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) meshes.push(obj as THREE.Mesh)
    })
    const materialBackup = new Map<THREE.Material, MaterialBackup>()
    const glowMaterials: THREE.ShaderMaterial[] = []
    // 先收集网格再挂边光罩，避免 traverse 过程中遍历到新加的子网格
    for (const mesh of meshes) {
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

      // 边光罩：沿法线外扩一圈的背面壳 + 菲涅尔衰减，只在轮廓边缘透出微弱暖光
      this.attachRimGlow(mesh, glowMaterials, 0)
    }

    const restBox = new THREE.Box3().setFromObject(root)
    const sphere = restBox.getBoundingSphere(new THREE.Sphere())
    const runtime: ArtifactRuntime = {
      info,
      root,
      model,
      meshes,
      materialBackup,
      glowMaterials,
      glowBaseOpacity: 0,
      initialPosition: root.position.clone(),
      initialRotation: root.rotation.clone(),
      initialScale: root.scale.x,
      restBox,
      radius: Math.max(sphere.radius, 0.15),
      fractured: false,
      held: false,
      moved: false,
      exploded: false,
      explodeT: 0,
      explodeTarget: 0,
      explodeParts: null,
      explodeBuilt: false,
    }
    this.runtimes.set(info.id, runtime)

    // 展陈模式文物重点射灯：从厅内斜上方打向文物（常规照明下强度为 0，随灯光混合系数渐亮）
    const center = restBox.getCenter(new THREE.Vector3())
    const inward = new THREE.Vector3(center.x, 0, center.z)
    if (inward.lengthSq() > 0.04) inward.normalize().multiplyScalar(-1)
    else inward.set(0, 0, -1)
    const spot = new THREE.SpotLight(0xffe2b4, 0, 10, 0.36, 0.72, 2)
    spot.name = `artifact-spot-${info.id}`
    spot.position.set(center.x + inward.x * 1.15, center.y + 3.1, center.z + inward.z * 1.15)
    spot.target.position.copy(center)
    spot.castShadow = false
    this.scene.add(spot)
    this.scene.add(spot.target)
    this.artifactSpots.set(info.id, spot)
  }

  /** 给网格挂一层沿法线外扩的边光壳（与网格共享几何体，随网格一起移动 / 旋转） */
  private attachRimGlow(mesh: THREE.Mesh, glowMaterials: THREE.ShaderMaterial[], opacity: number): void {
    const geom = mesh.geometry
    geom.computeBoundingSphere()
    const radius = geom.boundingSphere?.radius ?? 0.25
    const glowMat = createRimGlowMaterial(THREE.MathUtils.clamp(radius * 0.024, 0.0035, 0.016))
    glowMat.uniforms.uOpacity.value = opacity
    const glowMesh = new THREE.Mesh(geom, glowMat)
    glowMesh.name = `${mesh.name || 'mesh'}__rimGlow`
    glowMesh.castShadow = false
    glowMesh.receiveShadow = false
    glowMesh.frustumCulled = false
    glowMesh.renderOrder = 8
    glowMesh.raycast = () => {}
    glowMesh.userData.isRimGlow = true
    mesh.add(glowMesh)
    glowMaterials.push(glowMat)
  }

  /**
   * 连通部件拆分回调：把整体网格（单一材质）拆成若干子网格并接入文物运行时。
   * 子网格沿用同一克隆材质与同一 artifactId，各自挂边光壳、登记为可拾取；原网格及其边光壳退场。
   */
  private commitSplitMesh(rt: ArtifactRuntime, mesh: THREE.Mesh, pieces: THREE.BufferGeometry[]): THREE.Mesh[] | null {
    const parent = mesh.parent
    if (!parent || Array.isArray(mesh.material)) return null
    const material = mesh.material
    const created: THREE.Mesh[] = []
    for (let i = 0; i < pieces.length; i++) {
      const geometry = pieces[i]
      geometry.computeBoundingBox()
      geometry.computeBoundingSphere()
      const piece = new THREE.Mesh(geometry, material)
      piece.name = `${mesh.name || 'mesh'}#${i + 1}`
      piece.position.copy(mesh.position)
      piece.quaternion.copy(mesh.quaternion)
      piece.scale.copy(mesh.scale)
      piece.castShadow = mesh.castShadow
      piece.receiveShadow = mesh.receiveShadow
      piece.userData.artifactId = rt.info.id
      parent.add(piece)
      this.attachRimGlow(piece, rt.glowMaterials, rt.glowBaseOpacity)
      created.push(piece)
      rt.meshes.push(piece)
    }
    // 原网格退场：摘掉边光壳与材质登记，避免残留不可见拾取体与壳层
    for (const child of [...mesh.children]) {
      if (!(child.userData as { isRimGlow?: boolean }).isRimGlow) continue
      const gmat = (child as THREE.Mesh).material as THREE.ShaderMaterial
      mesh.remove(child)
      const gi = rt.glowMaterials.indexOf(gmat)
      if (gi >= 0) rt.glowMaterials.splice(gi, 1)
      gmat.dispose()
    }
    const mi = rt.meshes.indexOf(mesh)
    if (mi >= 0) rt.meshes.splice(mi, 1)
    parent.remove(mesh)
    mesh.geometry.dispose()
    this.refreshPickables()
    return created
  }

  /** 惰性构建分解方案；返回 null 表示该文物为单一整体、无法分解 */
  private ensureExplodePlan(rt: ArtifactRuntime): void {
    if (rt.explodeBuilt) return
    rt.explodeBuilt = true
    rt.explodeParts = buildExplodePlan(rt.model, (mesh, pieces) => this.commitSplitMesh(rt, mesh, pieces))
  }

  // ======================================================================
  // 高亮与拾取
  // ======================================================================
  /**
   * 高亮只作用于轮廓边缘泛光壳：不改文物本体的颜色 / 自发光，
   * 因此悬停、选中与手持时文物保持原有材质，只在周围隐隐透出一圈暖金光。
   */
  private applyHighlight(rt: ArtifactRuntime, level: 'none' | 'hover' | 'select'): void {
    const opacity =
      level === 'none'
        ? 0
        : level === 'hover'
          ? RIM_GLOW_OPACITY.hover
          : rt.held
            ? RIM_GLOW_OPACITY.held
            : RIM_GLOW_OPACITY.select
    rt.glowBaseOpacity = opacity
    for (const mat of rt.glowMaterials) {
      mat.uniforms.uOpacity.value = opacity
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
    this.raycaster.far = PICK_RAY_FAR
    const hits = this.raycaster.intersectObjects(this.activePickables, false)
    for (const hit of hits) {
      // 没入地面 / 潮池以下的部件不可见，也不应拦截点击
      if (hit.point.y < 0.02) continue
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

  /** 指针/准星是否指向墙面灯光开关（7.5 m 内可操作） */
  private pickSwitchAtPointer(ndc?: THREE.Vector2): boolean {
    if (this.switchMeshes.length === 0) return false
    const target = ndc ?? (this.player.isLocked ? this._centerNdc : this.pointerNdc)
    this.raycaster.setFromCamera(target, this.camera)
    this.raycaster.far = 7.5
    const hits = this.raycaster.intersectObjects(this.switchMeshes, false)
    return hits.length > 0
  }

  // ======================================================================
  // 选中 / 取消选中
  // ======================================================================
  selectArtifact(id: number | null): void {
    if (id === this.selectedId) return
    const prev = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    if (prev) {
      // 若正在手持旧文物，先放下
      if (this.heldId === prev.info.id) this.putDown(true)
      // 结构分解视图跟随选中对象：切换 / 取消选中时自动复原
      this.setExploded(prev, false)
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
  // 结构分解（通用：E 键 / 信息面板与 HUD 的「分解」按钮）
  // ======================================================================
  /**
   * 切换选中文物的结构分解状态（展开 ↔ 组合）。
   * 分解方案首次点击时惰性构建：多部件 GLB 直接用节点 extras.explode；单网格文物按连通部件拆分；其余按材质分层。
   */
  toggleExplodeSelected(): boolean {
    const rt = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    if (!rt) {
      this.callbacks.onToast?.('请先选中一件要分解的文物', 'warn')
      return false
    }
    if (rt.fractured) {
      this.callbacks.onToast?.('文物已碎裂，请先点击“重置”恢复完整模型', 'warn')
      return false
    }
    if (rt.info.interact.explodable === false) {
      this.callbacks.onToast?.('这件文物未开放结构分解', 'warn')
      return false
    }
    if (this.heldId === rt.info.id) {
      this.callbacks.onToast?.('手持状态下无法分解，请先按下 F 放下文物', 'warn')
      return false
    }
    this.ensureExplodePlan(rt)
    if (!rt.explodeParts || rt.explodeParts.length === 0) {
      this.callbacks.onToast?.(`「${rt.info.name}」为单一整体结构，未拆分出可分解部件`, 'info')
      return false
    }
    if (this.dropAnim) this.finishDrop()
    const next = !rt.exploded
    rt.exploded = next
    rt.explodeTarget = next ? 1 : 0
    this.callbacks.onExplodeChange?.(rt.info.id, next)
    this.callbacks.onToast?.(
      next
        ? `已展开「${rt.info.name}」结构分解（${rt.explodeParts.length} 个部件）：再次按 E 可组合复原`
        : `已将「${rt.info.name}」组合复原`,
      next ? 'success' : 'info',
    )
    return true
  }

  /** 当前选中文物是否处于分解态 */
  isSelectedExploded(): boolean {
    const rt = this.selectedId !== null ? this.runtimes.get(this.selectedId) : undefined
    return Boolean(rt?.exploded)
  }

  /** 设置分解状态（内部复原 / 重置用；instant=true 时立即到位不播放过渡动画） */
  private setExploded(rt: ArtifactRuntime, on: boolean, instant = false): void {
    if (on && (!rt.explodeParts || rt.explodeParts.length === 0)) return
    const changed = rt.exploded !== on
    rt.exploded = on
    rt.explodeTarget = on ? 1 : 0
    if (instant) {
      rt.explodeT = rt.explodeTarget
      this.applyExplodePose(rt)
    }
    if (changed) this.callbacks.onExplodeChange?.(rt.info.id, on)
  }

  /** 按当前进度把各部件摆到「初始位置 + 偏移 × 缓动曲线(进度)」 */
  private applyExplodePose(rt: ArtifactRuntime): void {
    const parts = rt.explodeParts
    if (!parts) return
    const t = rt.explodeT
    // easeInOutCubic：起步与收尾柔和，中段展开迅速
    const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2
    for (const part of parts) {
      part.obj.position.copy(part.base)
      if (e > 0) part.obj.position.addScaledVector(part.offset, e)
    }
    rt.root.updateMatrixWorld(true)
  }

  /** 逐帧推进所有文物的分解 / 组合过渡动画 */
  private updateExplode(dt: number): void {
    for (const rt of this.runtimes.values()) {
      if (!rt.explodeParts || rt.explodeT === rt.explodeTarget) continue
      rt.explodeT += (rt.explodeTarget - rt.explodeT) * (1 - Math.exp(-6.5 * dt))
      if (Math.abs(rt.explodeTarget - rt.explodeT) < 0.0015) rt.explodeT = rt.explodeTarget
      this.applyExplodePose(rt)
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
    if (!rt.info.interact.pickable || rt.info.interact.movable === false) {
      this.callbacks.onToast?.('这件文物固定在原位（展台 / 厅心潮池），无法拾取', 'warn')
      return false
    }
    if (this.dropAnim) this.finishDrop()
    // 手持前先收回分解态，避免拖拽散开的部件
    if (rt.exploded || rt.explodeT > 0) this.setExploded(rt, false, true)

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
    // 手持态：边缘泛光略增强并缓慢呼吸
    this.applyHighlight(rt, 'select')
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
    // 放下后回到选中/悬停档位（边光恢复较弱强度）
    if (!rt.fractured) {
      this.applyHighlight(rt, rt.info.id === this.selectedId ? 'select' : rt.info.id === this.hoveredId ? 'hover' : 'none')
    }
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
    // 碎裂前先收回分解态，碎片模板始终按完整组合外观切分
    if (rt.exploded || rt.explodeT !== 0) this.setExploded(rt, false, true)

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
        if (rt.fractured || rt.moved || rt.exploded || rt.explodeT !== 0) targets.push(rt)
      }
    }
    if (targets.length === 0) {
      this.callbacks.onToast?.('没有需要重置的文物', 'info')
      return
    }
    for (const rt of targets) {
      const wasFractured = rt.fractured
      // 结构分解一并复原（立即到位）
      if (rt.exploded || rt.explodeT !== 0) this.setExploded(rt, false, true)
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
    this.xrRaycaster.far = PICK_RAY_FAR
    const targets = this.activePickables
    if (targets.length > 0) {
      const hits = this.xrRaycaster.intersectObjects(targets, false)
      for (const hit of hits) {
        if (hit.point.y < 0.02) continue
        const id = hit.object.userData.artifactId as number | undefined
        if (id === undefined) continue
        const rt = this.runtimes.get(id)
        if (!rt || hit.distance > (rt.info.interact.click_distance || 5)) continue
        this.selectArtifact(id)
        return
      }
    }
    // 未命中文物时检测墙面灯光开关
    if (this.switchMeshes.length > 0) {
      this.xrRaycaster.far = 7.5
      const switchHits = this.xrRaycaster.intersectObjects(this.switchMeshes, false)
      if (switchHits.length > 0) this.toggleExhibitionLighting()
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
    // 结构分解过渡按真实经过时间推进（低帧率下也能在约 1 秒内展开 / 收拢）
    this.updateExplode(Math.min(rawDt, 0.25))
    this.updateInteraction(dt)
    this.fracture.update(dt)
    this.updateAdaptiveQuality(rawDt)
    // 灯光切换按真实经过时间推进（即使低帧率也能在约 1 秒内完成过渡）
    this.updateLighting(Math.min(rawDt, 0.25))

    // 玻璃穹顶外：海水天光、水面焦散、光柱与鱼群巡游
    this.oceanTime += Math.min(rawDt, 0.25)
    this.ocean?.update(this.oceanTime)
    // 厅心恒照的缓慢呼吸：博物馆灯光平缓的生命感；展陈模式下压暗并减弱呼吸幅度
    if (this.flashLight) {
      this.ambientTime += dt
      const m = this.lightingMix
      const base = THREE.MathUtils.lerp(NORMAL_LIGHT.center, EXHIBIT_LIGHT.center, m)
      const amp = THREE.MathUtils.lerp(3, 0.35, m)
      this.flashLight.intensity = base + Math.sin(this.ambientTime * 0.6) * amp
    }
    // 手持文物的边光缓慢呼吸（隐隐发光，不刺眼）
    if (this.heldId !== null) {
      const held = this.runtimes.get(this.heldId)
      if (held && held.glowBaseOpacity > 0) {
        const pulse = 0.86 + 0.14 * Math.sin(this.ambientTime * 2.2)
        const value = held.glowBaseOpacity * pulse
        for (const mat of held.glowMaterials) mat.uniforms.uOpacity.value = value
      }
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
    let nextSwitchHover = false
    if (this.started && (this.pointerInside || this.player.isLocked)) {
      const hit = this.pickAtPointer()
      nextHover = hit ? hit.id : null
      // 未指向文物时再检测墙面灯光开关（悬停变手型 / 准星提示）
      if (nextHover === null && this.heldId === null) {
        nextSwitchHover = this.pickSwitchAtPointer(this.player.isLocked ? this._centerNdc : this.pointerNdc)
      }
    }
    if (nextSwitchHover !== this.switchHovered) {
      this.switchHovered = nextSwitchHover
      this.callbacks.onSwitchHoverChange?.(nextSwitchHover)
    }
    if (!this.player.isLocked) {
      const cursor = nextSwitchHover ? 'pointer' : ''
      if (this.renderer.domElement.style.cursor !== cursor) this.renderer.domElement.style.cursor = cursor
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

    this.ocean?.dispose()
    this.ocean = null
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
