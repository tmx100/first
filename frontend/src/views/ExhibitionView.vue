<template>
  <div
    class="exhibition"
    :class="{ 'is-hovering': hoveredArtifact && !locked && heldId === null && phase === 'exploring', 'is-holding': heldId !== null }"
  >
    <!-- 3D 画布挂载点 -->
    <div ref="stageRef" class="stage"></div>

    <!-- ============ 加载 / 出错遮罩 ============ -->
    <transition name="fade">
      <div v-if="phase === 'loading' || phase === 'error'" class="overlay gate">
        <div class="gate-card glass">
          <div class="gate-logo">
            <div class="ring-loader" :class="{ paused: phase === 'error' }"></div>
          </div>
          <template v-if="phase === 'error'">
            <h2>展厅加载失败</h2>
            <p class="gate-error">{{ errorMsg }}</p>
            <div class="gate-actions">
              <el-button type="primary" size="large" @click="reload">重新加载</el-button>
              <el-button size="large" @click="backToLogin">返回登录页</el-button>
            </div>
          </template>
          <template v-else>
            <p class="eyebrow">ENTERING ORBITAL RELIC HALL</p>
            <h2>正在接入「港通天下 · 海洋文明叙事展厅」</h2>
            <div class="progress-track">
              <div class="progress-fill" :style="{ width: `${Math.round(progress * 100)}%` }"></div>
            </div>
            <p class="gate-sub"><span class="mono">{{ Math.round(progress * 100) }}%</span> · {{ progressLabel }}</p>
          </template>
        </div>
      </div>
    </transition>

    <!-- ============ 顶部 HUD ============ -->
    <header v-show="phase === 'exploring'" class="hud-top">
      <div class="brand-chip glass">
        <svg viewBox="0 0 64 64" width="30" height="30" aria-hidden="true">
          <polygon points="32,5 53,18 55,42 32,59 9,42 11,18" fill="none" stroke="#7fe3ff" stroke-width="3" />
          <polygon points="32,17 44,24 45,39 32,48 19,39 20,24" fill="#46c8ff" opacity="0.9" />
        </svg>
        <div class="brand-text">
          <strong>{{ hallName }}</strong>
          <span class="mono">{{ sceneData?.scene_version || '—' }} · 在线文物 {{ sceneData?.artifacts.length ?? 0 }} 件 · {{ lightingMode === 'exhibition' ? '展陈射灯' : '常规照明' }}</span>
        </div>
      </div>

      <div class="hud-right">
        <div class="user-chip glass">
          <span class="role-tag" :class="{ admin: auth.isAdmin }">{{ auth.isAdmin ? '管理员' : '访客' }}</span>
          <span class="user-name">{{ auth.user?.nickname || auth.user?.username || '访客' }}</span>
        </div>
        <el-button v-if="auth.isAdmin" size="small" type="primary" plain @click="goAdmin">
          <el-icon><Setting /></el-icon><span>管理后台</span>
        </el-button>
        <el-button v-if="xr.supported" size="small" plain @click="toggleXr">
          <el-icon><View /></el-icon><span>{{ xr.presenting ? '退出 VR' : '进入 VR' }}</span>
        </el-button>
        <el-button size="small" plain @click="helpVisible = true">
          <el-icon><QuestionFilled /></el-icon><span>指引</span>
        </el-button>
        <el-button size="small" plain @click="onLogout">
          <el-icon><SwitchButton /></el-icon><span>退出</span>
        </el-button>
      </div>
    </header>

    <!-- ============ 准星（指针锁定时） ============ -->
    <div
      v-show="phase === 'exploring' && locked && heldId === null"
      class="crosshair"
      :class="{ active: hoveredArtifact !== null || switchHovered }"
    >
      <span class="cross-dot"></span>
      <span v-if="hoveredArtifact" class="cross-label glass">{{ hoveredArtifact.name }} · 左键查看</span>
      <span v-else-if="switchHovered" class="cross-label glass">展厅灯光开关 · 左键{{ lightingMode === 'exhibition' ? '恢复基础照明' : '仅留展陈射灯' }}</span>
    </div>

    <!-- ============ 语音被浏览器拦截提示 ============ -->
    <transition name="fade">
      <div v-if="showGuidePrompt" class="guide-prompt glass">
        <el-icon class="prompt-icon"><BellFilled /></el-icon>
        <div class="prompt-text">
          <strong>展厅引导语音尚未播放</strong>
          <span>浏览器要求先有一次点击才能播放声音</span>
        </div>
        <el-button type="primary" size="small" @click="handleEnter">开启语音并进入漫游</el-button>
        <button class="prompt-close" title="暂不播放" @click="dismissGuidePrompt">
          <el-icon><Close /></el-icon>
        </button>
      </div>
    </transition>

    <!-- ============ 画质 / 性能提示（软件渲染或自动降低分辨率时） ============ -->
    <transition name="fade">
      <div v-if="phase === 'exploring' && perfTip" class="perf-tip glass" :class="perfTip.kind">
        <el-icon class="perf-icon"><Cpu /></el-icon>
        <span class="perf-text">{{ perfTip.text }}</span>
        <button class="perf-close" title="关闭提示" @click="dismissPerfTip">
          <el-icon><Close /></el-icon>
        </button>
      </div>
    </transition>

    <!-- ============ 右侧文物信息面板 ============ -->
    <transition name="slide-panel">
      <aside v-if="phase === 'exploring' && selected" class="info-panel glass">
        <div class="info-head">
          <div>
            <p class="eyebrow">{{ selected.code }}</p>
            <h2>{{ selected.name }}</h2>
            <div class="tags">
              <span v-if="selected.era" class="tag era">{{ selected.era }}</span>
              <span v-if="selected.category" class="tag">{{ selected.category }}</span>
              <span v-if="isExplodedSelected" class="tag exploded">已分解</span>
              <span v-if="isFracturedSelected" class="tag danger">已碎裂</span>
            </div>
          </div>
          <button class="icon-btn" title="关闭面板" @click="closePanel">
            <el-icon><Close /></el-icon>
          </button>
        </div>

        <p v-if="selected.summary" class="info-summary">{{ selected.summary }}</p>

        <div class="info-desc">
          <p>{{ selected.description || '暂无详细记载。' }}</p>
        </div>

        <!-- 讲解语音 -->
        <div class="narration">
          <template v-if="selected.audio">
            <button class="play-btn" :title="narrationState.playing ? '暂停讲解' : '播放讲解'" @click="engine?.toggleNarration()">
              <el-icon v-if="narrationState.playing"><VideoPause /></el-icon>
              <el-icon v-else><VideoPlay /></el-icon>
            </button>
            <div class="narration-body">
              <div class="narration-title">
                <span>文物讲解 · {{ selected.audio.name }}</span>
                <span class="mono">{{ fmtTime(narrationTime) }} / {{ fmtTime(narrationDuration || selected.audio.duration_sec) }}</span>
              </div>
              <div class="mini-track">
                <div class="mini-fill" :style="{ width: `${narrationPercent}%` }"></div>
              </div>
            </div>
          </template>
          <p v-else class="no-audio text-faint"><el-icon><Mute /></el-icon> 这件文物暂未配置讲解语音</p>
        </div>

        <!-- 交互按钮 -->
        <div class="info-actions">
          <el-button
            :type="heldId === selected.id ? 'warning' : 'primary'"
            :disabled="isFracturedSelected || !selected.interact.pickable || selected.interact.movable === false"
            @click="engine?.togglePickup()"
          >
            <el-icon><Pointer /></el-icon>
            <span>{{ heldId === selected.id ? '放下 (F)' : '拾取 (F)' }}</span>
          </el-button>
          <el-button
            v-if="canExplodeSelected"
            :type="isExplodedSelected ? 'warning' : 'default'"
            :plain="!isExplodedSelected"
            :disabled="isFracturedSelected"
            @click="engine?.toggleExplodeSelected()"
          >
            <el-icon><Operation /></el-icon>
            <span>{{ isExplodedSelected ? '组合 (E)' : '分解 (E)' }}</span>
          </el-button>
          <el-button type="danger" plain :disabled="isFracturedSelected || !selected.interact.fracturable" @click="engine?.fractureSelected()">
            <el-icon><MagicStick /></el-icon><span>破坏 (B)</span>
          </el-button>
          <el-button plain @click="engine?.resetSelected()">
            <el-icon><RefreshLeft /></el-icon><span>重置 (R)</span>
          </el-button>
        </div>
        <p v-if="selected.interact && (!selected.interact.pickable || selected.interact.movable === false)" class="restricted-note">
          {{
            !selected.interact.pickable
              ? '该文物固定在展台上，不可拾取；仍可点选查看、破坏或重置'
              : selected.interact.fracturable === false
                ? '该文物固定于厅心潮池中，不可拾取或破坏；可按 E 展开结构分解，R 重置，切换选中自动复原'
                : '该文物固定于厅心潮池中，不可拾取；可按 E 展开结构分解，或按 B 破坏、R 重置'
          }}
        </p>
      </aside>
    </transition>

    <!-- ============ 底部操作栏 ============ -->
    <footer v-show="phase === 'exploring'" class="hud-bottom">
      <!-- 引导语音条 -->
      <div class="guide-bar glass" :class="{ unavailable: !guideAvailable }">
        <button class="guide-play" :disabled="!guideAvailable" :title="guideState.playing ? '暂停引导语音' : '播放引导语音'" @click="onToggleGuide">
          <el-icon v-if="guideState.playing"><VideoPause /></el-icon>
          <el-icon v-else><VideoPlay /></el-icon>
        </button>
        <div class="guide-info">
          <div class="guide-line">
            <span class="guide-name"><el-icon><Headset /></el-icon> 展厅引导语音</span>
            <span class="mono guide-time">{{ fmtTime(guideTime) }} / {{ fmtTime(guideDuration) }}</span>
          </div>
          <div class="mini-track">
            <div class="mini-fill warm" :style="{ width: `${guidePercent}%` }"></div>
          </div>
        </div>
        <button class="guide-replay" :disabled="!guideAvailable" title="从头重播引导语音" @click="onReplayGuide">
          <el-icon><RefreshRight /></el-icon>
        </button>
        <div class="volume-box">
          <button class="vol-btn" :title="muted ? '取消静音 (M)' : '静音 (M)'" @click="onToggleMute">
            <el-icon v-if="muted || volume === 0"><Mute /></el-icon>
            <el-icon v-else><Microphone /></el-icon>
          </button>
          <input
            class="volume-slider"
            type="range"
            min="0"
            max="1"
            step="0.01"
            :value="muted ? 0 : volume"
            aria-label="音量"
            @input="onVolumeInput"
          />
        </div>
      </div>

      <!-- 动作条 -->
      <div class="action-bar glass">
        <div class="action-info">
          <template v-if="heldId !== null && selected">
            <span class="action-dot amber"></span>
            <span>正在手持「{{ selected.name }}」：移动鼠标拖动 · 滚轮调远近 · 松开 F 或左键放下</span>
          </template>
          <template v-else-if="selected">
            <span class="action-dot" :class="{ danger: isFracturedSelected }"></span>
            <span>已选中「{{ selected.name }}」{{ isFracturedSelected ? ' · 已碎裂，点击重置恢复原样' : isExplodedSelected ? ' · 已展开结构分解，按 E 组合复原' : '' }}</span>
          </template>
          <template v-else>
            <span class="action-dot dim"></span>
            <span>点击展厅中的文物查看信息与讲解，按 F 可拾取移动</span>
          </template>
        </div>
        <div class="action-buttons">
          <button class="hud-btn" :disabled="!selected || isFracturedSelected || selected.interact.movable === false" @click="engine?.togglePickup()">
            <kbd>F</kbd><span>{{ heldId !== null ? '放下' : '拾取' }}</span>
          </button>
          <button
            v-if="canExplodeSelected"
            class="hud-btn"
            :class="{ active: isExplodedSelected }"
            :disabled="isFracturedSelected"
            @click="engine?.toggleExplodeSelected()"
          >
            <kbd>E</kbd><span>{{ isExplodedSelected ? '组合' : '分解' }}</span>
          </button>
          <button class="hud-btn danger" :disabled="!selected || isFracturedSelected || selected.interact.fracturable === false" @click="engine?.fractureSelected()">
            <kbd>B</kbd><span>破坏</span>
          </button>
          <button class="hud-btn" :disabled="!selected && !anyChanged" @click="engine?.resetSelected()">
            <kbd>R</kbd><span>重置</span>
          </button>
        </div>
      </div>
    </footer>

    <!-- ============ 左下角操作提示 ============ -->
    <div v-show="phase === 'exploring'" class="control-hint glass-soft">
      <template v-if="xr.presenting">VR 模式：手柄摇杆移动 · 扳机选中文物</template>
      <template v-else-if="heldId !== null">手持模式：移动鼠标拖动文物 · 滚轮调节远近 · 松开 <kbd>F</kbd> 或点击左键放下</template>
      <template v-else-if="locked"><kbd>WASD</kbd> 移动 · <kbd>Shift</kbd> 加速 · 鼠标转向 · 左键查看文物 · <kbd>F</kbd> 拾取 · <kbd>E</kbd> 分解 · <kbd>Esc</kbd> 释放鼠标</template>
      <template v-else><kbd>WASD</kbd> 移动 · 点击文物查看 · <kbd>F</kbd> 拾取 · <kbd>E</kbd> 结构分解 · 入口墙面的灯光开关可切换展陈射灯</template>
    </div>

    <!-- ============ 提示消息 ============ -->
    <div class="toasts">
      <transition-group name="toast">
        <div v-for="t in toasts" :key="t.id" class="toast glass" :class="t.type">
          <span class="toast-dot"></span>
          <span>{{ t.text }}</span>
        </div>
      </transition-group>
    </div>

    <!-- ============ 参观指南 ============ -->
    <el-dialog v-model="helpVisible" title="参观指南 · 港通天下" width="580px" append-to-body>
      <div class="help-grid">
        <div class="help-row"><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd><span>前后左右移动（方向键同样可用），<kbd>Shift</kbd> 加速</span></div>
        <div class="help-row"><kbd>鼠标</kbd><span>点击画面锁定鼠标自由转向；按 <kbd>Esc</kbd> 释放鼠标以点击按钮</span></div>
        <div class="help-row"><kbd>左键</kbd><span>点击文物：弹出信息面板并播放讲解语音；未锁定鼠标时点击空白处取消选中</span></div>
        <div class="help-row"><kbd>F</kbd><span>按下拾取选中文物，按住期间移动鼠标拖动、滚轮调节远近，<strong>松开 F 即放下</strong>（也可点击左键或按钮放下）</span></div>
        <div class="help-row"><kbd>E</kbd><span>结构分解 / 组合选中文物：展开查看总体结构（神舟的分层船壳、骨架、甲板、舱室、桅帆；青铜缶的器身、器盖、铺耳、环耳；金叶子的叠片；岸桥的各层构件），再次按下组合复原；切换或取消选中也会自动复原</span></div>
        <div class="help-row"><kbd>B</kbd><span>破坏选中文物：碎裂成多块并飞散落地（预切碎片 / Voronoi 实时碎裂）</span></div>
        <div class="help-row"><kbd>R</kbd><span>重置选中文物（未选中时重置全部）：恢复完整模型、组合状态与初始位置</span></div>
        <div class="help-row"><kbd>开关</kbd><span>入口主墙右侧（导览屏旁）的“展厅灯光”开关：按下关闭基础照明，只留掠射浮雕墙与文物的暖色展陈射灯；再次按下恢复常规照明</span></div>
        <div class="help-row"><kbd>M</kbd><span>静音 / 恢复声音；引导语音与讲解语音互不重叠</span></div>
        <div class="help-row"><kbd>VR</kbd><span>设备支持 WebXR 时可点击右上角“进入 VR”，使用头显与手柄参观（需 HTTPS 或 localhost）</span></div>
      </div>
      <p class="help-foot text-faint">讲解语音播放时会自动暂停引导语音，讲解结束后恢复。</p>
      <template #footer>
        <el-button type="primary" @click="helpVisible = false">我知道了</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
