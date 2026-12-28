<template>
  <div class="page" v-loading="initialLoading">
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
      class="edit-grid"
      @submit.prevent="handleSave"
    >
      <!-- ==================== 左列：文字资料 + 3D 参数 ==================== -->
      <div class="col-main">
        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">BASIC INFO</p>
              <h2>基本信息</h2>
            </div>
            <span class="text-faint small">带 * 为必填项</span>
          </header>

          <div class="form-grid-2">
            <el-form-item label="文物编号" prop="code">
              <el-input v-model.trim="form.code" placeholder="如 R-02_HALO_ARCHIVE，仅字母/数字/_/-" maxlength="50" class="mono" />
            </el-form-item>
            <el-form-item label="文物名称" prop="name">
              <el-input v-model.trim="form.name" placeholder="展示在展厅与信息面板中的名称" maxlength="100" />
            </el-form-item>
            <el-form-item label="分类" prop="category">
              <el-input v-model.trim="form.category" placeholder="如 核心装置 / 能源遗物" maxlength="50" />
            </el-form-item>
            <el-form-item label="年代" prop="era">
              <el-input v-model.trim="form.era" placeholder="如 星历 2187" maxlength="50" />
            </el-form-item>
          </div>

          <el-form-item label="一句话简介" prop="summary">
            <el-input
              v-model.trim="form.summary"
              type="textarea"
              :rows="2"
              maxlength="500"
              show-word-limit
              placeholder="列表与信息面板顶部展示的简短描述"
            />
          </el-form-item>

          <el-form-item label="详细介绍" prop="description">
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="6"
              maxlength="5000"
              show-word-limit
              placeholder="点击文物后信息面板中展示的完整介绍文字，支持换行"
            />
          </el-form-item>

          <div class="form-grid-3">
            <el-form-item label="排序值" prop="sort_order">
              <el-input-number v-model="form.sort_order" :min="0" :max="9999" controls-position="right" class="num-full" />
            </el-form-item>
            <el-form-item label="上架状态">
              <div class="switch-line">
                <el-switch v-model="form.status" :active-value="1" :inactive-value="0" />
                <span class="text-dim small">{{ form.status === 1 ? '已上架：展厅可见' : '已下架：展厅不加载' }}</span>
              </div>
            </el-form-item>
          </div>
        </section>

        <!-- 3D 摆放 -->
        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">SCENE PLACEMENT</p>
              <h2>展厅摆放与交互参数</h2>
            </div>
            <span class="text-faint small">坐标系与 GLB 导出一致，Y 轴朝上</span>
          </header>

          <div class="vec-block">
            <span class="vec-title">位置 <small>position（世界坐标）</small></span>
            <div class="vec-row">
              <label class="vec-field"><span>X</span><el-input-number v-model="form.position[0]" :step="0.1" :precision="3" controls-position="right" /></label>
              <label class="vec-field"><span>Y</span><el-input-number v-model="form.position[1]" :step="0.1" :precision="3" controls-position="right" /></label>
              <label class="vec-field"><span>Z</span><el-input-number v-model="form.position[2]" :step="0.1" :precision="3" controls-position="right" /></label>
            </div>
          </div>

          <div class="vec-block">
            <span class="vec-title">旋转 <small>rotation（弧度，欧拉角 XYZ）</small></span>
            <div class="vec-row">
              <label class="vec-field"><span>X</span><el-input-number v-model="form.rotation[0]" :step="0.1" :precision="3" controls-position="right" /></label>
              <label class="vec-field"><span>Y</span><el-input-number v-model="form.rotation[1]" :step="0.1" :precision="3" controls-position="right" /></label>
              <label class="vec-field"><span>Z</span><el-input-number v-model="form.rotation[2]" :step="0.1" :precision="3" controls-position="right" /></label>
            </div>
          </div>

          <div class="form-grid-3">
            <el-form-item label="缩放倍数">
              <el-input-number v-model="form.scale" :min="0.05" :max="20" :step="0.05" :precision="3" controls-position="right" class="num-full" />
            </el-form-item>
          </div>

          <div class="sub-block">
            <div class="sub-head">
              <div>
                <strong>碰撞盒（可选）</strong>
                <p class="text-faint small">启用后，玩家与未拾取的文物进行 AABB 碰撞阻挡，避免穿模；同样用于碎片落地。</p>
              </div>
              <el-switch v-model="form.collider_enabled" />
            </div>
            <div v-if="form.collider_enabled" class="vec-block inner">
              <span class="vec-title">尺寸 <small>size（米，各分量需 &gt; 0）</small></span>
              <div class="vec-row">
                <label class="vec-field"><span>X</span><el-input-number v-model="form.collider_size[0]" :min="0.01" :step="0.05" :precision="3" controls-position="right" /></label>
                <label class="vec-field"><span>Y</span><el-input-number v-model="form.collider_size[1]" :min="0.01" :step="0.05" :precision="3" controls-position="right" /></label>
                <label class="vec-field"><span>Z</span><el-input-number v-model="form.collider_size[2]" :min="0.01" :step="0.05" :precision="3" controls-position="right" /></label>
              </div>
              <span class="vec-title">偏移 <small>offset（相对文物原点）</small></span>
              <div class="vec-row">
                <label class="vec-field"><span>X</span><el-input-number v-model="form.collider_offset[0]" :step="0.05" :precision="3" controls-position="right" /></label>
                <label class="vec-field"><span>Y</span><el-input-number v-model="form.collider_offset[1]" :step="0.05" :precision="3" controls-position="right" /></label>
                <label class="vec-field"><span>Z</span><el-input-number v-model="form.collider_offset[2]" :step="0.05" :precision="3" controls-position="right" /></label>
              </div>
            </div>
          </div>

          <div class="sub-block">
            <div class="sub-head">
              <div><strong>交互能力</strong></div>
            </div>
            <div class="interact-grid">
              <label class="check-line">
                <el-switch v-model="form.pickable" />
                <span>可点击 / 可拾取</span>
              </label>
              <label class="check-line">
                <el-switch v-model="form.fracturable" />
                <span>可破坏（显示“破坏”按钮）</span>
              </label>
              <label class="check-line">
                <el-switch v-model="form.explodable" />
                <span>可分解（显示“分解”按钮）</span>
              </label>
              <label class="check-line">
                <el-switch v-model="form.movable" />
                <span>可拾取移动（关闭后固定在原位）</span>
              </label>
              <el-form-item label="可点击距离（米）" class="inline-item">
                <el-input-number v-model="form.click_distance" :min="1" :max="15" :step="0.5" :precision="1" controls-position="right" />
              </el-form-item>
            </div>
          </div>
        </section>
      </div>

      <!-- ==================== 右列：资源上传 + 语音绑定 + 保存 ==================== -->
      <aside class="col-side">
        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">ASSETS</p>
              <h2>模型与封面</h2>
            </div>
          </header>

          <!-- 主模型 -->
          <div class="asset-card glass-soft">
            <div class="asset-title">
              <span class="asset-icon"><el-icon><Box /></el-icon></span>
              <div>
                <strong>文物 GLB 模型 <em class="req">*</em></strong>
                <p class="text-faint small">导出时 Y 轴朝上，单个文件 ≤ 100MB</p>
              </div>
            </div>
            <div v-if="form.model_path" class="file-chip">
              <el-icon><Document /></el-icon>
              <span class="mono ellipsis" :title="form.model_path">{{ baseName(form.model_path) }}</span>
              <el-button text size="small" type="danger" @click="form.model_path = ''">移除</el-button>
            </div>
            <input ref="modelInput" type="file" accept=".glb" hidden @change="(e) => onPickFile(e, 'model')" />
            <el-button class="upload-btn" :icon="UploadFilled" :loading="uploadingKey === 'model'" @click="modelInput?.click()">
              {{ form.model_path ? '重新上传主模型' : '上传主模型 (.glb)' }}
            </el-button>
            <el-progress v-if="uploadingKey === 'model'" :percentage="uploadPercent" :stroke-width="6" class="progress" />
          </div>

          <!-- 预切碎片模型 -->
          <div class="asset-card glass-soft">
            <div class="asset-title">
              <span class="asset-icon violet"><el-icon><MagicStick /></el-icon></span>
              <div>
                <strong>预切碎片 GLB <small>（可选）</small></strong>
                <p class="text-faint small">由 Blender 预先切分好的碎片模型，破坏时优先使用；不传则使用 three-pinata 实时 Voronoi 碎裂</p>
              </div>
            </div>
            <div v-if="form.fragment_model_path" class="file-chip">
              <el-icon><Document /></el-icon>
              <span class="mono ellipsis" :title="form.fragment_model_path">{{ baseName(form.fragment_model_path) }}</span>
              <el-button text size="small" type="danger" @click="form.fragment_model_path = ''">移除</el-button>
            </div>
            <input ref="fragmentInput" type="file" accept=".glb" hidden @change="(e) => onPickFile(e, 'fragment')" />
            <el-button class="upload-btn" :icon="UploadFilled" :loading="uploadingKey === 'fragment'" @click="fragmentInput?.click()">
              {{ form.fragment_model_path ? '重新上传碎片模型' : '上传碎片模型 (.glb)' }}
            </el-button>
            <el-progress v-if="uploadingKey === 'fragment'" :percentage="uploadPercent" :stroke-width="6" class="progress" />
          </div>

          <!-- 封面图 -->
          <div class="asset-card glass-soft">
            <div class="asset-title">
              <span class="asset-icon amber"><el-icon><Picture /></el-icon></span>
              <div>
                <strong>封面图 <small>（可选）</small></strong>
                <p class="text-faint small">JPG / PNG / WebP，≤ 5MB，上传后自动压缩转换为 WebP（最长边 1280px）</p>
              </div>
            </div>
            <div v-if="form.cover_image_path" class="cover-preview">
              <el-image :src="coverPreviewUrl" fit="cover" class="cover-img" :preview-src-list="[coverPreviewUrl]" preview-teleported />
              <div class="cover-meta">
                <span class="mono small ellipsis" :title="form.cover_image_path">{{ baseName(form.cover_image_path) }}</span>
                <el-button text size="small" type="danger" @click="clearCover">移除封面</el-button>
              </div>
            </div>
            <input ref="coverInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="(e) => onPickFile(e, 'cover')" />
            <el-button class="upload-btn" :icon="UploadFilled" :loading="uploadingKey === 'cover'" @click="coverInput?.click()">
              {{ form.cover_image_path ? '重新上传封面' : '上传封面图' }}
            </el-button>
            <el-progress v-if="uploadingKey === 'cover'" :percentage="uploadPercent" :stroke-width="6" class="progress" />
          </div>
        </section>

        <!-- 讲解语音 -->
        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">NARRATION</p>
              <h2>绑定讲解语音</h2>
            </div>
            <el-button text type="primary" size="small" @click="router.push('/admin/audios')">管理语音</el-button>
          </header>
          <el-form-item label="文物讲解语音（点击文物时播放）">
            <el-select
              v-model="form.audio_id"
              placeholder="不绑定语音"
              clearable
              filterable
              class="full"
              :loading="audioLoading"
            >
              <el-option v-for="a in audioOptions" :key="a.id" :label="`${a.name}（${formatDuration(a.duration_sec)}）`" :value="a.id" />
              <el-option v-if="boundDisabledAudio" :label="`${boundDisabledAudio.name}（已停用，请先启用）`" :value="boundDisabledAudio.id" disabled />
            </el-select>
          </el-form-item>
          <p class="text-faint small tip-line">仅可选择类型为“文物讲解”且处于启用状态的语音资源；上传新语音请前往“语音资源”页面。</p>
        </section>

        <!-- 保存操作 -->
        <section class="panel glass actions">
          <el-button type="primary" size="large" class="save-btn" :loading="saving" :icon="Check" @click="handleSave">
            {{ isEdit ? '保存修改' : '创建文物' }}
          </el-button>
          <el-button size="large" class="cancel-btn" :disabled="saving" @click="router.push('/admin/artifacts')">取消</el-button>
          <p v-if="isEdit" class="text-faint small foot-note">当前编辑：#{{ form.code }}</p>
        </section>
      </aside>
    </el-form>
  </div>
