/**
 * ExplodePlan —— 通用「结构分解」方案构建（与渲染引擎解耦的纯几何/节点工具）。
 *
 * 分解方案按以下优先级生成（对任意文物通用）：
 *   1. 命名部件方案：GLB 节点带自定义属性 extras.explode = [x, y, z]（three 坐标，模型单位）时，
 *      直接以该偏移作为部件分解位移——用于多部件装配体（如神舟 22 个命名部件：船壳、骨架、甲板、桅帆……）；
 *   2. 连通部件方案：模型由一个或多个单材质网格构成时，按「三角面 — 焊接顶点」连通性拆分出各独立部件
 *      （青铜缶的器身 / 盖 / 钮 / 铺耳 / 环耳，金叶子的五片叠放薄片……），各部件自整体中心向外分解；
 *   3. 分层方案：部件过多（如岸桥的数百个杆件）时，退回按材质 / 图元网格分组，各组按质心方向外移。
 *
 * 偏移方向均在「模型空间」计算，再换算到部件父节点坐标系；最终由引擎逐帧对 part.position 做插值。
 */
import * as THREE from 'three'

/** 一个可分解部件：obj 的初始局部位置 base + 分解满位移 offset */
export interface ExplodePart {
  obj: THREE.Object3D
  base: THREE.Vector3
  offset: THREE.Vector3
}

const WELD_SCALE = 1e4
/** 单网格超过该三角面数时不做连通拆分，避免加载 / 首次分解卡顿 */
const MAX_SPLIT_TRIS = 60000
/** 连通部件方案允许的最大部件数（超过则改用分层方案，避免数百个独立网格拖慢渲染） */
const MAX_COMPONENT_PARTS = 48
/** 参与连通拆分的属性（其余未知属性不复制） */
const COPY_ATTRS = new Set(['position', 'normal', 'uv', 'uv1', 'uv2', 'tangent', 'color'])

function isGlowShell(obj: THREE.Object3D): boolean {
  return Boolean((obj.userData as { isRimGlow?: boolean }).isRimGlow)
}

function readComponent(attr: THREE.BufferAttribute | THREE.InterleavedBufferAttribute, index: number, comp: number): number {
  switch (comp) {
    case 0:
      return attr.getX(index)
    case 1:
      return attr.getY(index)
    case 2:
      return attr.getZ(index)
    default:
      return attr.getW(index)
  }
}

/**
 * 按连通性把一个网格几何体拆分为若干独立部件几何体（焊接重复顶点后做并查集）。
 * 返回 null 表示不适用（无 position / 面数超限）；返回长度为 1 的数组表示整体连通（无拆分价值）。
 */
export function splitGeometryComponents(geom: THREE.BufferGeometry): THREE.BufferGeometry[] | null {
  const pos = geom.getAttribute('position') as THREE.BufferAttribute | THREE.InterleavedBufferAttribute | undefined
  if (!pos || pos.count < 3) return null
  const index = geom.getIndex()
  const triCount = index ? Math.floor(index.count / 3) : Math.floor(pos.count / 3)
  if (triCount < 1 || triCount > MAX_SPLIT_TRIS) return null

  const vCount = pos.count
  // 1. 位置量化焊接：重合顶点映射到同一焊接编号
  const weld = new Int32Array(vCount)
  const weldMap = new Map<string, number>()
  let welded = 0
  for (let i = 0; i < vCount; i++) {
    const k = `${Math.round(pos.getX(i) * WELD_SCALE)}|${Math.round(pos.getY(i) * WELD_SCALE)}|${Math.round(pos.getZ(i) * WELD_SCALE)}`
    let id = weldMap.get(k)
    if (id === undefined) {
      id = welded++
      weldMap.set(k, id)
    }
    weld[i] = id
  }
  if (welded < 3) return null

  // 2. 并查集：每个三角形的三个顶点共属同一连通部件
  const parent = new Int32Array(welded)
  for (let i = 0; i < welded; i++) parent[i] = i
  const find = (x: number): number => {
    let r = x
    while (parent[r] !== r) r = parent[r]
    while (parent[x] !== r) {
      const next = parent[x]
      parent[x] = r
      x = next
    }
    return r
  }
  const union = (a: number, b: number): void => {
    const ra = find(a)
    const rb = find(b)
    if (ra !== rb) parent[rb] = ra
  }
  const triVertex = (tri: number, corner: number): number =>
    index ? index.getX(tri * 3 + corner) : tri * 3 + corner
  for (let t = 0; t < triCount; t++) {
    const a = weld[triVertex(t, 0)]
    const b = weld[triVertex(t, 1)]
    const c = weld[triVertex(t, 2)]
    union(a, b)
    union(a, c)
  }

  // 3. 按根节点归组三角形
  const groups = new Map<number, number[]>()
  for (let t = 0; t < triCount; t++) {
    const r = find(weld[triVertex(t, 0)])
    let list = groups.get(r)
    if (!list) {
      list = []
      groups.set(r, list)
    }
    list.push(t)
  }
  if (groups.size <= 1) return [geom]

  // 4. 为每个部件重建几何体（保留索引，属性按局部重映射复制）
  const attrNames = Object.keys(geom.attributes).filter((name) => COPY_ATTRS.has(name))
  const out: THREE.BufferGeometry[] = []
  for (const tris of groups.values()) {
    const remap = new Map<number, number>()
    const newIndex: number[] = []
    for (const t of tris) {
      for (let c = 0; c < 3; c++) {
        const src = triVertex(t, c)
        let dst = remap.get(src)
        if (dst === undefined) {
          dst = remap.size
          remap.set(src, dst)
        }
        newIndex.push(dst)
      }
    }
    const n = remap.size
    const sub = new THREE.BufferGeometry()
    for (const name of attrNames) {
      const srcAttr = geom.getAttribute(name) as THREE.BufferAttribute | THREE.InterleavedBufferAttribute
      const itemSize = srcAttr.itemSize
      const srcArray = srcAttr.array as unknown as ArrayLike<number>
      const Ctor = (srcArray as unknown as { constructor: new (len: number) => Float32Array }).constructor
      const dstArray = new Ctor(n * itemSize)
      let cursor = 0
      const srcIndices = new Array<number>(n)
      for (const [src, dst] of remap) srcIndices[dst] = src
      for (let i = 0; i < n; i++) {
        const s = srcIndices[i]
        if ((srcAttr as { isInterleavedBufferAttribute?: boolean }).isInterleavedBufferAttribute === true) {
          for (let k = 0; k < itemSize; k++) dstArray[cursor++] = readComponent(srcAttr, s, k)
        } else {
          const base = s * itemSize
          for (let k = 0; k < itemSize; k++) dstArray[cursor++] = srcArray[base + k]
        }
      }
      sub.setAttribute(
        name,
        new THREE.BufferAttribute(dstArray, itemSize, (srcAttr as THREE.BufferAttribute).normalized === true),
      )
    }
    sub.setIndex(newIndex)
    sub.computeBoundingBox()
    sub.computeBoundingSphere()
    out.push(sub)
  }
  return out
}

