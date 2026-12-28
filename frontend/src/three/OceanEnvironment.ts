/**
 * OceanEnvironment —— 「海底展厅」环境：透明观景穹顶、外部海水、游动鱼群与厅心潮池。
 *
 * 设计要点：
 *   1. 穹顶玻璃化：把 hall.glb 中 HALL_05_DomeStars（原深空星图材质）替换为菲涅尔透明玻璃着色器，
 *      几何体（球冠 R=6.60 / 顶点 y=9.62）保持不变，仍参与碰撞（只挡角色，不参与拾取）。
 *   2. 玻璃之外的「海」：穹顶外是一颗内表面渐变的海水天球（顶部透亮、向下渐深），
 *      y=24 m 处悬一片带焦散光斑的水面；数道柔和光柱从水面斜插而下。均为无光照着色器，
 *      在展陈射灯模式下依旧可见，与室内暖光形成冷暖对照。
 *   3. 游鱼：全部用 InstancedMesh 绘制（低模纺锤形鱼身 + 背鳍 / 尾鳍，顶点色明暗 + 实例色），
 *      分 4 个鱼群在穹顶上方与外侧水域沿椭圆轨道巡游，逐帧只更新实例矩阵；流畅档自动减少鱼群数量。
 *   4. 厅心潮池：椭圆形黄铜 / 石质池沿 + 微微起伏的深青色水面（着色器波纹），
 *      与没入池中的宋代神舟相配；池沿纳入展厅碰撞体，另加一圈不可见的挡板防止角色走入池中。
 */
import * as THREE from 'three'

/** 穹顶几何（球冠底圆 R=6.60、檐口 y=6.62、顶点 y=9.62，与 build_hall_maritime.py 一致）在 hall.glb 中保留原网格，仅替换材质 */
/** 厅心潮池（椭圆，长轴沿 X 轴与神舟一致） */
export const POOL = { rx: 6.95, rz: 2.78, waterY: 0.06, curbW: 0.24, curbH: 0.12 } as const
/** 水面（穹顶外上方）高度 */
const SEA_SURFACE_Y = 24

const GLASS_MATERIAL_NAME = 'MAT_Hall_DomeStars'

// ---------------------------------------------------------------------------
// 着色器
// ---------------------------------------------------------------------------
const GLASS_VERT = /* glsl */ `
  varying vec3 vPosW;
  varying vec3 vNormalW;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vPosW = wp.xyz;
    vNormalW = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`
const GLASS_FRAG = /* glsl */ `
  uniform vec3 uColor;
  uniform vec3 uEdge;
  uniform float uOpacity;
  uniform float uTime;
  varying vec3 vPosW;
  varying vec3 vNormalW;
  void main() {
    vec3 N = normalize(vNormalW);
    vec3 V = normalize(cameraPosition - vPosW);
    float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
    float fresnel = pow(1.0 - ndv, 2.4);
    // 球冠分片肋线：沿经线方向细分，如拼接的观景玻璃
    float ang = atan(vPosW.z, vPosW.x);
    float merid = abs(fract(ang / (3.14159265 / 7.0)) - 0.5) * 2.0;
    float rib = smoothstep(0.93, 1.0, merid) * 0.10;
    // 缓慢流动的水光在玻璃上的反射
    float sheen = 0.5 + 0.5 * sin(vPosW.y * 3.2 + ang * 5.0 + uTime * 0.22);
    vec3 col = mix(uColor, uEdge, fresnel * 0.7) + vec3(0.10, 0.16, 0.17) * rib;
    float alpha = uOpacity * (0.22 + 0.95 * fresnel) + rib * 0.20 + 0.018 * sheen;
    gl_FragColor = vec4(col, clamp(alpha, 0.0, 0.85));
  }
`