</template>

<script setup lang="ts">
/**
 * 新增 / 编辑文物
 * - 路由 /admin/artifacts/new 与 /admin/artifacts/:id/edit 共用本页面；
 * - 资源先通过 /admin/uploads/* 上传得到静态路径，再把路径随表单一起保存到数据库；
 * - 语音只能绑定启用中的“文物讲解”类型资源。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Box, Check, Document, MagicStick, Picture, UploadFilled } from '@element-plus/icons-vue'
import { adminArtifactApi, adminAudioApi, adminUploadApi } from '../../api'
import type { ArtifactInfo, ArtifactPayload, AudioInfo } from '../../types'
import { formatDuration } from '../../utils/format'

type UploadKey = 'model' | 'fragment' | 'cover'

const route = useRoute()
const router = useRouter()

/** 是否为编辑模式（带 :id 参数） */
const artifactId = computed<number | null>(() => {
  const raw = route.params.id
  if (raw === undefined) return null
  const n = Number(raw)
  return Number.isFinite(n) && n > 0 ? n : null
})
const isEdit = computed(() => artifactId.value !== null)

const formRef = ref<FormInstance>()
const initialLoading = ref(false)
const saving = ref(false)

// ---------------- 表单状态 ----------------
const form = reactive({
  code: '',
  name: '',
  category: '',
  era: '',
  summary: '',
  description: '',
  model_path: '',
  fragment_model_path: '',
  cover_image_path: '',
  coverPreview: '',
  audio_id: null as number | null,
  position: [0, 1.2, 0] as [number, number, number],
  rotation: [0, 0, 0] as [number, number, number],
  scale: 1,
  collider_enabled: false,
  collider_size: [1, 1, 1] as [number, number, number],
  collider_offset: [0, 0, 0] as [number, number, number],
  pickable: true,
  fracturable: true,
  explodable: true,
  movable: true,
  click_distance: 5,
  status: 1,
  sort_order: 0,
})

