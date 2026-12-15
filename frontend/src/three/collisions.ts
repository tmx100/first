/**
 * 静态碰撞：把展厅 GLB 的全部网格合并为一份几何体，并构建 three-mesh-bvh 的 MeshBVH。
 *
 * 用途：
 *   1. 角色胶囊体碰撞（用 3 个球体近似胶囊，借助 BVH 最近点查询把角色推出墙面/地面）；
 *   2. 手持文物放下、碎片落地时向下发射射线，求最近的可落点高度。
 *
 * 只提取 position 属性，忽略 UV / 法线 / 材质分组，最大限度降低内存与构建耗时。
 */
import * as THREE from 'three'
import { MeshBVH } from 'three-mesh-bvh'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'

export interface StaticCollider {
  readonly triangleCount: number
  /** 从 from 垂直向下发射射线，返回最近的落点（含法线方向的世界 Y 高度） */
  raycastDown(from: THREE.Vector3, maxDistance?: number): { y: number; distance: number } | null
  /** 任意射线检测，返回最近交点 */
  raycast(ray: THREE.Ray, far?: number): { point: THREE.Vector3; distance: number } | null
  /** 球体与静态网格求交并推出，返回是否发生了碰撞（center 会被原地修改） */
  resolveSphere(center: THREE.Vector3, radius: number): boolean
  /**
   * 竖直胶囊体（脚底位置 feet + 半径 radius + 总高 height）碰撞求解，
   * 依次用 下/中/上 三个球体近似，并把推出量累加回脚底坐标。
   */
  resolveCapsule(feet: THREE.Vector3, radius: number, height: number): boolean
  dispose(): void
}

export function buildStaticCollider(
  root: THREE.Object3D,
  filter?: (mesh: THREE.Mesh) => boolean,
): StaticCollider {
  root.updateMatrixWorld(true)

  const parts: THREE.BufferGeometry[] = []
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (!mesh.isMesh || !mesh.geometry || filter?.(mesh) === false) return
    const source = mesh.geometry as THREE.BufferGeometry
    let geo: THREE.BufferGeometry = source.index ? source.toNonIndexed() : source.clone()
    geo.applyMatrix4(mesh.matrixWorld)
    // 仅保留 position，减少合并体积
    for (const name of Object.keys(geo.attributes)) {
      if (name !== 'position') geo.deleteAttribute(name)
    }
    geo.morphAttributes = {}
    parts.push(geo)
  })

  const merged = parts.length === 1 ? parts[0] : mergeGeometries(parts, false)
  if (parts.length !== 1) parts.forEach((g) => g.dispose())
  if (!merged) throw new Error('展厅场景为空，无法构建碰撞体')

  merged.computeBoundingBox()
  const bvh = new MeshBVH(merged, { targetLeafSize: 8 })
  const triangleCount = (merged.getAttribute('position').count / 3) | 0

  // 复用的临时对象，避免每帧产生垃圾
  const _ray = new THREE.Ray()
  const _down = new THREE.Vector3(0, -1, 0)
  const _hit = { point: new THREE.Vector3(), distance: 0, faceIndex: 0 }
  const _push = new THREE.Vector3()
  const _center = new THREE.Vector3()
  const _origin = new THREE.Vector3()

  const raycastDown: StaticCollider['raycastDown'] = (from, maxDistance = 40) => {
    _ray.origin.copy(from)
    _ray.direction.copy(_down)
    const first = bvh.raycastFirst(_ray, THREE.DoubleSide, 0, maxDistance)
    if (!first) return null
    return { y: first.point.y, distance: first.distance }
  }

  const raycast: StaticCollider['raycast'] = (ray, far = 60) => {
    const first = bvh.raycastFirst(ray, THREE.DoubleSide, 0, far)
    if (!first) return null
    return { point: first.point.clone(), distance: first.distance }
  }

  const resolveSphere: StaticCollider['resolveSphere'] = (center, radius) => {
    const info = bvh.closestPointToPoint(center, _hit, 0, radius)
    if (!info) return false
    const dist = info.distance
    if (dist >= radius - 1e-5) return false
    if (dist > 1e-6) {
      _push.subVectors(center, info.point).multiplyScalar(1 / dist)
    } else {
      // 球心恰好落在表面上：沿 +Y 推出，避免出现 NaN
      _push.set(0, 1, 0)
    }
    center.addScaledVector(_push, radius - dist + 1e-4)
    return true
  }

  const resolveCapsule: StaticCollider['resolveCapsule'] = (feet, radius, height) => {
    const offsets = [radius, height * 0.5, height - radius]
    let collided = false
    for (let iter = 0; iter < 2; iter++) {
      let iterHit = false
      for (const oy of offsets) {
        _center.set(feet.x, feet.y + oy, feet.z)
        if (resolveSphere(_center, radius)) {
          // 球心推出量换算为脚底位移
          feet.x += _center.x - feet.x
          feet.z += _center.z - feet.z
          feet.y = _center.y - oy
          iterHit = true
          collided = true
        }
      }
      if (!iterHit) break
    }
    return collided
  }

  return {
    triangleCount,
    raycastDown,
    raycast,
    resolveSphere,
    resolveCapsule,
    dispose() {
      merged.dispose()
      // MeshBVH 没有显式 dispose，几何体释放后由其一起回收
    },
  }
}

/** 求一个物体的世界包围盒（用于计算手持距离、落地偏移等） */
export function worldBoxOf(root: THREE.Object3D): THREE.Box3 {
  root.updateMatrixWorld(true)
  return new THREE.Box3().setFromObject(root)
}