const SEA_SKY_VERT = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`
const SEA_SKY_FRAG = /* glsl */ `
  uniform vec3 uDeep;
  uniform vec3 uMid;
  uniform vec3 uTop;
  uniform vec3 uGlow;
  uniform float uTime;
  varying vec3 vDir;
  void main() {
    vec3 d = normalize(vDir);
    float h = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 col = mix(uDeep, uMid, smoothstep(0.38, 0.56, h));
    col = mix(col, uTop, smoothstep(0.54, 0.86, h));
    // 顶部天光（斯涅尔窗）：朝上的方向越接近天顶越明亮
    float up = clamp(d.y, 0.0, 1.0);
    float window = pow(up, 6.0);
    // 水面波动在天光里投下的细碎亮纹
    float ripple = 0.5 + 0.5 * sin(d.x * 26.0 + uTime * 0.35) * sin(d.z * 22.0 - uTime * 0.28 + d.y * 8.0);
    col += uGlow * window * (0.55 + 0.45 * ripple);
    gl_FragColor = vec4(col, 1.0);
  }
`

const SEA_SURFACE_VERT = /* glsl */ `
  varying vec3 vPosW;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vPosW = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`
const SEA_SURFACE_FRAG = /* glsl */ `
  uniform vec3 uDeep;
  uniform vec3 uLight;
  uniform float uTime;
  varying vec3 vPosW;
  // 仰视水面：大尺度涌浪叠加成柔和明暗斑块（-1..1）
  float swell(vec2 p, float t) {
    float a = sin(p.x * 1.05 + sin(p.y * 0.62 + t * 0.22) * 1.35 + t * 0.25);
    float b = sin(p.y * 0.84 + sin(p.x * 0.53 - t * 0.19) * 1.5 - t * 0.2);
    float c = sin((p.x + p.y) * 0.47 + t * 0.33);
    return (a * 0.5 + b * 0.5 + c * 0.35) / 1.35;
  }
  void main() {
    vec2 p = vPosW.xz * 0.8;
    float s = swell(p, uTime);
    float caust = pow(clamp(0.5 + 0.5 * s, 0.0, 1.0), 2.0);
    // 亮斑边缘的细亮纹（斯涅尔窗下透下的粼粼波光）
    float glint = pow(clamp(1.0 - abs(s) * 2.3, 0.0, 1.0), 4.0);
    float radial = exp(-dot(p, p) / 620.0);
    vec3 col = mix(uDeep, uLight, clamp(0.20 + 0.44 * caust + 0.22 * radial, 0.0, 1.0));
    col += vec3(0.30, 0.46, 0.48) * glint * (0.28 + 0.25 * radial);
    gl_FragColor = vec4(col, 1.0);
  }
`

const SHAFT_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`
const SHAFT_FRAG = /* glsl */ `
  uniform vec3 uColor;
  uniform float uStrength;
  uniform float uTime;
  uniform float uPhase;
  varying vec2 vUv;
  void main() {
    // vUv.y = 1 在顶部（近水面），0 在底部
    float vertical = smoothstep(0.0, 0.55, vUv.y) * smoothstep(1.0, 0.86, vUv.y);
    float across = pow(sin(vUv.x * 3.14159265), 2.0);
    float flicker = 0.72 + 0.28 * sin(uTime * 0.5 + uPhase);
    float a = vertical * across * uStrength * flicker;
    gl_FragColor = vec4(uColor, a);
  }
`

const POOL_VERT = /* glsl */ `
  varying vec3 vPosW;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vPosW = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`