const rules: FormRules = {
  code: [
    { required: true, message: '请输入文物编号', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_-]+$/, message: '编号只能包含字母、数字、下划线或连字符', trigger: 'blur' },
  ],
  name: [{ required: true, message: '请输入文物名称', trigger: 'blur' }],
}

/** 封面预览地址：上传后直接用后端返回的 url；编辑已有封面时使用拼出的静态地址 */
const coverPreviewUrl = computed(() => form.coverPreview || form.cover_image_path || '')

// ---------------- 上传 ----------------
const modelInput = ref<HTMLInputElement>()
const fragmentInput = ref<HTMLInputElement>()
const coverInput = ref<HTMLInputElement>()
const uploadingKey = ref<UploadKey | null>(null)
const uploadPercent = ref(0)

function baseName(path: string): string {
  const i = path.lastIndexOf('/')
  return i === -1 ? path : path.slice(i + 1)
}

/** 选择文件后的统一入口：校验扩展名 → 调用对应上传接口 → 回填路径 */
async function onPickFile(e: Event, kind: UploadKey) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // 允许重复选择同一文件触发 change
  if (!file) return

  const lower = file.name.toLowerCase()
  if (kind === 'cover') {
    if (!/\.(png|jpe?g|webp)$/.test(lower)) {
      ElMessage.warning('封面图仅支持 JPG / PNG / WebP 格式')
      return
    }
    if (file.size > 5 * 1024 * 1024) {
      ElMessage.warning('封面图不能超过 5MB')
      return
    }
  } else {
    if (!lower.endsWith('.glb')) {
      ElMessage.warning('模型仅支持 .glb 格式（由 Blender 导出）')
      return
    }
    if (file.size > 100 * 1024 * 1024) {
      ElMessage.warning('模型文件不能超过 100MB')
      return
    }
  }

  uploadingKey.value = kind
  uploadPercent.value = 0
  try {
    if (kind === 'cover') {
      const res = await adminUploadApi.image(file, (p) => (uploadPercent.value = p))
      form.cover_image_path = res.path
      form.coverPreview = res.url
      ElMessage.success(`封面已上传（${res.width}×${res.height}）`)
    } else {
      const res = await adminUploadApi.model(file, (p) => (uploadPercent.value = p))
      if (kind === 'model') form.model_path = res.path
      else form.fragment_model_path = res.path
      ElMessage.success(kind === 'model' ? '主模型上传成功' : '碎片模型上传成功')
    }
  } catch (err) {
    ElMessage.error((err as Error).message || '上传失败')
  } finally {
    uploadingKey.value = null
    uploadPercent.value = 0
  }
}