/** 收集模型下所有可渲染网格（排除边光壳） */
function collectRenderMeshes(model: THREE.Object3D): THREE.Mesh[] {
  const meshes: THREE.Mesh[] = []
  model.traverse((obj) => {
    if ((obj as THREE.Mesh).isMesh && !isGlowShell(obj)) meshes.push(obj as THREE.Mesh)
  })
  return meshes
}

/** 把模型空间中的方向向量换算为 obj 父节点坐标系下的等价向量（忽略缩放） */
function modelDirToParentLocal(obj: THREE.Object3D, model: THREE.Object3D, dir: THREE.Vector3): THREE.Vector3 {
  const parent = obj.parent
  if (!parent) return dir.clone()
  if (parent === model) return dir.clone()
  const qModel = new THREE.Quaternion()
  const qParent = new THREE.Quaternion()
  model.getWorldQuaternion(qModel)
  parent.getWorldQuaternion(qParent)
  const qRel = qParent.invert().multiply(qModel)
  return dir.clone().applyQuaternion(qRel)
}

/** 网格在模型空间中的几何中心（本地包围盒中心经模型逆矩阵变换） */
function meshCenterInModel(mesh: THREE.Mesh, model: THREE.Object3D, modelInv: THREE.Matrix4, tmp: THREE.Matrix4): THREE.Vector3 {
  if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox()
  const c = mesh.geometry.boundingBox!.getCenter(new THREE.Vector3())
  tmp.multiplyMatrices(modelInv, mesh.matrixWorld)
  return c.applyMatrix4(tmp)
}

/** 模型空间内的确定性伪方向：按序号用黄金角在水平面铺开并带少量抬升 */
function fallbackDirection(index: number): THREE.Vector3 {
  const a = index * 2.399963229728653
  return new THREE.Vector3(Math.cos(a), 0.3, Math.sin(a)).normalize()
}

/**
 * 为一组部件（网格）计算从整体中心向外的分解位移。
 * 若各部件中心近似排成一条直线（如叠放的金叶子薄片），改用沿该轴的线性展开，避免中间部件方向抖动。
 */