const POOL_FRAG = /* glsl */ `
  uniform vec3 uDeep;
  uniform vec3 uMid;
  uniform vec3 uGlint;
  uniform float uTime;
  varying vec3 vPosW;
  void main() {
    vec2 p = vPosW.xz;
    // 波光：多层正弦叠加，作为水面细纹扰动
    float w1 = sin(p.x * 1.9 + uTime * 0.55 + sin(p.y * 2.4 + uTime * 0.3) * 1.3);
    float w2 = sin(p.y * 3.1 - uTime * 0.42 + p.x * 0.7);
    float w3 = sin((p.x + p.y) * 4.3 + uTime * 0.8);
    float ripple = (w1 * 0.5 + w2 * 0.32 + w3 * 0.18) * 0.5 + 0.5;
    float caust = pow(ripple, 3.0);
    // 船体周围的水色略深（船影），池边略亮
    float edge = smoothstep(0.0, 1.2, ${(POOL.rx - 1.4).toFixed(2)} - abs(p.x) * 0.82 - abs(p.y) * 1.4);
    vec3 col = mix(uDeep, uMid, 0.35 + 0.35 * caust + 0.22 * (1.0 - edge));
    col += uGlint * pow(caust, 2.4) * 0.55;
    gl_FragColor = vec4(col, 0.955);
  }
`

// ---------------------------------------------------------------------------
// 鱼：低模几何 + 鱼群
// ---------------------------------------------------------------------------
/** 生成一条朝 +X 方向的低模鱼（鼻尖 +0.56，尾鳍尖 -0.82），带明暗顶点色（背部深、腹部浅） */
function createFishGeometry(): THREE.BufferGeometry {
  // 鱼身横截面：x 位置、半高、半宽
  const sections: Array<[number, number, number]> = [
    [0.56, 0.0, 0.0],
    [0.34, 0.095, 0.055],
    [0.08, 0.165, 0.078],
    [-0.2, 0.14, 0.064],
    [-0.42, 0.07, 0.032],
    [-0.54, 0.03, 0.012],
  ]
  const SIDES = 8
  const positions: number[] = []
  const colors: number[] = []
  const shade = (x: number, y: number, z: number): [number, number, number] => {
    // 背部偏暗、腹部偏亮；尾鳍 / 鳍条稍暗以突出轮廓
    const belly = THREE.MathUtils.clamp(-y * 4.2, -0.35, 0.35)
    const fin = x < -0.5 ? -0.12 : 0
    const base = 0.88 + belly + fin
    return [base * 0.98, base, base * 1.02]
  }
  const push = (x: number, y: number, z: number, s?: number): void => {
    positions.push(x, y, z)
    const c = shade(x, y, z)
    colors.push(c[0] * (s ?? 1), c[1] * (s ?? 1), c[2] * (s ?? 1))
  }
  const ringPoint = (sec: [number, number, number], k: number): [number, number, number] => {
    const theta = (k / SIDES) * Math.PI * 2
    return [sec[0], Math.sin(theta) * sec[1], Math.cos(theta) * sec[2]]
  }
  // 鼻尖到第一圈
  for (let k = 0; k < SIDES; k++) {
    const a = ringPoint(sections[1], k)
    const b = ringPoint(sections[1], (k + 1) % SIDES)
    push(sections[0][0], 0, 0, 0.94)
    push(a[0], a[1], a[2])
    push(b[0], b[1], b[2])
  }
  // 相邻截面之间
  for (let s = 1; s < sections.length - 1; s++) {
    for (let k = 0; k < SIDES; k++) {
      const a = ringPoint(sections[s], k)
      const b = ringPoint(sections[s], (k + 1) % SIDES)
      const c = ringPoint(sections[s + 1], k)
      const d = ringPoint(sections[s + 1], (k + 1) % SIDES)
      push(a[0], a[1], a[2])
      push(c[0], c[1], c[2])
      push(b[0], b[1], b[2])
      push(b[0], b[1], b[2])
      push(c[0], c[1], c[2])
      push(d[0], d[1], d[2])
    }
  }
  // 尾柄封口
  const tailX = -0.56
  for (let k = 0; k < SIDES; k++) {
    const a = ringPoint(sections[sections.length - 1], k)
    const b = ringPoint(sections[sections.length - 1], (k + 1) % SIDES)
    push(a[0], a[1], a[2])
    push(tailX, 0, 0, 0.9)
    push(b[0], b[1], b[2])
  }
  // 尾鳍（分叉两叶，位于 XY 平面）
  const finTri = (p: [number, number, number][], s: number): void => {
    for (const v of p) push(v[0], v[1], v[2], s)
  }
  finTri([[-0.5, 0.04, 0], [-0.66, 0.0, 0], [-0.84, 0.27, 0]], 0.9)
  finTri([[-0.5, -0.04, 0], [-0.84, -0.27, 0], [-0.66, 0.0, 0]], 0.9)
  // 背鳍与臀鳍
  finTri([[0.13, 0.15, 0], [-0.17, 0.125, 0], [-0.07, 0.31, 0]], 0.86)
  finTri([[-0.08, -0.14, 0], [-0.3, -0.095, 0], [-0.22, -0.26, 0]], 0.86)
  // 胸鳍（左右各一，贴在鱼身前段）
  for (const side of [-1, 1]) {
    finTri(
      [
        [0.2, -0.05, side * 0.07],
        [-0.02, -0.11, side * 0.2],
        [-0.06, -0.06, side * 0.07],
      ],
      0.88,
    )
  }

  const geom = new THREE.BufferGeometry()
  geom.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geom.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  geom.computeBoundingSphere()
  return geom
}

