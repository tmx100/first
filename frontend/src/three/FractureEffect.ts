/**
 * 文物碎裂效果（独立的破坏/重置控制器）。
 *
 * 两条碎裂路径：
 *   A. 预切碎片 GLB（首选，Blender 离线切好的艺术化碎片，带晶体截面材质）：
 *      加载 `fragment_model_url`，把每个碎片网格烘焙到当前文物世界坐标后做刚体抛射/弹跳/落地模拟；
 *   B. three-pinata 实时 Voronoi 碎裂（降级，任何文物模型都可用）：
 *      用 @dgreenheck/three-pinata 的 DestructibleMesh + FractureOptions 在浏览器内实时切分，
 *      外表面沿用文物原材质，断面使用发光晶体材质。
 *
 * 附带：冲击闪光（PointLight 衰减）+ 发光粒子迸射，全部在 update(dt) 中驱动。
 * 重置（restore）时清理碎片、粒子与灯光，由 MuseumEngine 恢复完整模型显示。
 */
import * as THREE from 'three'
import { DestructibleMesh, FractureOptions } from '@dgreenheck/three-pinata'
import type { StaticCollider } from './collisions'
import type { ArtifactRuntime } from './types'

const SHARD_GRAVITY = 11.5
const PARTICLE_LIFE = 0.85
const FLASH_LIFE = 0.5

interface Shard {
  mesh: THREE.Mesh
  velocity: THREE.Vector3
  spin: THREE.Vector3
  /** 碎片自身半高（世界单位） */
  halfHeight: number
  /** 落点：碎片中心最终停下的世界 Y */
  restY: number
  settled: boolean
  /** 材质是否由本模块创建（是则重置时需要 dispose） */
  ownsMaterial: boolean
}

interface Burst {
  artifactId: number
  shards: Shard[]
  particles: THREE.Points | null
  particleVel: Float32Array | null
  particleAge: number
  light: THREE.PointLight | null
  lightAge: number
}

export interface ShatterOptions {
  /** 冲击点（世界坐标），用于决定闪光位置与碎片飞散中心 */
  impact: THREE.Vector3
  /** 预切碎片 GLB 模板根节点（已缓存的原始对象，不会被修改） */
  fragmentTemplate?: THREE.Object3D | null
}

function cloneAsStandard(material: THREE.Material | THREE.Material[]): THREE.Material {
  const src = Array.isArray(material) ? material[0] : material
  const cloned = src.clone() as THREE.MeshStandardMaterial
  cloned.side = THREE.FrontSide
  return cloned
}

export class FractureEffect {
  private readonly bursts = new Map<number, Burst>()

  constructor(
    private readonly scene: THREE.Scene,
    private readonly collider: StaticCollider | null,
  ) {}

  hasBurst(artifactId: number): boolean {
    return this.bursts.has(artifactId)
  }

  /** 对指定文物触发碎裂；返回是否成功生成碎片 */
  shatter(rt: ArtifactRuntime, options: ShatterOptions): boolean {
    const artifactId = rt.info.id
    if (this.bursts.has(artifactId)) return false
    rt.root.updateMatrixWorld(true)

    const originCenter = new THREE.Vector3().setFromMatrixPosition(rt.root.matrixWorld)
    let shards: Shard[] = []

    if (options.fragmentTemplate) {
      shards = this.buildFromTemplate(rt, options.fragmentTemplate, originCenter)
    }
    if (shards.length === 0) {
      shards = this.buildWithPinata(rt, options.impact, originCenter)
    }
    if (shards.length === 0) return false

    const particles = this.spawnParticles(options.impact)
    const light = new THREE.PointLight(0x7fdcff, 46, 9, 2)
    light.position.copy(options.impact)
    this.scene.add(light)

    const burst: Burst = {
      artifactId,
      shards,
      particles: particles?.points ?? null,
      particleVel: particles?.velocities ?? null,
      particleAge: 0,
      light,
      lightAge: 0,
    }
    this.bursts.set(artifactId, burst)
    return true
  }

  /** 恢复某件文物：移除碎片与特效 */
  restore(artifactId: number): boolean {
    const burst = this.bursts.get(artifactId)
    if (!burst) return false
    for (const shard of burst.shards) {
      this.scene.remove(shard.mesh)
      shard.mesh.geometry.dispose()
      if (shard.ownsMaterial) {
        const mats = Array.isArray(shard.mesh.material) ? shard.mesh.material : [shard.mesh.material]
        mats.forEach((m) => m.dispose())
      }
    }
    this.disposeParticles(burst)
    if (burst.light) {
      this.scene.remove(burst.light)
      burst.light.dispose?.()
      burst.light = null
    }
    this.bursts.delete(artifactId)
    return true
  }