function clearCover() {
  form.cover_image_path = ''
  form.coverPreview = ''
}

// ---------------- 语音选项 ----------------
const audioLoading = ref(false)
const audioOptions = ref<AudioInfo[]>([])
/** 编辑旧文物时，若其绑定的语音已停用 / 类型不符，单独加一条禁用项避免下拉显示成 id */
const boundDisabledAudio = ref<AudioInfo | null>(null)

async function loadAudioOptions() {
  audioLoading.value = true
  try {
    // 只取启用中的“文物讲解”语音，最多 100 条
    const res = await adminAudioApi.list({ audio_type: 'artifact', status: 1, page: 1, page_size: 100 })
    audioOptions.value = res.items
  } catch (err) {
    ElMessage.error((err as Error).message || '语音列表加载失败')
  } finally {
    audioLoading.value = false
  }
}

// ---------------- 回填（编辑模式） ----------------
function fillForm(a: ArtifactInfo) {
  form.code = a.code
  form.name = a.name
  form.category = a.category
  form.era = a.era
  form.summary = a.summary
  form.description = a.description
  form.model_path = a.model_path
  form.fragment_model_path = a.fragment_model_path || ''
  form.cover_image_path = a.cover_image_path || ''
  form.coverPreview = a.cover_url || ''
  form.audio_id = a.audio_id
  form.position = [...a.transform.position] as [number, number, number]
  form.rotation = [...a.transform.rotation] as [number, number, number]
  form.scale = a.transform.scale
  if (a.collider) {
    form.collider_enabled = true
    form.collider_size = [...a.collider.size] as [number, number, number]
    form.collider_offset = [...a.collider.offset] as [number, number, number]
  } else {
    form.collider_enabled = false
  }
  form.pickable = a.interact.pickable
  form.fracturable = a.interact.fracturable
  form.explodable = a.interact.explodable !== false
  form.movable = a.interact.movable !== false
  form.click_distance = a.interact.click_distance
  form.status = a.status
  form.sort_order = a.sort_order

  // 绑定的语音不在可选列表里（已停用等）：补充一条禁用提示项
  if (a.audio && !audioOptions.value.some((o) => o.id === a.audio!.id)) {
    boundDisabledAudio.value = { ...a.audio, status: a.audio.status ?? 0 }
  }
}