/**
 * 3D 展厅页面：只负责“界面 + 生命周期”，所有 3D 逻辑都在 src/three/MuseumEngine 中。
 * 数据流：exhibitionApi.scene() → MuseumEngine.load() → 回调更新 Vue 响应式状态；
 * 语音进度通过 200ms 轮询 AudioManager 状态刷新（比逐帧回调更省心）。
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  BellFilled,
  Close,
  Cpu,
  Headset,
  MagicStick,
  Microphone,
  Mute,
  Operation,
  Pointer,
  QuestionFilled,
  RefreshLeft,
  RefreshRight,
  Setting,
  SwitchButton,
  VideoPause,
  VideoPlay,
  View,
} from '@element-plus/icons-vue'
import { exhibitionApi } from '../api'
import { useAuthStore } from '../stores/auth'
import type { ArtifactInfo, SceneData } from '../types'
import { MuseumEngine } from '../three/MuseumEngine'
import type { EngineCallbacks, LightingMode, PerfInfo, ToastType, XrState } from '../three/types'

type Phase = 'loading' | 'ready' | 'exploring' | 'error'

interface ToastItem {
  id: number
  text: string
  type: ToastType
}

const router = useRouter()
const auth = useAuthStore()

// ------------------------------ 页面状态 ------------------------------
const stageRef = ref<HTMLElement | null>(null)
const phase = ref<Phase>('loading')
const progress = ref(0)
const progressLabel = ref('正在准备展厅…')
const errorMsg = ref('')
const sceneData = ref<SceneData | null>(null)

const selected = ref<ArtifactInfo | null>(null)
const hoveredId = ref<number | null>(null)
const heldId = ref<number | null>(null)
const fracturedIds = ref<number[]>([])
/** 处于结构分解态（已展开）的文物 id 列表 */
const explodedIds = ref<number[]>([])
const locked = ref(false)
const guideBlocked = ref(false)
const helpVisible = ref(false)
/** 展厅照明模式：常规暖光 / 仅展陈射灯（由墙面灯光开关切换） */
const lightingMode = ref<LightingMode>('normal')
/** 准星是否指向墙面灯光开关 */
const switchHovered = ref(false)
const toasts = ref<ToastItem[]>([])
/** 画质提示：检测到软件渲染（未开硬件加速）或自动降低分辨率时显示，可手动关闭 */
const perfTip = ref<{ kind: 'software' | 'scaled'; text: string } | null>(null)
let perfTipDismissed = false