interface SchoolSpec {
  name: string
  count: number
  lowCount: number
  palette: number[]
  size: [number, number]
  orbit: { rx: number; rz: number; y: number; omega: number; bob: number; bobSpeed: number }
  radialJitter: number
  ySpread: number
  /** 初始相位铺开的弧段（弧度），2π 为均匀铺满整圈 */
  arc: number
}

const SCHOOLS: SchoolSpec[] = [
  {
    name: 'silver',
    count: 46,
    lowCount: 18,
    palette: [0xdff2fb, 0xc2e4f2, 0xa7d3e8, 0xf0faff, 0xcfeaf5],
    size: [0.48, 0.72],
    orbit: { rx: 5.9, rz: 6.6, y: 12.6, omega: 0.075, bob: 0.4, bobSpeed: 0.35 },
    radialJitter: 0.18,
    ySpread: 1.0,
    arc: Math.PI * 2,
  },
  {
    name: 'gold',
    count: 20,
    lowCount: 8,
    palette: [0xffb03a, 0xff8c2a, 0xffd166, 0xff9d3c],
    size: [0.4, 0.56],
    orbit: { rx: 3.0, rz: 3.7, y: 10.65, omega: -0.14, bob: 0.24, bobSpeed: 0.6 },
    radialJitter: 0.24,
    ySpread: 0.35,
    arc: Math.PI * 2,
  },
  {
    name: 'teal',
    count: 26,
    lowCount: 10,
    palette: [0x2fb8ac, 0x37c9bd, 0x59d6c8, 0x249a9a],
    size: [0.34, 0.48],
    orbit: { rx: 4.5, rz: 5.1, y: 11.7, omega: 0.19, bob: 0.3, bobSpeed: 0.75 },
    radialJitter: 0.2,
    ySpread: 0.7,
    arc: Math.PI * 2,
  },
  {
    name: 'blue',
    count: 12,
    lowCount: 5,
    palette: [0x2f5f8a, 0x2a5078, 0x3e77a3, 0x25496e],
    size: [1.05, 1.45],
    orbit: { rx: 8.4, rz: 7.0, y: 14.2, omega: 0.052, bob: 0.5, bobSpeed: 0.22 },
    radialJitter: 0.12,
    ySpread: 0.8,
    arc: Math.PI * 2,
  },
]

interface SchoolRuntime {
  spec: SchoolSpec
  mesh: THREE.InstancedMesh
  count: number
  phase: Float32Array
  speed: Float32Array
  radial: Float32Array
  yOff: Float32Array
  size: Float32Array
  stretch: Float32Array
  wigglePhase: Float32Array
  wiggleSpeed: Float32Array
}