async function loadDetail() {
  if (!isEdit.value) return
  initialLoading.value = true
  try {
    const detail = await adminArtifactApi.detail(artifactId.value as number)
    fillForm(detail)
  } catch (err) {
    ElMessage.error((err as Error).message || '文物详情加载失败')
    router.replace('/admin/artifacts')
  } finally {
    initialLoading.value = false
  }
}

// ---------------- 提交 ----------------
function buildPayload(): ArtifactPayload {
  return {
    code: form.code,
    name: form.name,
    category: form.category,
    era: form.era,
    summary: form.summary,
    description: form.description,
    cover_image_path: form.cover_image_path || null,
    model_path: form.model_path,
    fragment_model_path: form.fragment_model_path || null,
    audio_id: form.audio_id ?? null,
    transform: {
      position: [...form.position],
      rotation: [...form.rotation],
      scale: Number(form.scale),
    },
    collider: form.collider_enabled
      ? { size: [...form.collider_size], offset: [...form.collider_offset] }
      : null,
    interact: {
      pickable: form.pickable,
      fracturable: form.fracturable,
      explodable: form.explodable,
      movable: form.movable,
      click_distance: Number(form.click_distance),
    },
    status: form.status,
    sort_order: Number(form.sort_order),
  }
}

async function handleSave() {
  // 1. 表单字段校验
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) {
    ElMessage.warning('请先补全带 * 的必填项')
    return
  }
  // 2. 业务前置校验
  if (!form.model_path) {
    ElMessage.warning('请先上传文物 GLB 模型')
    return
  }
  if (form.collider_enabled && form.collider_size.some((v) => !(v > 0))) {
    ElMessage.warning('碰撞盒尺寸每个分量都必须大于 0')
    return
  }
  if (uploadingKey.value) {
    ElMessage.warning('资源仍在上传中，请稍候')
    return
  }

  saving.value = true
  try {
    const payload = buildPayload()
    if (isEdit.value) {
      await adminArtifactApi.update(artifactId.value as number, payload)
      ElMessage.success('文物修改已保存')
    } else {
      await adminArtifactApi.create(payload)
      ElMessage.success('文物创建成功')
    }
    router.push('/admin/artifacts')
  } catch (err) {
    ElMessage.error((err as Error).message || '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadAudioOptions()
  await loadDetail()
})
</script>