const xr = reactive<XrState>({ supported: false, presenting: false })

// 语音状态（轮询刷新）
const guideState = reactive({ available: false, playing: false, currentTime: 0, duration: 0 })
const narrationState = reactive({ available: false, playing: false, currentTime: 0, duration: 0 })
const volume = ref(0.8)
const muted = ref(false)

let engine: MuseumEngine | null = null
let pollTimer: number | null = null
let toastSeq = 0
let unmounted = false
const toastTimers = new Map<number, number>()

// ------------------------------ 计算属性 ------------------------------
const hallName = computed(() => sceneData.value?.hall.name || '港通天下 · 海洋文明叙事展厅')
const guideAvailable = computed(() => Boolean(sceneData.value?.hall_guide) && guideState.available)
const hoveredArtifact = computed<ArtifactInfo | null>(() => {
  if (hoveredId.value === null) return null
  return sceneData.value?.artifacts.find((a) => a.id === hoveredId.value) ?? null
})
const isFracturedSelected = computed(() => Boolean(selected.value && fracturedIds.value.includes(selected.value.id)))
const isExplodedSelected = computed(() => Boolean(selected.value && explodedIds.value.includes(selected.value.id)))
/** 当前选中文物是否开放结构分解（管理端可将单件文物设为不可分解） */
const canExplodeSelected = computed(() => Boolean(selected.value && selected.value.interact.explodable !== false))
const anyChanged = computed(
  () => fracturedIds.value.length > 0 || explodedIds.value.length > 0 || Boolean(selected.value && heldId.value !== null),
)
const guideTime = computed(() => (guideState.playing || guideState.currentTime > 0 ? guideState.currentTime : 0))
const guideDuration = computed(() => guideState.duration || sceneData.value?.hall_guide?.duration_sec || 0)
const guidePercent = computed(() => (guideDuration.value > 0 ? Math.min(100, (guideTime.value / guideDuration.value) * 100) : 0))
const narrationTime = computed(() => narrationState.currentTime)
const narrationDuration = computed(() => narrationState.duration || selected.value?.audio?.duration_sec || 0)
const narrationPercent = computed(() => (narrationDuration.value > 0 ? Math.min(100, (narrationTime.value / narrationDuration.value) * 100) : 0))
const showGuidePrompt = computed(
  () =>
    phase.value === 'exploring' &&
    !xr.presenting &&
    guideBlocked.value &&
    !guideState.playing &&
    !narrationState.playing,
)