/** 简单确定性伪随机（保证每次进入展厅鱼群的初始分布一致） */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a |= 0
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export interface OceanOptions {
  /** 低性能档（软件渲染）：减少鱼群数量、关闭部分叠加光效 */
  lowTier: boolean
}

/** 海洋环境里需要每帧更新的玻璃 / 水面材质 */
interface TimedMaterial {
  uniforms: Record<string, THREE.IUniform>
}

export class OceanEnvironment {
  private readonly scene: THREE.Scene
  private readonly lowTier: boolean
  private readonly root = new THREE.Group()
  private readonly timed: TimedMaterial[] = []
  private readonly schools: SchoolRuntime[] = []
  private readonly fishGeom: THREE.BufferGeometry
  private readonly fishMat: THREE.Material
  private readonly dummy = new THREE.Object3D()
  private domeGlassMat: THREE.ShaderMaterial | null = null
  private disposed = false

  constructor(scene: THREE.Scene, options: OceanOptions) {
    this.scene = scene
    this.lowTier = options.lowTier
    this.root.name = 'ocean-environment'
    scene.add(this.root)

    this.fishGeom = createFishGeometry()
    this.fishMat = new THREE.MeshBasicMaterial({
      vertexColors: true,
      side: THREE.DoubleSide,
      fog: false,
    })

    this.buildWaterBackdrop()
    this.buildSurfaceAndShafts()
    this.buildPool()
    this.buildFish()
  }

  // -------------------------------------------------------------------------
  // 外部海水：渐变大天球
  // -------------------------------------------------------------------------
  private buildWaterBackdrop(): void {
    const geom = new THREE.SphereGeometry(95, 40, 24)
    const mat = new THREE.ShaderMaterial({
      uniforms: {
        uDeep: { value: new THREE.Color(0x031826) },
        uMid: { value: new THREE.Color(0x0a4258) },
        uTop: { value: new THREE.Color(0x167a97) },
        uGlow: { value: new THREE.Color(0x9ee9f7) },
        uTime: { value: 0 },
      },
      vertexShader: SEA_SKY_VERT,
      fragmentShader: SEA_SKY_FRAG,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
    })
    const mesh = new THREE.Mesh(geom, mat)
    mesh.name = 'ocean-sky'
    mesh.position.set(0, 4, 0)
    mesh.frustumCulled = false
    // 不透明队列中靠后绘制：靠深度测试只保留透过穹顶可见的像素，避免先画整屏再被墙顶覆盖
    mesh.renderOrder = 30
    this.root.add(mesh)
    this.timed.push(mat as unknown as TimedMaterial)
  }

