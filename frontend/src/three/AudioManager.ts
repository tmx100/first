/**
 * 语音管理：展厅引导语音 + 文物讲解语音两条通道。
 *
 * 规则：
 *   1. 同一时刻只播放一条讲解语音；播放讲解时自动暂停引导语音，讲解结束后恢复引导；
 *   2. 浏览器自动播放策略：必须在用户手势（点击“进入展厅”）中调用 play()，
 *      若被拒绝，通过 onGuideBlocked 通知界面显示“点击播放语音”；
 *   3. 音量 / 静音状态持久化到 localStorage，刷新后保持。
 */
export interface AudioState {
  /** 是否配置了音源 */
  available: boolean
  /** 是否正在播放 */
  playing: boolean
  /** 当前进度（秒） */
  currentTime: number
  /** 总时长（秒），优先取后端记录值，其次取浏览器解析值 */
  duration: number
}

const VOLUME_KEY = 'srh_volume'
const MUTED_KEY = 'srh_muted'

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v))
}

export class AudioManager {
  private readonly guide = new Audio()
  private readonly narration = new Audio()
  private guideUrl: string | null = null
  private guideDuration = 0
  private narrationId: number | null = null
  private narrationDuration = 0
  private guideResumeAfterNarration = false
  private _volume = 0.8
  private _muted = false

  /** 引导语音被浏览器拦截自动播放时触发 */
  onGuideBlocked?: () => void
  /** 讲解语音自然播完时触发（界面据此收起“播放中”状态） */
  onNarrationEnded?: () => void

  constructor() {
    for (const el of [this.guide, this.narration]) {
      el.preload = 'auto'
      el.crossOrigin = 'anonymous'
    }
    try {
      const v = Number(localStorage.getItem(VOLUME_KEY))
      if (Number.isFinite(v) && v >= 0 && v <= 1) this._volume = v
      this._muted = localStorage.getItem(MUTED_KEY) === '1'
    } catch {
      /* localStorage 不可用时使用默认值 */
    }
    this.applyVolume()

    this.narration.addEventListener('ended', () => {
      this.narrationId = null
      if (this.guideResumeAfterNarration) {
        this.guideResumeAfterNarration = false
        void this.playGuide(false)
      }
      this.onNarrationEnded?.()
    })
  }

  // ------------------------------ 音量 ------------------------------
  get volume(): number {
    return this._volume
  }

  get muted(): boolean {
    return this._muted
  }

  private applyVolume(): void {
    const effective = this._muted ? 0 : this._volume
    this.guide.volume = effective
    this.narration.volume = effective
  }

  private persist(): void {
    try {
      localStorage.setItem(VOLUME_KEY, String(this._volume))
      localStorage.setItem(MUTED_KEY, this._muted ? '1' : '0')
    } catch {
      /* 忽略隐私模式下的写入失败 */
    }
  }

  setVolume(value: number): void {
    this._volume = clamp01(value)
    this.applyVolume()
    this.persist()
  }

  setMuted(muted: boolean): void {
    this._muted = muted
    this.applyVolume()
    this.persist()
  }

  toggleMute(): boolean {
    this.setMuted(!this._muted)
    return this._muted
  }

  // ------------------------------ 引导语音 ------------------------------
  setGuide(url: string | null, durationSec = 0): void {
    this.guide.pause()
    this.guideUrl = url
    this.guideDuration = durationSec
    this.guideResumeAfterNarration = false
    if (url) {
      if (this.guide.src !== new URL(url, window.location.href).href) {
        this.guide.src = url
        this.guide.load()
      }
    } else {
      this.guide.removeAttribute('src')
    }
  }

  /** 播放引导语音；restart=true 从头播放。返回是否成功开始播放 */
  async playGuide(restart = true): Promise<boolean> {
    if (!this.guideUrl) return false
    // 讲解语音播放中不抢通道
    if (!this.narration.paused) {
      this.guideResumeAfterNarration = true
      return false
    }
    if (restart) {
      try {
        this.guide.currentTime = 0
      } catch {
        /* 尚未加载出元数据时忽略 */
      }
    }
    try {
      await this.guide.play()
      return true
    } catch {
      this.onGuideBlocked?.()
      return false
    }
  }

  pauseGuide(): void {
    this.guide.pause()
    this.guideResumeAfterNarration = false
  }

  async toggleGuide(): Promise<boolean> {
    if (!this.guideUrl) return false
    if (this.narration.paused) {
      if (this.guide.paused) return this.playGuide(false)
      this.pauseGuide()
      return false
    }
    // 讲解进行中：暂停讲解并回到引导
    this.stopNarration(true)
    return false
  }

  guideState(): AudioState {
    const d = this.guide.duration
    return {
      available: Boolean(this.guideUrl),
      playing: Boolean(this.guideUrl) && !this.guide.paused && !this.guide.ended,
      currentTime: Number.isFinite(this.guide.currentTime) ? this.guide.currentTime : 0,
      duration: Number.isFinite(d) && d > 0 ? d : this.guideDuration,
    }
  }

  // ------------------------------ 讲解语音 ------------------------------
  get currentNarrationId(): number | null {
    return this.narrationId
  }

  /** 播放某件文物的讲解语音（会暂停引导，播完后自动恢复） */
  async playNarration(artifactId: number, url: string, durationSec = 0): Promise<boolean> {
    const wasPlayingGuide = this.guideUrl !== null && !this.guide.paused && !this.guide.ended
    this.guideResumeAfterNarration = wasPlayingGuide || this.guideResumeAfterNarration
    this.guide.pause()

    this.narrationId = artifactId
    this.narrationDuration = durationSec
    if (this.narration.src !== new URL(url, window.location.href).href) {
      this.narration.src = url
      this.narration.load()
    }
    try {
      this.narration.currentTime = 0
    } catch {
      /* 忽略 */
    }
    try {
      await this.narration.play()
      return true
    } catch {
      this.narrationId = null
      return false
    }
  }

  async resumeNarration(): Promise<boolean> {
    if (this.narrationId === null) return false
    try {
      await this.narration.play()
      return true
    } catch {
      return false
    }
  }

  pauseNarration(): void {
    this.narration.pause()
  }

  /** 停止讲解并清空当前讲解状态；resumeGuide=true 时恢复之前被暂停的引导语音 */
  stopNarration(resumeGuide = true): void {
    this.narration.pause()
    try {
      this.narration.currentTime = 0
    } catch {
      /* 忽略 */
    }
    this.narrationId = null
    if (resumeGuide && this.guideResumeAfterNarration) {
      this.guideResumeAfterNarration = false
      if (this.guideUrl) void this.playGuide(false)
    }
  }

  /** 切换讲解语音的播放 / 暂停（当前讲解必须存在） */
  async toggleNarration(): Promise<void> {
    if (this.narrationId === null) return
    if (this.narration.paused) await this.resumeNarration()
    else this.pauseNarration()
  }

  narrationState(): AudioState {
    const d = this.narration.duration
    return {
      available: this.narrationId !== null,
      playing: this.narrationId !== null && !this.narration.paused && !this.narration.ended,
      currentTime: Number.isFinite(this.narration.currentTime) ? this.narration.currentTime : 0,
      duration: Number.isFinite(d) && d > 0 ? d : this.narrationDuration,
    }
  }

  dispose(): void {
    this.guide.pause()
    this.narration.pause()
    this.guide.removeAttribute('src')
    this.narration.removeAttribute('src')
    this.guide.load()
    this.narration.load()
    this.onGuideBlocked = undefined
    this.onNarrationEnded = undefined
  }
}