function fmtTime(seconds: number): string {
  const s = Number.isFinite(seconds) && seconds > 0 ? seconds : 0
  const m = Math.floor(s / 60)
  const r = Math.floor(s % 60)
  return `${m}:${r.toString().padStart(2, '0')}`
}

// ------------------------------ Toast ------------------------------
function pushToast(text: string, type: ToastType = 'info') {
  const id = ++toastSeq
  // 相同文案只保留最新一条，避免刷屏
  const existing = toasts.value.find((t) => t.text === text)
  if (existing) {
    window.clearTimeout(toastTimers.get(existing.id))
    toastTimers.delete(existing.id)
    toasts.value = toasts.value.filter((t) => t.id !== existing.id)
  }
  toasts.value = [...toasts.value.slice(-3), { id, text, type }]
  const timer = window.setTimeout(() => {
    toasts.value = toasts.value.filter((t) => t.id !== id)
    toastTimers.delete(id)
  }, 3600)
  toastTimers.set(id, timer)
}

// ------------------------------ 语音状态轮询 ------------------------------
function syncAudio() {
  const mgr = engine?.audioManager
  if (!mgr) return
  const g = mgr.guideState()
  Object.assign(guideState, g)
  const n = mgr.narrationState()
  Object.assign(narrationState, n)
  volume.value = mgr.volume
  muted.value = mgr.muted
  if (g.playing) guideBlocked.value = false
}