  // -------------------------------------------------------------------------
  // 水面（仰视可见的焦散光斑）与斜插光柱
  // -------------------------------------------------------------------------
  private buildSurfaceAndShafts(): void {
    const surfGeom = new THREE.PlaneGeometry(150, 150, 1, 1)
    const surfMat = new THREE.ShaderMaterial({
      uniforms: {
        uDeep: { value: new THREE.Color(0x0c4a64) },
        uLight: { value: new THREE.Color(0x53b8cf) },
        uTime: { value: 0 },
      },
      vertexShader: SEA_SURFACE_VERT,
      fragmentShader: SEA_SURFACE_FRAG,
      side: THREE.DoubleSide,
      depthWrite: false,
      fog: false,
    })
    const surface = new THREE.Mesh(surfGeom, surfMat)
    surface.name = 'ocean-surface'
    surface.rotation.x = Math.PI / 2
    surface.position.set(0, SEA_SURFACE_Y, 0)
    surface.frustumCulled = false
    surface.renderOrder = 31
    this.root.add(surface)
    this.timed.push(surfMat as unknown as TimedMaterial)

    if (this.lowTier) return
    // 光柱：从水面斜插而下的柔光片（加色混合，双面可见）
    const shaftDefs: Array<{ x: number; z: number; rot: number; len: number; wid: number; tilt: number; strength: number }> = [
      { x: -3.4, z: -1.2, rot: 0.5, len: 22, wid: 3.4, tilt: 0.26, strength: 0.075 },
      { x: 1.6, z: 1.8, rot: -0.8, len: 24, wid: 4.2, tilt: -0.2, strength: 0.065 },
      { x: 4.2, z: -2.6, rot: 1.9, len: 20, wid: 2.6, tilt: 0.32, strength: 0.055 },
      { x: -0.8, z: -4.4, rot: 2.6, len: 21, wid: 3.0, tilt: -0.28, strength: 0.06 },
      { x: -5.2, z: 2.4, rot: -0.3, len: 19, wid: 2.4, tilt: 0.18, strength: 0.05 },
    ]
    const shaftGeom = new THREE.PlaneGeometry(1, 1, 1, 1)
    shaftDefs.forEach((def, i) => {
      const mat = new THREE.ShaderMaterial({
        uniforms: {
          uColor: { value: new THREE.Color(0xbdefff) },
          uStrength: { value: def.strength },
          uTime: { value: 0 },
          uPhase: { value: i * 1.7 },
        },
        vertexShader: SHAFT_VERT,
        fragmentShader: SHAFT_FRAG,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
        fog: false,
      })
      const m = new THREE.Mesh(shaftGeom, mat)
      m.name = `ocean-shaft-${i}`
      m.scale.set(def.wid, def.len, 1)
      m.position.set(def.x, SEA_SURFACE_Y - def.len * 0.5, def.z)
      m.rotation.set(0, def.rot, def.tilt, 'YXZ')
      m.frustumCulled = false
      m.renderOrder = 6
      this.root.add(m)
      this.timed.push(mat as unknown as TimedMaterial)
    })
  }

  // -------------------------------------------------------------------------
  // 厅心潮池：池沿（参与碰撞）+ 水面
  // -------------------------------------------------------------------------
  private curbMat: THREE.Material | null = null
  private collarMat: THREE.Material | null = null

  private buildPool(): void {
    // 池沿：椭圆环挤出体（外椭圆比内椭圆各大 curbW），挤出高度 curbH
    const { rx, rz, curbW, curbH, waterY } = POOL
    const shape = new THREE.Shape()
    shape.absellipse(0, 0, rx + curbW, rz + curbW, 0, Math.PI * 2, false, 0)
    const hole = new THREE.Path()
    hole.absellipse(0, 0, rx, rz, 0, Math.PI * 2, true, 0)
    shape.holes.push(hole)
    const curbGeom = new THREE.ExtrudeGeometry(shape, { depth: curbH, bevelEnabled: false, curveSegments: 72, steps: 1 })
    curbGeom.rotateX(-Math.PI / 2)
    curbGeom.computeVertexNormals()
    const curbMat = new THREE.MeshStandardMaterial({
      color: 0x3c3a30,
      roughness: 0.48,
      metalness: 0.58,
      envMapIntensity: 1.1,
    })
    this.curbMat = curbMat
    const curb = new THREE.Mesh(curbGeom, curbMat)
    curb.name = 'tidal-pool-curb'
    curb.castShadow = false
    curb.receiveShadow = true
    curb.userData.isPoolCurb = true
    this.root.add(curb)
    // 池沿放到展厅根节点下参与静态碰撞（由 attachToHall 完成搬运前的占位：直接挂到场景，attachToHall 时移入 hallRoot）

    // 水面：椭圆圆盘 + 波纹着色器
    const waterGeom = new THREE.CircleGeometry(1, 96)
    waterGeom.rotateX(-Math.PI / 2)
    const waterMat = new THREE.ShaderMaterial({
      uniforms: {
        uDeep: { value: new THREE.Color(0x05222f) },
        uMid: { value: new THREE.Color(0x0e5468) },
        uGlint: { value: new THREE.Color(0x9fe8f0) },
        uTime: { value: 0 },
      },
      vertexShader: POOL_VERT,
      fragmentShader: POOL_FRAG,
      transparent: true,
      depthWrite: true,
      fog: false,
    })
    const water = new THREE.Mesh(waterGeom, waterMat)
    water.name = 'tidal-pool-water'
    water.scale.set(rx - 0.015, 1, rz - 0.015)
    water.position.set(0, waterY, 0)
    water.renderOrder = 2
    this.root.add(water)
    this.timed.push(waterMat as unknown as TimedMaterial)
  }