<style scoped>
.page {
  animation: srh-fade-up 0.3s ease both;
}
.edit-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: 16px;
  align-items: start;
}
.col-main,
.col-side {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.panel {
  padding: 18px 20px 16px;
}
.panel-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.panel-head h2 {
  margin: 2px 0 0;
  font-size: 17px;
  font-weight: 650;
  letter-spacing: 0.03em;
}
.small {
  font-size: 12px;
}
.full {
  width: 100%;
}
.num-full {
  width: 100%;
}

/* 表单栅格 */
.form-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 16px;
}
.form-grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}
.switch-line {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 32px;
}

/* 三维向量 */
.vec-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
}
.vec-block.inner {
  margin: 12px 0 0;
  padding: 12px;
  border-radius: 10px;
  background: rgba(6, 14, 28, 0.55);
  border: 1px solid rgba(96, 170, 255, 0.12);
}
.vec-title {
  font-size: 13px;
  color: var(--srh-text-2);
}
.vec-title small {
  margin-left: 6px;
  font-size: 11.5px;
  color: var(--srh-text-3);
}
.vec-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 6px;
}
.vec-field {
  display: flex;
  align-items: center;
  gap: 6px;
}
.vec-field > span {
  flex: none;
  width: 16px;
  font-family: var(--srh-mono);
  font-size: 12px;
  color: var(--srh-accent);
}
.vec-field :deep(.el-input-number) {
  width: 100%;
}

/* 子模块 */
.sub-block {
  padding-top: 14px;
  border-top: 1px dashed rgba(96, 170, 255, 0.16);
  margin-top: 4px;
}
.sub-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.sub-head strong {
  font-size: 13.5px;
  font-weight: 600;
}
.sub-head p {
  margin: 2px 0 0;
  line-height: 1.6;
}
.interact-grid {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 22px;
  margin-top: 10px;
}
.check-line {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--srh-text-2);
}
.inline-item {
  margin-bottom: 0 !important;
}
.inline-item :deep(.el-form-item__label) {
  margin-bottom: 0 !important;
  margin-right: 8px;
}
.inline-item :deep(.el-input-number) {
  width: 120px;
}

/* 资源卡片 */
.asset-card {
  padding: 12px;
  margin-bottom: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.asset-card:last-child {
  margin-bottom: 0;
}
.asset-title {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.asset-title strong {
  font-size: 13px;
  font-weight: 600;
  display: block;
  line-height: 1.4;
}
.asset-title strong small {
  font-weight: 400;
  color: var(--srh-text-3);
  font-size: 11.5px;
}
.asset-title p {
  margin: 2px 0 0;
  line-height: 1.55;
}
.asset-icon {
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--srh-accent);
  background: rgba(70, 200, 255, 0.12);
  font-size: 16px;
}
.asset-icon.violet {
  color: #b3a0ff;
  background: rgba(164, 140, 255, 0.14);
}
.asset-icon.amber {
  color: var(--srh-warm);
  background: rgba(255, 180, 84, 0.14);
}
.req {
  color: var(--srh-danger);
  font-style: normal;
}
.file-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px 6px 10px;
  border-radius: 8px;
  background: rgba(70, 200, 255, 0.08);
  border: 1px solid rgba(70, 200, 255, 0.2);
  color: #bfe6ff;
  font-size: 12px;
}
.file-chip .ellipsis {
  flex: 1;
  min-width: 0;
}
.upload-btn {
  width: 100%;
}
.cancel-btn {
  width: 100%;
  margin-left: 0 !important;
}
.progress {
  margin-top: 2px;
}

.cover-preview {
  display: flex;
  gap: 10px;
  align-items: center;
}
.cover-img {
  flex: none;
  width: 84px;
  height: 60px;
  border-radius: 8px;
  border: 1px solid var(--srh-border);
  overflow: hidden;
}
.cover-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.ellipsis {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tip-line {
  margin: 0;
  line-height: 1.6;
}

/* 保存区 */
.actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.save-btn {
  width: 100%;
  margin-left: 0 !important;
}
.foot-note {
  margin: 2px 0 0;
  text-align: center;
}

@media (max-width: 1180px) {
  .edit-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 640px) {
  .form-grid-2,
  .form-grid-3 {
    grid-template-columns: 1fr;
  }
  .vec-row {
    grid-template-columns: 1fr;
  }
}
</style>