function planRadialOffsets(parts: THREE.Mesh[], model: THREE.Object3D): ExplodePart[] {
  model.updateMatrixWorld(true)
  const modelInv = new THREE.Matrix4().copy(model.matrixWorld).invert()
  const tmp = new THREE.Matrix4()

  const box = new THREE.Box3()
  const centers: THREE.Vector3[] = []
  for (const mesh of parts) {
    if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox()
    const c = meshCenterInModel(mesh, model, modelInv, tmp)
    centers.push(c)
    const b = mesh.geometry.boundingBox!.clone().applyMatrix4(tmp.multiplyMatrices(modelInv, mesh.matrixWorld))
    box.union(b)
  }
  const center = box.getCenter(new THREE.Vector3())
  const size = box.getSize(new THREE.Vector3())
  const radius = Math.max(0.5 * size.length(), 1e-3)

  // 判断是否近似一维堆叠（排序后沿主轴的跨度远大于其余两轴）
  let axis = 0
  if (size.y > size.x && size.y >= size.z) axis = 1
  else if (size.z > size.x && size.z > size.y) axis = 2
  const spans = [size.x, size.y, size.z]
  const sorted = [...spans].sort((a, b) => b - a)
  const stack = parts.length >= 3 && sorted[1] < sorted[0] * 0.32

  const partsOut: ExplodePart[] = []
  if (stack) {
    let minP = Infinity
    let maxP = -Infinity
    for (const c of centers) {
      const p = axis === 0 ? c.x : axis === 1 ? c.y : c.z
      minP = Math.min(minP, p)
      maxP = Math.max(maxP, p)
    }
    const mid = (minP + maxP) / 2
    const half = Math.max((maxP - minP) / 2, 1e-4)
    const axisVec = new THREE.Vector3(axis === 0 ? 1 : 0, axis === 1 ? 1 : 0, axis === 2 ? 1 : 0)
    parts.forEach((mesh, i) => {
      const c = centers[i]
      const p = axis === 0 ? c.x : axis === 1 ? c.y : c.z
      const dir = axisVec.clone().multiplyScalar((p - mid) / half)
      // 垂直于堆叠轴的微小错位：让同一位置的叠层（如金叶子正面 / 背面）略微错开
      const perp = c.clone().sub(center)
      perp.addScaledVector(axisVec, -perp.dot(axisVec))
      if (perp.length() > radius * 0.012) dir.addScaledVector(perp.normalize(), 0.32)
      const offsetModel = dir.multiplyScalar(radius * 0.9)
      partsOut.push({
        obj: mesh,
        base: mesh.position.clone(),
        offset: modelDirToParentLocal(mesh, model, offsetModel),
      })
    })
    return partsOut
  }

  parts.forEach((mesh, i) => {
    const c = centers[i]
    const d = c.clone().sub(center)
    const m = d.length()
    const dir = m > radius * 0.05 ? d.multiplyScalar(1 / m) : fallbackDirection(i)
    const amp = radius * (0.4 + 0.35 * Math.min(1, m / radius))
    partsOut.push({
      obj: mesh,
      base: mesh.position.clone(),
      offset: modelDirToParentLocal(mesh, model, dir.multiplyScalar(amp)),
    })
  })
  return partsOut
}

/**
 * 构建一件文物的分解方案。
 * @param model 文物原始模型根节点（gltf.scene，已挂在文物 root 下、世界矩阵已更新）
 * @param commit 把拆分出的部件几何体落成真实子网格（由引擎克隆边光壳、登记可拾取对象）；返回新网格或 null
 */
export function buildExplodePlan(
  model: THREE.Object3D,
  commit: (mesh: THREE.Mesh, pieces: THREE.BufferGeometry[]) => THREE.Mesh[] | null,
): ExplodePart[] | null {
  model.updateMatrixWorld(true)

  // ---------- 方案 1：GLB 节点自带 extras.explode ----------
  const extrasParts: ExplodePart[] = []
  const qModel = new THREE.Quaternion()
  model.getWorldQuaternion(qModel)
  model.traverse((obj) => {
    const ex = (obj.userData as { explode?: unknown }).explode
    if (!Array.isArray(ex) || ex.length < 3) return
    const v = new THREE.Vector3(Number(ex[0]) || 0, Number(ex[1]) || 0, Number(ex[2]) || 0)
    if (v.lengthSq() < 1e-8) return
    extrasParts.push({ obj, base: obj.position.clone(), offset: modelDirToParentLocal(obj, model, v) })
  })
  if (extrasParts.length > 0) return extrasParts

  // ---------- 方案 2 / 3：按连通部件拆分，或按材质 / 图元网格分组 ----------
  const meshes = collectRenderMeshes(model)
  if (meshes.length === 0) return null

  // 先尝试为每个网格计算连通部件（不修改场景）
  const splitGeos: Array<THREE.BufferGeometry[] | null> = meshes.map((mesh) =>
    Array.isArray(mesh.material) ? null : splitGeometryComponents(mesh.geometry),
  )
  const totalComps = splitGeos.reduce((n, g) => n + (g ? g.length : 0), 0)
  const allSplittable = splitGeos.every((g) => g !== null && g.length > 0)

  let partMeshes: THREE.Mesh[] = []
  if (allSplittable && totalComps >= 3 && totalComps <= MAX_COMPONENT_PARTS) {
    // 连通部件方案：把每个网格拆成独立子网格（部件位置由几何中心自动推导）
    for (let i = 0; i < meshes.length; i++) {
      const pieces = splitGeos[i]!
      const created = commit(meshes[i], pieces)
      if (!created || created.length === 0) return null
      partMeshes.push(...created)
    }
  } else if (meshes.length === 2) {
    // 仅两个部件且无法再拆（例如正反两片）：也可分解
    partMeshes = meshes
  } else if (meshes.length >= 2) {
    // 分层方案：按材质 / 图元网格分组
    partMeshes = meshes
  } else {
    return null
  }

  if (partMeshes.length < 2) return null
  return planRadialOffsets(partMeshes, model)
}