// ------------------------------ 引擎回调 ------------------------------
const callbacks: EngineCallbacks = {
  onLoadProgress: (ratio, label) => {
    progress.value = ratio
    progressLabel.value = label
  },
  onReady: () => {
    if (unmounted) return
    phase.value = 'exploring'
    syncAudio()
    // 场景加载完成：立即尝试自动播放展厅引导语音；被浏览器拦截时界面弹出“开启语音”提示
    void engine?.autoStartGuide().then((ok) => {
      if (!ok) guideBlocked.value = true
    })
  },
  onError: (message) => {
    phase.value = 'error'
    errorMsg.value = message
  },
  onHoverChange: (id) => {
    hoveredId.value = id
  },
  onSelectChange: (info) => {
    selected.value = info
    if (info && heldId.value === null) syncAudio()
  },
  onHoldChange: (id) => {
    heldId.value = id
  },
  onFractureChange: (id, fractured) => {
    if (fractured) {
      if (!fracturedIds.value.includes(id)) fracturedIds.value = [...fracturedIds.value, id]
    } else {
      fracturedIds.value = fracturedIds.value.filter((x) => x !== id)
    }
  },
  onExplodeChange: (id, exploded) => {
    if (exploded) {
      if (!explodedIds.value.includes(id)) explodedIds.value = [...explodedIds.value, id]
    } else {
      explodedIds.value = explodedIds.value.filter((x) => x !== id)
    }
  },
  onLockChange: (value) => {
    locked.value = value
  },
  onGuideBlocked: () => {
    guideBlocked.value = true
  },
  onNarrationEnded: () => {
    syncAudio()
  },
  onXrChange: (state) => {
    xr.supported = state.supported
    xr.presenting = state.presenting
  },
  onToast: (message, type) => pushToast(message, type),
  onLightingChange: (mode) => {
    lightingMode.value = mode
    pushToast(
      mode === 'exhibition'
        ? '已按下展厅灯光开关：基础照明关闭，只留掠射浮雕与文物的展陈射灯'
        : '已恢复展厅基础照明',
      'info',
    )
  },
  onSwitchHoverChange: (hovered) => {
    switchHovered.value = hovered
  },
  onPerfChange: (info: PerfInfo) => handlePerfChange(info),
}

/** 渲染性能回调：软件渲染 → 提示开启硬件加速；帧率不足自动降分辨率 → 给出说明 */
function handlePerfChange(info: PerfInfo) {
  if (perfTipDismissed) return
  if (info.software) {
    perfTip.value = {
      kind: 'software',
      text: `检测到浏览器正在使用软件渲染（未启用 GPU 硬件加速），已自动切换为流畅画质。若仍不够流畅，请在浏览器设置中开启“使用硬件加速”并重启浏览器。`,
    }
    return
  }
  if (info.scale < 0.9 && !perfTip.value) {
    perfTip.value = {
      kind: 'scaled',
      text: `当前画面渲染压力较大，已自动降低渲染分辨率至 ${Math.round(info.scale * 100)}% 以保持流畅；缩小展厅窗口或关闭其他占用显卡的标签页后，清晰度会自动逐步回升。`,
    }
  }
}

function dismissPerfTip() {
  perfTipDismissed = true
  perfTip.value = null
}

// ------------------------------ 初始化 / 销毁 ------------------------------
async function boot() {
  phase.value = 'loading'
  progress.value = 0
  errorMsg.value = ''
  try {
    const data = await exhibitionApi.scene()
    if (unmounted) return
    sceneData.value = data
    if (!stageRef.value) throw new Error('画布容器未就绪')

    engine?.dispose()
    engine = new MuseumEngine({ container: stageRef.value, callbacks })
    syncAudio()
    await engine.load(data)
  } catch (error) {
    if (unmounted) return
    phase.value = 'error'
    errorMsg.value = (error as Error).message || '未知错误'
  }
}

function reload() {
  void boot()
}

function backToLogin() {
  void router.push('/login')
}

onMounted(() => {
  void boot()
  // 语音进度与按钮状态：200ms 轮询足够顺滑且开销极低
  pollTimer = window.setInterval(syncAudio, 200)
  auth.fetchMe().catch(() => undefined)
})

onBeforeUnmount(() => {
  unmounted = true
  if (pollTimer !== null) window.clearInterval(pollTimer)
  toastTimers.forEach((t) => window.clearTimeout(t))
  toastTimers.clear()
  engine?.dispose()
  engine = null
})

// ------------------------------ 界面操作 ------------------------------
async function handleEnter() {
  guideBlocked.value = false
  await engine?.enter()
  syncAudio()
}

function dismissGuidePrompt() {
  guideBlocked.value = false
}

async function onToggleGuide() {
  await engine?.toggleGuide()
  syncAudio()
}

async function onReplayGuide() {
  await engine?.replayGuide()
  syncAudio()
}

function onVolumeInput(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  engine?.audioManager.setVolume(value)
  if (value > 0 && engine?.audioManager.muted) engine.audioManager.setMuted(false)
  syncAudio()
}

function onToggleMute() {
  engine?.toggleMute()
  syncAudio()
}

function closePanel() {
  engine?.selectArtifact(null)
}

function toggleXr() {
  void engine?.toggleXr()
}

function goAdmin() {
  void router.push('/admin')
}

async function onLogout() {
  try {
    await ElMessageBox.confirm('确定要退出登录并离开展厅吗？', '退出登录', {
      confirmButtonText: '退出',
      cancelButtonText: '继续参观',
      type: 'warning',
    })
  } catch {
    return
  }
  engine?.dispose()
  engine = null
  auth.clear()
  ElMessage.success('已退出登录')
  await router.replace('/login')
}
</script>

