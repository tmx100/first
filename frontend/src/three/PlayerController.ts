/**
 * 玩家控制器：WASD / 方向键移动 + 鼠标指针锁定视角（PointerLockControls）
 * + 对静态展厅 BVH 的胶囊体碰撞 + WebXR 手柄摇杆移动。
 *
 * 结构：player.rig（脚底坐标，y=0 为地面） → camera（局部坐标 (0, eyeHeight, 0)）。
 * 非 XR 时相机朝向由 PointerLockControls 修改；XR 时相机位姿由头显接管，
 * 我们只移动 rig，并把摇杆输入映射为相对视线方向的水平位移。
 */
import * as THREE from 'three'
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js'
import type { StaticCollider } from './collisions'

export interface PlayerOptions {
  spawn: THREE.Vector3
  eyeHeight?: number
  radius?: number
  height?: number
}

const WALK_SPEED = 3.1
const SPRINT_SPEED = 5.4
const ACCEL = 16
const GRAVITY = 24
const DEADZONE = 0.18
const MOVE_KEYS = new Set([
  'KeyW',
  'KeyA',
  'KeyS',
  'KeyD',
  'ArrowUp',
  'ArrowDown',
  'ArrowLeft',
  'ArrowRight',
  'ShiftLeft',
  'ShiftRight',
])

export class PlayerController {
  readonly rig = new THREE.Group()
  readonly controls: PointerLockControls
  readonly camera: THREE.PerspectiveCamera
  /** 脚底的世界坐标（y=0 即站在地面上） */
  readonly feet = new THREE.Vector3()
  /** 关闭后忽略移动输入（例如打开帮助弹窗时） */
  enabled = true
  onLockChange?: (locked: boolean) => void
  onRespawn?: () => void

  private readonly spawn: THREE.Vector3
  private readonly eyeHeight: number
  private readonly radius: number
  private readonly height: number
  private readonly velocity = new THREE.Vector2()
  private vy = 0
  private collider: StaticCollider | null = null
  private readonly keys = new Set<string>()
  private readonly forward = new THREE.Vector3()
  private readonly right = new THREE.Vector3()
  private readonly moveDir = new THREE.Vector3()

  constructor(camera: THREE.PerspectiveCamera, domElement: HTMLElement, options: PlayerOptions) {
    this.camera = camera
    this.spawn = options.spawn.clone()
    this.eyeHeight = options.eyeHeight ?? 1.62
    this.radius = options.radius ?? 0.3
    this.height = options.height ?? 1.74

    this.rig.name = 'player-rig'
    this.rig.add(camera)
    camera.position.set(0, this.eyeHeight, 0)
    camera.rotation.set(0, 0, 0)

    this.controls = new PointerLockControls(camera, domElement)
    this.controls.pointerSpeed = 1.0
    this.controls.minPolarAngle = 0.12 // 最多抬头约 83°
    this.controls.maxPolarAngle = Math.PI - 0.12 // 最多低头约 83°
    this.controls.addEventListener('lock', this.handleLock)
    this.controls.addEventListener('unlock', this.handleUnlock)

    window.addEventListener('keydown', this.handleKeyDown)
    window.addEventListener('keyup', this.handleKeyUp)
    window.addEventListener('blur', this.handleBlur)

    this.feet.copy(this.spawn)
    this.rig.position.copy(this.feet)
  }

  attachCollider(collider: StaticCollider | null): void {
    this.collider = collider
  }

  get isLocked(): boolean {
    return this.controls.isLocked
  }

  /** 请求指针锁定（必须在用户手势中调用；部分浏览器返回 Promise） */
  lock(): void {
    if (this.enabled && !this.controls.isLocked) {
      try {
        const result = this.controls.lock() as unknown as Promise<void> | undefined
        result?.catch?.(() => undefined)
      } catch {
        /* 无用户手势或 iframe 限制时静默失败，用户仍可用点击+HUD 操作 */
      }
    }
  }

  unlock(): void {
    if (this.controls.isLocked) this.controls.unlock()
  }

  /** 视角复位：相机回到头部位置并正对前方（退出 VR / 重新进入时调用） */
  resetView(): void {
    this.rig.rotation.set(0, 0, 0)
    this.camera.position.set(0, this.eyeHeight, 0)
    this.camera.rotation.set(0, 0, 0)
    this.camera.updateMatrixWorld(true)
  }

  /** 设置出生点（脚底坐标）并立即回到出生点 */
  setSpawn(spawn: THREE.Vector3): void {
    this.spawn.copy(spawn)
    this.respawn()
  }

  respawn(): void {
    this.feet.copy(this.spawn)
    this.velocity.set(0, 0)
    this.vy = 0
    this.rig.position.copy(this.feet)
    this.onRespawn?.()
  }