  restoreAll(): number[] {
    const ids = [...this.bursts.keys()]
    ids.forEach((id) => this.restore(id))
    return ids
  }

  update(dt: number): void {
    if (this.bursts.size === 0) return
    for (const burst of this.bursts.values()) {
      // ---- 碎片刚体近似 ----
      for (const shard of burst.shards) {
        if (shard.settled) continue
        const mesh = shard.mesh
        shard.velocity.y -= SHARD_GRAVITY * dt
        mesh.position.addScaledVector(shard.velocity, dt)
        mesh.rotation.x += shard.spin.x * dt
        mesh.rotation.y += shard.spin.y * dt
        mesh.rotation.z += shard.spin.z * dt

        const floor = shard.restY + shard.halfHeight
        if (mesh.position.y <= floor) {
          mesh.position.y = floor
          if (shard.velocity.y < -0.7) {
            // 弹跳：竖直速度衰减、水平速度摩擦、旋转衰减
            shard.velocity.y = -shard.velocity.y * 0.3
            shard.velocity.x *= 0.55
            shard.velocity.z *= 0.55
            shard.spin.multiplyScalar(0.55)
          } else {
            shard.velocity.set(0, 0, 0)
            shard.spin.multiplyScalar(0.12)
            shard.settled = true
          }
        } else if (mesh.position.y < -9) {
          shard.settled = true
          mesh.visible = false
        }
      }
      // ---- 粒子 ----
      if (burst.particles && burst.particleVel) {
        burst.particleAge += dt
        const t = burst.particleAge / PARTICLE_LIFE
        if (t >= 1) {
          this.disposeParticles(burst)
        } else {
          const attr = burst.particles.geometry.getAttribute('position') as THREE.BufferAttribute
          const arr = attr.array as Float32Array
          const vel = burst.particleVel
          for (let i = 0; i < arr.length; i += 3) {
            vel[i + 1] -= 5.5 * dt
            arr[i] += vel[i] * dt
            arr[i + 1] += vel[i + 1] * dt
            arr[i + 2] += vel[i + 2] * dt
          }
          attr.needsUpdate = true
          ;(burst.particles.material as THREE.PointsMaterial).opacity = (1 - t) * 1.0
        }
      }
      // ---- 闪光 ----
      if (burst.light) {
        burst.lightAge += dt
        const k = 1 - burst.lightAge / FLASH_LIFE
        if (k <= 0) {
          this.scene.remove(burst.light)
          burst.light.dispose?.()
          burst.light = null
        } else {
          burst.light.intensity = 46 * k * k
        }
      }
    }
  }

  dispose(): void {
    this.restoreAll()
  }