<style scoped>
.exhibition {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: #03060e;
  user-select: none;
  color: var(--srh-text);
}

.stage {
  position: absolute;
  inset: 0;
  z-index: 0;
}
.stage :deep(canvas) {
  display: block;
  width: 100% !important;
  height: 100% !important;
  outline: none;
  cursor: default;
}
.exhibition.is-hovering .stage :deep(canvas) {
  cursor: pointer;
}
.exhibition.is-holding .stage :deep(canvas) {
  cursor: grabbing;
}

/* ---------------- 加载遮罩 ---------------- */
.overlay {
  position: absolute;
  inset: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
  background:
    radial-gradient(700px 460px at 50% 38%, rgba(31, 92, 170, 0.35), transparent 65%),
    linear-gradient(160deg, #050b17 0%, #04070f 60%, #050a15 100%);
  padding: 24px;
}
.gate-card {
  width: min(560px, 100%);
  padding: 38px 36px 34px;
  text-align: center;
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.55);
}
.gate-card h2 {
  margin: 8px 0 12px;
  font-size: 22px;
  font-weight: 650;
  letter-spacing: 0.04em;
}
.gate-logo {
  display: flex;
  justify-content: center;
  margin-bottom: 18px;
}
.ring-loader {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  border: 2px solid rgba(96, 184, 255, 0.18);
  border-top-color: #46c8ff;
  border-right-color: rgba(70, 200, 255, 0.55);
  animation: srh-spin 0.9s linear infinite;
  box-shadow: 0 0 26px rgba(70, 200, 255, 0.28);
}
.ring-loader.paused {
  animation: none;
  border-top-color: #ff6b7a;
}
.progress-track {
  height: 6px;
  border-radius: 99px;
  background: rgba(96, 170, 255, 0.14);
  overflow: hidden;
  margin: 18px 0 12px;
}
.progress-fill {
  height: 100%;
  border-radius: 99px;
  background: linear-gradient(90deg, #2b8fe0, #6fe0ff);
  box-shadow: 0 0 14px rgba(70, 200, 255, 0.6);
  transition: width 0.25s ease;
}
.gate-sub {
  margin: 0;
  font-size: 13px;
  color: var(--srh-text-2);
}
.gate-error {
  margin: 0 0 18px;
  color: #ffb3b3;
  font-size: 13.5px;
  line-height: 1.7;
  word-break: break-all;
}
.gate-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
}

/* ---------------- 顶部 HUD ---------------- */
.hud-top {
  position: absolute;
  top: 14px;
  left: 16px;
  right: 16px;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  pointer-events: none;
}
.hud-top > * {
  pointer-events: auto;
}
.brand-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 16px 8px 10px;
}
.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
}
.brand-text strong {
  font-size: 14.5px;
  letter-spacing: 0.06em;
}
.brand-text span {
  font-size: 11px;
  color: var(--srh-text-3);
}
.hud-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.hud-right :deep(.el-button + .el-button) {
  margin-left: 0;
}
.user-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px 5px 6px;
  border-radius: 99px;
}
.role-tag {
  font-size: 11px;
  padding: 1px 9px;
  border-radius: 99px;
  background: rgba(70, 200, 255, 0.16);
  color: var(--srh-accent);
  border: 1px solid rgba(70, 200, 255, 0.3);
  letter-spacing: 0.08em;
}
.role-tag.admin {
  background: rgba(255, 180, 84, 0.16);
  color: var(--srh-warm);
  border-color: rgba(255, 180, 84, 0.4);
}
.user-name {
  font-size: 13px;
  color: var(--srh-text);
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ---------------- 准星 ---------------- */
.crosshair {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 15;
  transform: translate(-50%, -50%);
  pointer-events: none;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.cross-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(231, 241, 255, 0.85);
  box-shadow: 0 0 0 2px rgba(4, 7, 15, 0.5), 0 0 10px rgba(70, 200, 255, 0.4);
  transition: all 0.18s;
}
.crosshair.active .cross-dot {
  width: 16px;
  height: 16px;
  background: transparent;
  border: 2px solid var(--srh-accent);
  box-shadow: 0 0 16px rgba(70, 200, 255, 0.8), inset 0 0 6px rgba(70, 200, 255, 0.4);
}
.cross-label {
  margin-top: 12px;
  padding: 3px 10px;
  font-size: 12px;
  white-space: nowrap;
  color: var(--srh-text);
  border-radius: 99px;
}

/* ---------------- 引导语音提示 ---------------- */
.guide-prompt {
  position: absolute;
  left: 50%;
  top: 74px;
  transform: translateX(-50%);
  z-index: 25;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px 10px 16px;
  border-color: rgba(255, 180, 84, 0.4);
  box-shadow: 0 10px 34px rgba(0, 0, 0, 0.45), 0 0 24px rgba(255, 180, 84, 0.14);
  max-width: calc(100% - 32px);
}
.prompt-icon {
  color: var(--srh-warm);
  font-size: 18px;
}
.prompt-text {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}
.prompt-text strong {
  font-size: 13px;
}
.prompt-text span {
  font-size: 11.5px;
  color: var(--srh-text-3);
}
/* ---------------- 画质 / 性能提示 ---------------- */
.perf-tip {
  position: absolute;
  top: 86px;
  left: 16px;
  z-index: 24;
  display: flex;
  align-items: center;
  gap: 10px;
  max-width: min(460px, calc(100% - 32px));
  padding: 9px 10px 9px 14px;
  border-radius: 12px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--srh-text-2);
  border-color: rgba(70, 200, 255, 0.32);
  box-shadow: 0 10px 34px rgba(0, 0, 0, 0.45);
}
.perf-tip.software {
  border-color: rgba(255, 180, 84, 0.42);
}
.perf-icon {
  flex: none;
  font-size: 16px;
  color: var(--srh-accent);
}
.perf-tip.software .perf-icon {
  color: var(--srh-warm);
}
.perf-text {
  flex: 1;
  min-width: 0;
}
.prompt-close,
.perf-close {
  border: 0;
  background: transparent;
  color: var(--srh-text-3);
  cursor: pointer;
  display: inline-flex;
  padding: 4px;
  border-radius: 6px;
}
.prompt-close:hover,
.perf-close:hover {
  color: var(--srh-text);
  background: rgba(255, 255, 255, 0.08);
}