  /** 每帧更新；xrSession 非空时读取手柄摇杆 */
  update(dt: number, xrSession: XRSession | null): void {
    if (!this.enabled) return
    this.moveDir.set(0, 0, 0)

    // 1. 读取输入 --------------------------------------------------------
    let sprint = false
    if (xrSession) {
      const stick = this.readXrStick(xrSession)
      if (stick) {
        // 相机世界朝向投影到水平面，摇杆向前 = 视线方向
        this.camera.getWorldDirection(this.forward)
        this.forward.y = 0
        if (this.forward.lengthSq() < 1e-6) this.forward.set(0, 0, -1)
        this.forward.normalize()
        this.right.set(-this.forward.z, 0, this.forward.x)
        this.moveDir.addScaledVector(this.forward, stick.y).addScaledVector(this.right, stick.x)
        if (this.moveDir.lengthSq() > 1) this.moveDir.normalize()
      }
    } else {
      const f = (this.keys.has('KeyW') || this.keys.has('ArrowUp') ? 1 : 0) - (this.keys.has('KeyS') || this.keys.has('ArrowDown') ? 1 : 0)
      const r = (this.keys.has('KeyD') || this.keys.has('ArrowRight') ? 1 : 0) - (this.keys.has('KeyA') || this.keys.has('ArrowLeft') ? 1 : 0)
      sprint = this.keys.has('ShiftLeft') || this.keys.has('ShiftRight')
      if (f !== 0 || r !== 0) {
        this.camera.getWorldDirection(this.forward)
        this.forward.y = 0
        if (this.forward.lengthSq() < 1e-6) this.forward.set(0, 0, -1)
        this.forward.normalize()
        this.right.set(-this.forward.z, 0, this.forward.x)
        this.moveDir.addScaledVector(this.forward, f).addScaledVector(this.right, r)
        if (this.moveDir.lengthSq() > 1) this.moveDir.normalize()
      }
    }

    // 2. 水平速度平滑 ----------------------------------------------------
    const speed = sprint ? SPRINT_SPEED : WALK_SPEED
    const targetX = this.moveDir.x * speed
    const targetZ = this.moveDir.z * speed
    const k = 1 - Math.exp(-ACCEL * dt)
    this.velocity.x += (targetX - this.velocity.x) * k
    this.velocity.y += (targetZ - this.velocity.y) * k
    if (Math.abs(this.velocity.x) < 0.001) this.velocity.x = 0
    if (Math.abs(this.velocity.y) < 0.001) this.velocity.y = 0

    // 3. 位移与重力 ------------------------------------------------------
    this.feet.x += this.velocity.x * dt
    this.feet.z += this.velocity.y * dt
    this.vy -= GRAVITY * dt
    this.feet.y += this.vy * dt

    // 4. 胶囊体碰撞求解（3 球近似） -------------------------------------
    if (this.collider) {
      const hit = this.collider.resolveCapsule(this.feet, this.radius, this.height)
      if (hit && this.vy < 0) this.vy = 0
    }

    // 5. 掉出展厅保护 ----------------------------------------------------
    if (this.feet.y < -4 || Math.abs(this.feet.x) > 45 || Math.abs(this.feet.z) > 45) {
      this.respawn()
    }

    this.rig.position.copy(this.feet)
  }

  /** 读取 XR 手柄摇杆（xr-standard 映射：axes[2]=X, axes[3]=Y） */
  private readXrStick(session: XRSession): { x: number; y: number } | null {
    for (const source of session.inputSources) {
      const pad = source.gamepad
      if (!pad || pad.axes.length < 2) continue
      const ax = pad.axes.length >= 4 ? pad.axes[2] : pad.axes[0]
      const ay = pad.axes.length >= 4 ? pad.axes[3] : pad.axes[1]
      const x = Math.abs(ax) < DEADZONE ? 0 : ax
      const y = Math.abs(ay) < DEADZONE ? 0 : ay
      if (x !== 0 || y !== 0) {
        // 摇杆 Y 轴向上为负值：取反后“前推 = 向前走”
        return { x, y: -y }
      }
    }
    return null
  }

  private handleLock = (): void => {
    this.onLockChange?.(true)
  }

  private handleUnlock = (): void => {
    this.onLockChange?.(false)
  }

  private isTypingTarget(target: EventTarget | null): boolean {
    const el = target as HTMLElement | null
    if (!el || !el.tagName) return false
    const tag = el.tagName.toLowerCase()
    return tag === 'input' || tag === 'textarea' || tag === 'select' || el.isContentEditable
  }

  private handleKeyDown = (event: KeyboardEvent): void => {
    if (this.isTypingTarget(event.target)) return
    if (event.code === 'KeyW' || event.code === 'KeyS' || event.code === 'KeyA' || event.code === 'KeyD') {
      this.keys.add(event.code)
    } else if (MOVE_KEYS.has(event.code)) {
      this.keys.add(event.code)
    }
  }

  private handleKeyUp = (event: KeyboardEvent): void => {
    this.keys.delete(event.code)
  }

  private handleBlur = (): void => {
    this.keys.clear()
  }

  dispose(): void {
    window.removeEventListener('keydown', this.handleKeyDown)
    window.removeEventListener('keyup', this.handleKeyUp)
    window.removeEventListener('blur', this.handleBlur)
    this.controls.removeEventListener('lock', this.handleLock)
    this.controls.removeEventListener('unlock', this.handleUnlock)
    this.controls.dispose()
  }
}
