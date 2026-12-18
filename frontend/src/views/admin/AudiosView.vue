<template>
  <div class="page">
    <!-- 筛选条 -->
    <section class="toolbar glass">
      <div class="filters">
        <el-input
          v-model.trim="query.keyword"
          placeholder="搜索语音名称"
          clearable
          class="w-keyword"
          :prefix-icon="Search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.audio_type" placeholder="全部类型" clearable class="w-select" @change="applyFilters">
          <el-option label="展厅引导语音" value="hall_guide" />
          <el-option label="文物讲解语音" value="artifact" />
        </el-select>
        <el-select v-model="query.status" placeholder="全部状态" clearable class="w-select" @change="applyFilters">
          <el-option label="已启用" :value="1" />
          <el-option label="已停用" :value="0" />
        </el-select>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
        <el-button text @click="resetFilters">重置</el-button>
      </div>
      <el-button type="primary" :icon="Microphone" @click="openCreate">上传语音</el-button>
    </section>

    <!-- 提示条 -->
    <div class="notice glass-soft">
      <el-icon><InfoFilled /></el-icon>
      <span>
        ① 同一时间只有一条<strong>展厅引导语音</strong>处于启用状态：启用新引导语音会自动停用旧的；
        ② 被文物引用的语音<strong>不能删除</strong>，需先在文物管理中解除绑定；
        ③ 当前展厅正在使用的引导语音也<strong>不能删除</strong>，请先启用新的引导语音。
      </span>
    </div>

    <!-- 列表 -->
    <section class="panel glass">
      <div class="panel-meta">
        <span class="text-faint">共 <strong class="mono num">{{ total }}</strong> 条语音资源</span>
      </div>

      <el-table v-loading="loading" :data="items" class="table" empty-text="还没有语音资源，点击右上角“上传语音”开始">
        <el-table-column label="语音名称" min-width="200">
          <template #default="{ row }">
            <div class="cell-main">
              <strong class="ellipsis">{{ row.name }}</strong>
              <span class="sub mono ellipsis">{{ fileName(row.file_path || '') }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="类型" width="140">
          <template #default="{ row }">
            <span class="type-badge" :class="row.audio_type">
              {{ row.audio_type === 'hall_guide' ? '展厅引导' : '文物讲解' }}
            </span>
          </template>
        </el-table-column>

        <el-table-column label="时长" width="86">
          <template #default="{ row }">
            <span class="mono">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="大小" width="96">
          <template #default="{ row }">
            <span class="text-dim small">{{ formatBytes(row.file_size_bytes) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="引用情况" min-width="140">
          <template #default="{ row }">
            <span v-if="row.is_active_guide" class="guide-flag">
              <span class="pulse"></span>当前展厅引导语音
            </span>
            <span v-else-if="(row.referenced_count ?? 0) > 0" class="text-dim small">
              被 {{ row.referenced_count }} 件文物引用
            </span>
            <span v-else class="text-faint small">未被引用</span>
          </template>
        </el-table-column>

        <el-table-column label="启用" width="86" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 1"
              :loading="toggleLoadingId === row.id"
              @change="(v) => toggleStatus(row, Boolean(v))"
            />
          </template>
        </el-table-column>

        <el-table-column label="上传时间" width="150">
          <template #default="{ row }">
            <span class="text-faint small">{{ formatDateTime(row.created_at) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="214" fixed="right" class-name="op-col">
          <template #default="{ row }">
            <el-button text type="primary" size="small" :icon="playingId === row.id ? VideoPause : VideoPlay" @click="togglePlay(row)">
              {{ playingId === row.id ? '停止' : '试听' }}
            </el-button>
            <el-button text type="primary" size="small" :icon="EditPen" @click="openEdit(row)">编辑</el-button>
            <el-button text type="danger" size="small" :icon="Delete" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </section>

    <!-- 上传 / 编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="dialogMode === 'create' ? '上传语音资源' : '编辑语音信息'"
      width="520px"
      :close-on-click-modal="false"
      destroy-on-close
      @closed="stopPlay"
    >
      <el-form ref="dialogFormRef" :model="dialogForm" :rules="dialogRules" label-position="top" @submit.prevent="submitDialog">
        <el-form-item label="语音名称" prop="name">
          <el-input v-model.trim="dialogForm.name" placeholder="如 零点核心·讲解 / 尼罗河展厅欢迎词" maxlength="100" show-word-limit />
        </el-form-item>

        <el-form-item label="语音类型" prop="audio_type">
          <el-radio-group v-model="dialogForm.audio_type" :disabled="lockType">
            <el-radio-button value="artifact">文物讲解</el-radio-button>
            <el-radio-button value="hall_guide">展厅引导</el-radio-button>
          </el-radio-group>
          <p class="field-hint text-faint">
            {{ lockType
              ? '当前语音为展厅引导语音或已被文物引用，不能修改类型'
              : dialogForm.audio_type === 'hall_guide'
                ? '引导语音在进入 3D 展厅时自动播放，同一时间仅一条启用'
                : '讲解语音在点击绑定了它的文物时播放' }}
          </p>
        </el-form-item>

        <el-form-item v-if="dialogMode === 'create'" label="MP3 文件" prop="file">
          <div class="pick-box" :class="{ picked: !!pickedFile }">
            <input ref="fileInput" type="file" accept=".mp3,audio/mpeg" hidden @change="onPickAudio" />
            <el-icon class="pick-icon"><Headset /></el-icon>
            <div class="pick-text">
              <strong v-if="pickedFile" class="ellipsis">{{ pickedFile.name }}</strong>
              <strong v-else>尚未选择文件</strong>
              <span class="text-faint">{{ pickedFile ? formatBytes(pickedFile.size) : '仅支持 .mp3，单个文件 ≤ 20MB' }}</span>
            </div>
            <el-button size="small" @click="fileInput?.click()">{{ pickedFile ? '重新选择' : '选择文件' }}</el-button>
          </div>
          <el-progress v-if="uploading" :percentage="uploadPercent" :stroke-width="6" class="progress" />
        </el-form-item>

        <el-form-item label="启用状态">
          <div class="switch-line">
            <el-switch v-model="dialogForm.status" :active-value="1" :inactive-value="0" />
            <span class="text-dim small">{{ dialogForm.status === 1 ? '启用：可在展厅播放 / 可被文物绑定' : '停用：暂不参与展厅与绑定选择' }}</span>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button :disabled="uploading" @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading || saving" @click="submitDialog">
          {{ dialogMode === 'create' ? '上传并保存' : '保存修改' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
/**
 * 语音资源管理
 * - 上传 MP3（multipart：file + name + audio_type + status），带上传进度；
 * - 试听直接使用 HTMLAudioElement 播放静态资源地址；
 * - 启用 / 停用、重命名、改类型走 PUT /admin/audios/{id}；
 * - 删除受后端保护（被文物引用或正在使用的引导语音返回 409），这里把后端提示原样弹出。
 */
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import {
  Delete,
  EditPen,
  Headset,
  InfoFilled,
  Microphone,
  Search,
  VideoPause,
  VideoPlay,
} from '@element-plus/icons-vue'
import { adminAudioApi, type AudioQuery } from '../../api'
import type { AudioInfo } from '../../types'
import { formatBytes, formatDateTime, formatDuration } from '../../utils/format'

const loading = ref(false)
const items = ref<AudioInfo[]>([])
const total = ref(0)
const toggleLoadingId = ref<number | null>(null)

const query = reactive<{ keyword: string; audio_type: string; status: number | ''; page: number; page_size: number }>({
  keyword: '',
  audio_type: '',
  status: '',
  page: 1,
  page_size: 10,
})

function fileName(path: string): string {
  const i = path.lastIndexOf('/')
  return i === -1 ? path : path.slice(i + 1)
}

async function load() {
  loading.value = true
  try {
    const params: AudioQuery = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    if (query.audio_type) params.audio_type = query.audio_type
    if (query.status === 0 || query.status === 1) params.status = query.status
    const res = await adminAudioApi.list(params)
    items.value = res.items
    total.value = res.total
  } catch (err) {
    ElMessage.error((err as Error).message || '语音列表加载失败')
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  query.page = 1
  load()
}
function resetFilters() {
  query.keyword = ''
  query.audio_type = ''
  query.status = ''
  query.page = 1
  load()
}
function onSizeChange() {
  query.page = 1
  load()
}

// ---------------- 试听 ----------------
let player: HTMLAudioElement | null = null
const playingId = ref<number | null>(null)

function stopPlay() {
  if (player) {
    player.pause()
    player.src = ''
    player = null
  }
  playingId.value = null
}

function togglePlay(row: AudioInfo) {
  if (playingId.value === row.id) {
    stopPlay()
    return
  }
  stopPlay()
  const audio = new Audio(row.url)
  player = audio
  playingId.value = row.id
  audio.onended = () => {
    if (playingId.value === row.id) stopPlay()
  }
  audio.onerror = () => {
    if (playingId.value === row.id) {
      stopPlay()
      ElMessage.error('音频播放失败，请检查静态资源是否存在')
    }
  }
  audio.play().catch(() => {
    stopPlay()
    ElMessage.error('浏览器阻止了播放，请再点一次“试听”')
  })
}

// ---------------- 上传 / 编辑弹窗 ----------------
const dialogVisible = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const editingRow = ref<AudioInfo | null>(null)
const dialogFormRef = ref<FormInstance>()
const fileInput = ref<HTMLInputElement>()
const pickedFile = ref<File | null>(null)
const uploading = ref(false)
const uploadPercent = ref(0)
const saving = ref(false)

const dialogForm = reactive<{ name: string; audio_type: 'artifact' | 'hall_guide'; status: number }>({
  name: '',
  audio_type: 'artifact',
  status: 1,
})

/** 编辑时：引导语音或已被引用的语音不允许修改类型（与后端规则一致，提前禁用） */
const lockType = ref(false)

const dialogRules: FormRules = {
  name: [{ required: true, message: '请输入语音名称', trigger: 'blur' }],
  file: [
    {
      validator: (_rule, _value, callback) => {
        if (dialogMode.value === 'create' && !pickedFile.value) callback(new Error('请选择 MP3 文件'))
        else callback()
      },
      trigger: 'change',
    },
  ],
}

function openCreate() {
  dialogMode.value = 'create'
  editingRow.value = null
  dialogForm.name = ''
  dialogForm.audio_type = 'artifact'
  dialogForm.status = 1
  lockType.value = false
  pickedFile.value = null
  uploadPercent.value = 0
  dialogVisible.value = true
}

function openEdit(row: AudioInfo) {
  dialogMode.value = 'edit'
  editingRow.value = row
  dialogForm.name = row.name
  dialogForm.audio_type = row.audio_type || 'artifact'
  dialogForm.status = row.status ?? 1
  lockType.value = row.is_active_guide === true || (row.referenced_count ?? 0) > 0
  dialogVisible.value = true
}

function onPickAudio(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!/\.mp3$/i.test(file.name)) {
    ElMessage.warning('仅支持 .mp3 格式的语音文件')
    return
  }
  if (file.size > 20 * 1024 * 1024) {
    ElMessage.warning('语音文件不能超过 20MB')
    return
  }
  pickedFile.value = file
  dialogFormRef.value?.validateField('file').catch(() => false)
}

async function submitDialog() {
  if (dialogMode.value === 'create' && !pickedFile.value) {
    ElMessage.warning('请选择要上传的 MP3 文件')
    return
  }
  const valid = await dialogFormRef.value?.validate().catch(() => false)
  if (!valid) return

  try {
    if (dialogMode.value === 'create') {
      uploading.value = true
      uploadPercent.value = 0
      const fd = new FormData()
      fd.append('file', pickedFile.value as File)
      fd.append('name', dialogForm.name)
      fd.append('audio_type', dialogForm.audio_type)
      fd.append('status', String(dialogForm.status))
      await adminAudioApi.create(fd, (p) => (uploadPercent.value = p))
      ElMessage.success('语音上传成功')
    } else {
      saving.value = true
      await adminAudioApi.update(editingRow.value!.id, {
        name: dialogForm.name,
        audio_type: dialogForm.audio_type,
        status: dialogForm.status,
      })
      ElMessage.success('语音信息已更新')
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error((err as Error).message || '保存失败')
  } finally {
    uploading.value = false
    saving.value = false
  }
}

// ---------------- 行内操作 ----------------
async function toggleStatus(row: AudioInfo, enabled: boolean) {
  toggleLoadingId.value = row.id
  try {
    await adminAudioApi.update(row.id, { status: enabled ? 1 : 0 })
    ElMessage.success(enabled ? `《${row.name}》已启用` : `《${row.name}》已停用`)
    await load() // 启用引导语音会自动停用其他引导，整表刷新保证状态准确
  } catch (err) {
    ElMessage.error((err as Error).message || '状态更新失败')
  } finally {
    toggleLoadingId.value = null
  }
}

async function remove(row: AudioInfo) {
  try {
    await ElMessageBox.confirm(`确定删除语音《${row.name}》吗？此操作不可恢复。`, '删除语音', {
      confirmButtonText: '确认删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    if (playingId.value === row.id) stopPlay()
    await adminAudioApi.remove(row.id)
    ElMessage.success('语音已删除')
    if (items.value.length === 1 && query.page > 1) query.page -= 1
    await load()
  } catch (err) {
    // 409（被引用 / 当前引导语音）时直接展示后端返回的中文原因
    ElMessage.error((err as Error).message || '删除失败')
  }
}

onMounted(load)
onBeforeUnmount(stopPlay)
</script>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  animation: srh-fade-up 0.3s ease both;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px 14px;
}
.filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.w-keyword {
  width: 220px;
}
.w-select {
  width: 140px;
}

.notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 14px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--srh-text-2);
  background: rgba(255, 180, 84, 0.06);
  border-color: rgba(255, 180, 84, 0.24);
}
.notice .el-icon {
  flex: none;
  margin-top: 3px;
  color: var(--srh-warm);
}
.notice strong {
  color: #ffe0b2;
  font-weight: 600;
}

.panel {
  padding: 14px 16px 16px;
}
.panel-meta {
  margin-bottom: 10px;
  font-size: 12.5px;
}
.panel-meta .num {
  color: #8fd8ff;
  font-size: 14px;
}
.table {
  width: 100%;
}
/* 操作列：缩小文字按钮内边距与间距，保证“试听 / 编辑 / 删除”一行放下 */
.table :deep(.op-col .el-button.is-text) {
  padding: 4px 5px;
}
.table :deep(.op-col .el-button + .el-button) {
  margin-left: 0;
}
.cell-main {
  display: flex;
  flex-direction: column;
  line-height: 1.45;
  min-width: 0;
}
.cell-main strong {
  font-weight: 600;
}
.sub {
  font-size: 11.5px;
  color: var(--srh-text-3);
}
.small {
  font-size: 12px;
}
.ellipsis {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.type-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  line-height: 1.4;
  white-space: nowrap;
}
.type-badge.artifact {
  color: #bfe6ff;
  background: rgba(70, 200, 255, 0.12);
  border: 1px solid rgba(70, 200, 255, 0.28);
}
.type-badge.hall_guide {
  color: #ffd9a3;
  background: rgba(255, 180, 84, 0.12);
  border: 1px solid rgba(255, 180, 84, 0.3);
}

.guide-flag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--srh-warm);
  white-space: nowrap;
}
.pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--srh-warm);
  box-shadow: 0 0 8px var(--srh-warm);
  animation: srh-pulse 1.8s ease-in-out infinite;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

/* 弹窗内部 */
.field-hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.6;
}
.pick-box {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px dashed rgba(96, 170, 255, 0.3);
  background: rgba(8, 18, 34, 0.6);
  transition: border-color 0.18s ease, background 0.18s ease;
}
.pick-box.picked {
  border-style: solid;
  border-color: rgba(70, 200, 255, 0.45);
  background: rgba(70, 200, 255, 0.08);
}
.pick-icon {
  flex: none;
  font-size: 22px;
  color: var(--srh-accent);
}
.pick-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  line-height: 1.45;
}
.pick-text strong {
  font-size: 13px;
  font-weight: 600;
  color: var(--srh-text);
}
.pick-text span {
  font-size: 11.5px;
}
.progress {
  margin-top: 8px;
  width: 100%;
}
.switch-line {
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (max-width: 760px) {
  .w-keyword,
  .w-select {
    width: 100%;
  }
  .filters {
    width: 100%;
  }
  .pager {
    justify-content: center;
  }
}
</style>