/* ---------------- 右侧信息面板 ---------------- */
.info-panel {
  position: absolute;
  top: 76px;
  right: 16px;
  bottom: 128px;
  width: min(372px, calc(100% - 32px));
  z-index: 22;
  padding: 20px 20px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: hidden;
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.5), inset 0 1px 0 rgba(255, 255, 255, 0.05);
  border-color: var(--srh-border-strong);
}
.info-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}
.info-head h2 {
  margin: 4px 0 8px;
  font-size: 22px;
  font-weight: 650;
  letter-spacing: 0.03em;
  line-height: 1.3;
}
.icon-btn {
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid var(--srh-border);
  background: rgba(10, 22, 42, 0.6);
  color: var(--srh-text-2);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.icon-btn:hover {
  color: #fff;
  border-color: var(--srh-border-strong);
  background: rgba(70, 200, 255, 0.15);
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.tag {
  font-size: 11.5px;
  padding: 2px 9px;
  border-radius: 6px;
  color: var(--srh-accent);
  background: var(--srh-accent-soft);
  border: 1px solid rgba(70, 200, 255, 0.24);
  letter-spacing: 0.04em;
}
.tag.era {
  color: var(--srh-warm);
  background: var(--srh-warm-soft);
  border-color: rgba(255, 180, 84, 0.3);
}
.tag.danger {
  color: #ff9aa5;
  background: rgba(255, 107, 122, 0.14);
  border-color: rgba(255, 107, 122, 0.35);
}
.tag.exploded {
  color: #9be8d8;
  background: rgba(70, 220, 190, 0.14);
  border-color: rgba(90, 225, 200, 0.38);
}
.info-summary {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(70, 200, 255, 0.07);
  border-left: 3px solid var(--srh-accent);
  color: #cfe2fb;
  font-size: 13.5px;
  line-height: 1.7;
}
.info-desc {
  flex: 1;
  min-height: 60px;
  overflow-y: auto;
  padding-right: 6px;
}
.info-desc p {
  margin: 0;
  color: #b9cbe4;
  font-size: 13.5px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.narration {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(6, 14, 28, 0.65);
  border: 1px solid var(--srh-border);
}
.play-btn {
  flex: none;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: 1px solid rgba(70, 200, 255, 0.5);
  background: radial-gradient(circle at 30% 30%, rgba(70, 200, 255, 0.4), rgba(20, 80, 150, 0.55));
  color: #fff;
  font-size: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: transform 0.15s, box-shadow 0.15s;
}
.play-btn:hover {
  box-shadow: 0 0 18px rgba(70, 200, 255, 0.5);
  transform: scale(1.05);
}
.narration-body {
  flex: 1;
  min-width: 0;
}
.narration-title {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 12.5px;
  color: var(--srh-text-2);
  margin-bottom: 6px;
}
.narration-title span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mini-track {
  height: 4px;
  border-radius: 99px;
  background: rgba(96, 170, 255, 0.16);
  overflow: hidden;
}
.mini-fill {
  height: 100%;
  border-radius: 99px;
  background: linear-gradient(90deg, #2b8fe0, #6fe0ff);
  transition: width 0.2s linear;
}
.mini-fill.warm {
  background: linear-gradient(90deg, #e09a3c, #ffcf8a);
}
.no-audio {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 12.5px;
}
.info-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.info-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}
.info-actions :deep(.el-button) {
  flex: 1;
  min-width: 96px;
  padding-left: 10px;
  padding-right: 10px;
}
.restricted-note {
  margin: -4px 0 0;
  font-size: 11.5px;
  color: var(--srh-text-3);
}

/* ---------------- 底部栏 ---------------- */
.hud-bottom {
  position: absolute;
  left: 16px;
  right: 16px;
  bottom: 14px;
  z-index: 20;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  pointer-events: none;
}
.hud-bottom > * {
  pointer-events: auto;
}

.guide-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 14px;
  width: min(760px, 100%);
  border-radius: 99px;
}
.guide-bar.unavailable {
  opacity: 0.55;
}
.guide-play,
.guide-replay,
.vol-btn {
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid var(--srh-border);
  background: rgba(70, 200, 255, 0.1);
  color: var(--srh-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  font-size: 16px;
  transition: all 0.15s;
}
.guide-play:hover:not(:disabled),
.guide-replay:hover:not(:disabled),
.vol-btn:hover {
  background: rgba(70, 200, 255, 0.22);
  border-color: var(--srh-border-strong);
}
.guide-replay {
  width: 30px;
  height: 30px;
  font-size: 14px;
  border-radius: 8px;
}
.guide-play:disabled,
.guide-replay:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.guide-info {
  flex: 1;
  min-width: 0;
}
.guide-line {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: var(--srh-text-2);
  margin-bottom: 5px;
}
.guide-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.guide-name .el-icon {
  color: var(--srh-warm);
}
.guide-time {
  font-size: 11px;
  color: var(--srh-text-3);
  white-space: nowrap;
}
.volume-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-left: 10px;
  border-left: 1px solid var(--srh-border);
}
.vol-btn {
  width: 28px;
  height: 28px;
  font-size: 14px;
  border-radius: 8px;
}
.volume-slider {
  width: 74px;
  accent-color: #46c8ff;
  cursor: pointer;
}

.action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 8px 10px 8px 18px;
  width: min(880px, 100%);
  border-radius: 16px;
}
.action-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
  color: var(--srh-text-2);
}
.action-info span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.action-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--srh-accent);
  box-shadow: 0 0 8px var(--srh-accent);
}
.action-dot.amber {
  background: var(--srh-warm);
  box-shadow: 0 0 8px var(--srh-warm);
}
.action-dot.danger {
  background: var(--srh-danger);
  box-shadow: 0 0 8px var(--srh-danger);
}
.action-dot.dim {
  background: var(--srh-text-3);
  box-shadow: none;
}
.action-buttons {
  display: flex;
  gap: 8px;
  flex: none;
}
.hud-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: 10px;
  border: 1px solid var(--srh-border);
  background: rgba(70, 200, 255, 0.1);
  color: var(--srh-text);
  font-size: 13px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s;
}
.hud-btn:hover:not(:disabled) {
  background: rgba(70, 200, 255, 0.22);
  border-color: var(--srh-border-strong);
  box-shadow: 0 0 16px rgba(70, 200, 255, 0.22);
}
.hud-btn.danger {
  border-color: rgba(255, 107, 122, 0.4);
  background: rgba(255, 107, 122, 0.12);
  color: #ffc2c9;
}
.hud-btn.danger:hover:not(:disabled) {
  background: rgba(255, 107, 122, 0.26);
  border-color: rgba(255, 107, 122, 0.7);
  box-shadow: 0 0 16px rgba(255, 107, 122, 0.3);
}
.hud-btn.active {
  border-color: rgba(90, 225, 200, 0.65);
  background: rgba(70, 220, 190, 0.22);
  color: #d6fff4;
  box-shadow: 0 0 16px rgba(70, 220, 190, 0.28);
}
.hud-btn:disabled {
  opacity: 0.38;
  cursor: not-allowed;
}
kbd {
  display: inline-block;
  min-width: 20px;
  padding: 0 5px;
  text-align: center;
  border-radius: 5px;
  border: 1px solid var(--srh-border-strong);
  background: rgba(70, 200, 255, 0.12);
  color: var(--srh-accent);
  font-family: var(--srh-mono);
  font-size: 11px;
  line-height: 18px;
}
.hud-btn:disabled kbd {
  opacity: 0.7;
}