  /** 不可见的椭圆挡板：防止角色越过池沿走进池中（只参与碰撞，不参与渲染与拾取） */
  private buildInvisibleCollar(hallRoot: THREE.Object3D): void {
    const { rx, rz } = POOL
    const geom = new THREE.CylinderGeometry(1, 1, 1.6, 64, 1, true)
    const mat = new THREE.MeshBasicMaterial({ visible: false })
    this.collarMat = mat
    const collar = new THREE.Mesh(geom, mat)
    collar.name = 'tidal-pool-collider'
    collar.scale.set(rx - 0.04, 1, rz - 0.04)
    collar.position.set(0, 0.8, 0)
    collar.userData.isPoolCurb = true
    hallRoot.add(collar)
  }

  // -------------------------------------------------------------------------
  // 鱼群
  // -------------------------------------------------------------------------
  private buildFish(): void {
    SCHOOLS.forEach((spec, si) => {
      const count = this.lowTier ? spec.lowCount : spec.count
      if (count <= 0) return
      const rnd = mulberry32(1337 + si * 977)
      const mesh = new THREE.InstancedMesh(this.fishGeom, this.fishMat, count)
      mesh.name = `fish-school-${spec.name}`
      mesh.frustumCulled = false
      mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
      mesh.castShadow = false
      mesh.receiveShadow = false

      const rt: SchoolRuntime = {
        spec,
        mesh,
        count,
        phase: new Float32Array(count),
        speed: new Float32Array(count),
        radial: new Float32Array(count),
        yOff: new Float32Array(count),
        size: new Float32Array(count),
        stretch: new Float32Array(count),
        wigglePhase: new Float32Array(count),
        wiggleSpeed: new Float32Array(count),
      }
      const color = new THREE.Color()
      for (let i = 0; i < count; i++) {
        // 相位：在弧段内均匀分布并加少量抖动，形成连续的鱼群队列
        rt.phase[i] = (i / count) * spec.arc + (rnd() - 0.5) * 0.35
        rt.speed[i] = 0.9 + rnd() * 0.24
        rt.radial[i] = 1 + (rnd() - 0.5) * 2 * spec.radialJitter
        rt.yOff[i] = (rnd() - 0.5) * 2 * spec.ySpread
        rt.size[i] = spec.size[0] + rnd() * (spec.size[1] - spec.size[0])
        rt.stretch[i] = 0.88 + rnd() * 0.32
        rt.wigglePhase[i] = rnd() * Math.PI * 2
        rt.wiggleSpeed[i] = 5.5 + rnd() * 3.5
        color.setHex(spec.palette[Math.floor(rnd() * spec.palette.length) % spec.palette.length])
        mesh.setColorAt(i, color)
      }
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
      this.root.add(mesh)
      this.schools.push(rt)
    })
  }

