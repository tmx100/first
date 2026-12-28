/**
 * GLB 资源加载器：带缓存、带聚合进度。
 * 仅负责把 URL 变成可用的 THREE 资源，不关心业务含义。
 */
import * as THREE from 'three'
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js'

export interface LoadTask {
  url: string
  /** 进度权重，默认 1；大文件（如展厅）可以给更高权重 */
  weight?: number
}

export type ProgressHandler = (ratio: number) => void

export class AssetLoader {
  private readonly manager: THREE.LoadingManager
  private readonly loader: GLTFLoader
  private readonly dracoLoader: DRACOLoader
  private readonly cache = new Map<string, Promise<GLTF>>()

  constructor() {
    this.manager = new THREE.LoadingManager()
    this.loader = new GLTFLoader(this.manager)
    // Rooswijk 沉船三维扫描模型使用 KHR_draco_mesh_compression，必须注册本地解码器
    this.dracoLoader = new DRACOLoader(this.manager)
    this.dracoLoader.setDecoderPath('/static/draco/')
    this.loader.setDRACOLoader(this.dracoLoader)
  }

  dispose(): void {
    this.dracoLoader.dispose()
    this.cache.clear()
  }

  /** 加载单个 GLB（同 URL 只请求一次，返回同一份 gltf 对象；调用方需要自行 clone 场景） */
  loadGLB(url: string, onProgress?: ProgressHandler): Promise<GLTF> {
    const cached = this.cache.get(url)
    if (cached) {
      onProgress?.(1)
      return cached
    }
    const promise = new Promise<GLTF>((resolve, reject) => {
      this.loader.load(
        url,
        (gltf) => resolve(gltf),
        (event) => {
          if (event.lengthComputable && event.total > 0) {
            onProgress?.(Math.min(1, event.loaded / event.total))
          }
        },
        (error) => {
          this.cache.delete(url)
          reject(new Error(`模型加载失败：${url}（${(error as Error)?.message || '网络错误'}）`))
        },
      )
    })
    this.cache.set(url, promise)
    return promise
  }

  /**
   * 批量加载：按权重汇总各文件的下载进度，onProgress 始终回调 0~1。
   * 某个文件失败不会中断其它文件，结果数组中对应位置为 null。
   */
  async loadBatch(tasks: LoadTask[], onProgress?: ProgressHandler): Promise<Array<GLTF | null>> {
    if (tasks.length === 0) {
      onProgress?.(1)
      return []
    }
    const weights = tasks.map((t) => t.weight ?? 1)
    const totalWeight = weights.reduce((a, b) => a + b, 0)
    const fractions = tasks.map(() => 0)
    const emit = () => {
      const done = tasks.reduce((sum, _t, i) => sum + weights[i] * fractions[i], 0)
      onProgress?.(Math.min(1, done / totalWeight))
    }
    emit()
    const results = await Promise.all(
      tasks.map(async (task, i) => {
        try {
          const gltf = await this.loadGLB(task.url, (p) => {
            // 未完成前最多计 0.95，完成后再补到 1，避免进度条卡在 100% 等待解析
            fractions[i] = Math.min(0.95, p)
            emit()
          })
          fractions[i] = 1
          emit()
          return gltf
        } catch (error) {
          console.warn('[AssetLoader]', error)
          fractions[i] = 1
          emit()
          return null
        }
      }),
    )
    return results
  }
}