/* ---------------- 左下提示 ---------------- */
.control-hint {
  position: absolute;
  left: 16px;
  bottom: 14px;
  z-index: 19;
  max-width: 300px;
  padding: 8px 12px;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--srh-text-2);
  background: rgba(8, 17, 32, 0.62);
  pointer-events: none;
}
.control-hint kbd {
  font-size: 10px;
  line-height: 16px;
  min-width: 18px;
  padding: 0 4px;
}

/* ---------------- Toast ---------------- */
.toasts {
  position: absolute;
  top: 76px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 30;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  pointer-events: none;
  max-width: min(640px, calc(100% - 32px));
}
.toast {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  font-size: 13px;
  border-radius: 99px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
  pointer-events: auto;
}
.toast-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--srh-accent);
  flex: none;
}
.toast.success {
  border-color: rgba(88, 224, 165, 0.45);
}
.toast.success .toast-dot {
  background: var(--srh-success);
}
.toast.warn {
  border-color: rgba(255, 180, 84, 0.45);
}
.toast.warn .toast-dot {
  background: var(--srh-warm);
}
.toast.error {
  border-color: rgba(255, 107, 122, 0.5);
}
.toast.error .toast-dot {
  background: var(--srh-danger);
}

/* ---------------- 帮助弹窗 ---------------- */
.help-grid {
  display: grid;
  gap: 12px;
}
.help-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 13px;
  line-height: 1.9;
  color: var(--srh-text-2);
}
.help-row kbd {
  flex: none;
  margin-top: 3px;
  font-size: 11px;
  line-height: 18px;
}
.help-row span {
  margin-left: 6px;
}
.help-row span kbd {
  margin: 0 2px;
}
.help-row strong {
  color: var(--srh-text);
}
.help-foot {
  margin: 16px 0 0;
  font-size: 12px;
}

/* ---------------- 过渡动画 ---------------- */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.35s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
.slide-panel-enter-active,
.slide-panel-leave-active {
  transition: opacity 0.25s ease, transform 0.25s ease;
}
.slide-panel-enter-from,
.slide-panel-leave-to {
  opacity: 0;
  transform: translateX(22px);
}
.toast-enter-active,
.toast-leave-active {
  transition: all 0.28s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(-8px) scale(0.96);
}

/* ---------------- 响应式 ---------------- */
@media (max-width: 1080px) {
  .control-hint {
    display: none;
  }
  .info-panel {
    bottom: 140px;
  }
}
@media (max-width: 760px) {
  .brand-text span {
    display: none;
  }
  .user-name {
    display: none;
  }
  .guide-bar {
    flex-wrap: wrap;
    border-radius: 16px;
  }
  .volume-box {
    display: none;
  }
  .action-bar {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    padding: 10px;
  }
  .action-buttons {
    justify-content: space-between;
  }
  .hud-btn {
    flex: 1;
    justify-content: center;
  }
  .info-panel {
    top: 68px;
    right: 10px;
    left: 10px;
    width: auto;
    bottom: 170px;
  }
}
</style>