  private updateFish(time: number): void {
    const dummy = this.dummy
    for (const s of this.schools) {
      const { rx, rz, y, omega, bob, bobSpeed } = s.spec.orbit
      for (let i = 0; i < s.count; i++) {
        const ang = s.phase[i] + omega * time * s.speed[i]
        const ca = Math.cos(ang)
        const sa = Math.sin(ang)
        const rr = s.radial[i]
        const py = y + s.yOff[i] + bob * Math.sin(time * bobSpeed + s.phase[i] * 1.7)
        // 轻微横向摆动（鱼群游动时的蛇形轨迹）
        const weave = Math.sin(time * 0.9 + s.phase[i] * 3.1) * 0.16
        const px = rx * rr * ca - sa * weave
        const pz = rz * rr * sa + ca * weave
        // 航向：椭圆切线方向
        const tx = -rx * sa * omega
        const tz = rz * ca * omega
        const yaw = Math.atan2(-tz, tx) + Math.sin(time * s.wiggleSpeed[i] + s.wigglePhase[i]) * 0.16
        // 俯仰：随上下浮动轻点头
        const dy = bob * bobSpeed * Math.cos(time * bobSpeed + s.phase[i] * 1.7)
        const pitch = THREE.MathUtils.clamp(-dy * 0.35, -0.28, 0.28)
        dummy.position.set(px, py, pz)
        dummy.rotation.set(0, 0, 0)
        dummy.rotateY(yaw)
        dummy.rotateZ(pitch)
        const sc = s.size[i]
        dummy.scale.set(sc * s.stretch[i], sc, sc)
        dummy.updateMatrix()
        s.mesh.setMatrixAt(i, dummy.matrix)
      }
      s.mesh.instanceMatrix.needsUpdate = true
    }
  }

  // -------------------------------------------------------------------------
  // 接入展厅：替换穹顶材质 + 把潮池池沿与挡板挂到 hallRoot（以便纳入静态碰撞）
  // -------------------------------------------------------------------------
  attachToHall(hallRoot: THREE.Object3D): void {
    // 1. 穹顶玻璃
    const glassMat = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: new THREE.Color(0x7fcbe0) },
        uEdge: { value: new THREE.Color(0xdcf7ff) },
        uOpacity: { value: 0.16 },
        uTime: { value: 0 },
      },
      vertexShader: GLASS_VERT,
      fragmentShader: GLASS_FRAG,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      fog: false,
    })
    this.domeGlassMat = glassMat
    this.timed.push(glassMat as unknown as TimedMaterial)

    const domes: THREE.Mesh[] = []
    hallRoot.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh) return
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      if (!mats.some((m) => m && m.name === GLASS_MATERIAL_NAME)) return
      const old = mats.filter((m) => m && m !== glassMat)
      mesh.material = glassMat
      mesh.castShadow = false
      mesh.receiveShadow = false
      mesh.renderOrder = 4
      mesh.name = 'HALL_05_DomeGlass'
      // 玻璃穹顶远高于角色，不纳入静态碰撞（也避免手持文物下落射线误中玻璃）
      mesh.userData.skipCollider = true
      for (const m of old) m.dispose()
      domes.push(mesh)
    })
    console.info(`[Ocean] 透明观景穹顶：${domes.length} 个网格已替换为玻璃着色器`)

    // 2. 潮池：池沿移入 hallRoot 参与碰撞；另加不可见挡板
    const curb = this.root.getObjectByName('tidal-pool-curb')
    if (curb) hallRoot.add(curb)
    this.buildInvisibleCollar(hallRoot)
  }

  /** 每帧更新（time 为累计秒数，建议由引擎用真实时间累加以保证低帧率下速度一致） */
  update(time: number): void {
    if (this.disposed) return
    for (const mat of this.timed) {
      const u = mat.uniforms.uTime
      if (u) u.value = time
    }
    this.updateFish(time)
  }

  dispose(): void {
    if (this.disposed) return
    this.disposed = true
    this.scene.remove(this.root)
    this.gameDispose()
  }

  private gameDispose(): void {
    this.root.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh) return
      // 鱼群共享几何体 / 材质，单独释放一次即可
      const geom = mesh.geometry
      if (geom && geom !== this.fishGeom) geom.dispose()
      const mat = mesh.material
      const mats = Array.isArray(mat) ? mat : mat ? [mat] : []
      for (const m of mats) {
        if (m && m !== this.fishMat) m.dispose()
      }
    })
    this.fishGeom.dispose()
    this.fishMat.dispose()
    this.root.clear()
  }
}