  // ======================================================================
  // 路径 A：预切碎片 GLB
  // ======================================================================
  private buildFromTemplate(rt: ArtifactRuntime, template: THREE.Object3D, originCenter: THREE.Vector3): Shard[] {
    template.updateMatrixWorld(true)
    const rootWorld = rt.root.matrixWorld
    const shards: Shard[] = []
    const matrix = new THREE.Matrix4()

    template.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (!mesh.isMesh || !mesh.geometry) return
      const geo = mesh.geometry.clone()
      matrix.multiplyMatrices(rootWorld, mesh.matrixWorld)
      geo.applyMatrix4(matrix)
      geo.computeBoundingBox()
      const bb = geo.boundingBox
      if (!bb) return
      const center = bb.getCenter(new THREE.Vector3())
      // 把几何原点移到碎片质心，便于绕自身中心旋转
      geo.translate(-center.x, -center.y, -center.z)
      geo.computeBoundingBox()
      geo.computeBoundingSphere()

      const shardMesh = new THREE.Mesh(geo, mesh.material)
      shardMesh.position.copy(center)
      shardMesh.castShadow = true
      shardMesh.receiveShadow = true
      this.scene.add(shardMesh)

      const halfHeight = (bb.max.y - bb.min.y) / 2
      shards.push(this.createShard(shardMesh, center, originCenter, halfHeight, false))
    })
    return shards
  }

  // ======================================================================
  // 路径 B：three-pinata 实时 Voronoi 碎裂
  // ======================================================================
  private buildWithPinata(rt: ArtifactRuntime, impact: THREE.Vector3, originCenter: THREE.Vector3): Shard[] {
    const source = rt.meshes.find((m) => (m.geometry?.getAttribute('position')?.count ?? 0) > 0)
    if (!source) return []
    source.updateWorldMatrix(true, false)
    source.geometry.computeBoundingSphere()
    const localRadius = source.geometry.boundingSphere?.radius ?? 0.5

    const outer = cloneAsStandard(source.material)
    const inner = new THREE.MeshStandardMaterial({
      color: 0xb8ecff,
      emissive: new THREE.Color(0x46c8ff),
      emissiveIntensity: 1.5,
      roughness: 0.22,
      metalness: 0.15,
      flatShading: true,
    })

    // 在原文物的世界变换下构造可破坏网格（不加入场景，仅用于计算碎片）
    const destructible = new DestructibleMesh(source.geometry.clone(), outer, inner)
    source.matrixWorld.decompose(destructible.position, destructible.quaternion, destructible.scale)
    destructible.updateMatrixWorld(true)

    const localImpact = source.worldToLocal(impact.clone())
    const options = new FractureOptions({
      fractureMethod: 'voronoi',
      fragmentCount: 14,
      seed: 20261215,
      voronoiOptions: {
        mode: '3D',
        impactPoint: localImpact,
        impactRadius: localRadius * 0.55,
      },
    })

    let fragments: DestructibleMesh[] = []
    try {
      fragments = destructible.fracture(options)
    } catch (error) {
      console.warn('[FractureEffect] three-pinata 碎裂失败，降级为隐藏模型', error)
      outer.dispose()
      inner.dispose()
      return []
    }

    const shards: Shard[] = []
    for (const fragment of fragments) {
      fragment.geometry.computeBoundingBox()
      const bb = fragment.geometry.boundingBox
      if (!bb) continue
      fragment.castShadow = true
      fragment.receiveShadow = true
      this.scene.add(fragment)
      const halfHeight = ((bb.max.y - bb.min.y) / 2) * Math.abs(fragment.scale.y)
      shards.push(this.createShard(fragment, fragment.position.clone(), originCenter, halfHeight, true))
    }
    // 原始模板的几何体不再使用（碎片几何体已独立生成）
    destructible.geometry.dispose()
    return shards
  }

  /** 根据碎片中心与整体中心计算初速度、旋转与落点 */
  private createShard(
    mesh: THREE.Mesh,
    center: THREE.Vector3,
    originCenter: THREE.Vector3,
    halfHeight: number,
    ownsMaterial: boolean,
  ): Shard {
    const dir = center.clone().sub(originCenter)
    if (dir.lengthSq() < 1e-6) {
      dir.set(Math.random() - 0.5, 0.2, Math.random() - 0.5)
    }
    dir.normalize()
    const speed = 1.0 + Math.random() * 2.1
    const velocity = dir.multiplyScalar(speed)
    velocity.y += 0.5 + Math.random() * 1.6
    const spin = new THREE.Vector3(
      (Math.random() - 0.5) * 11,
      (Math.random() - 0.5) * 11,
      (Math.random() - 0.5) * 11,
    )

    const ground = this.collider?.raycastDown(center, 80) ?? null
    const restY = ground ? ground.y + halfHeight : center.y - halfHeight

    return { mesh, velocity, spin, halfHeight, restY, settled: false, ownsMaterial }
  }

  // ======================================================================
  // 发光粒子
  // ======================================================================
  private spawnParticles(center: THREE.Vector3): { points: THREE.Points; velocities: Float32Array } | null {
    const count = 56
    const positions = new Float32Array(count * 3)
    const velocities = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      positions[i * 3] = center.x
      positions[i * 3 + 1] = center.y
      positions[i * 3 + 2] = center.z
      // 球面均匀分布方向
      const theta = Math.random() * Math.PI * 2
      const phi = Math.acos(2 * Math.random() - 1)
      const speed = 0.8 + Math.random() * 3.0
      velocities[i * 3] = Math.sin(phi) * Math.cos(theta) * speed
      velocities[i * 3 + 1] = Math.cos(phi) * speed * 0.8 + 0.8
      velocities[i * 3 + 2] = Math.sin(phi) * Math.sin(theta) * speed
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    const material = new THREE.PointsMaterial({
      color: 0x9feaff,
      size: 0.065,
      sizeAttenuation: true,
      transparent: true,
      opacity: 1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    const points = new THREE.Points(geometry, material)
    points.frustumCulled = false
    this.scene.add(points)
    return { points, velocities }
  }

  private disposeParticles(burst: Burst): void {
    if (!burst.particles) return
    this.scene.remove(burst.particles)
    burst.particles.geometry.dispose()
    ;(burst.particles.material as THREE.Material).dispose()
    burst.particles = null
    burst.particleVel = null
  }
}
