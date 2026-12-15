<template>
  <div class="page">
    <!-- 筛选条 -->
    <section class="toolbar glass">
      <div class="filters">
        <el-input
          v-model.trim="query.keyword"
          placeholder="搜索编号 / 名称 / 年代"
          clearable
          class="w-keyword"
          :prefix-icon="Search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.category" placeholder="全部分类" clearable class="w-select" @change="applyFilters">
          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
        </el-select>
        <el-select v-model="query.status" placeholder="全部状态" clearable class="w-select" @change="applyFilters">
          <el-option label="已上架" :value="1" />
          <el-option label="已下架" :value="0" />
        </el-select>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
        <el-button text @click="resetFilters">重置</el-button>
      </div>
      <el-button type="primary" :icon="Plus" @click="router.push('/admin/artifacts/new')">新增文物</el-button>
    </section>

    <!-- 列表 -->
    <section class="panel glass">
      <div class="panel-meta">
        <span class="text-faint">共 <strong class="mono num">{{ total }}</strong> 件文物</span>
        <span class="text-faint">点击“上架 / 下架”开关即时生效，刷新展厅即可看到变化</span>
      </div>

      <el-table v-loading="loading" :data="items" class="table" empty-text="没有符合条件的文物，试试调整筛选或新增一件">
        <el-table-column label="封面" width="80">
          <template #default="{ row }">
            <el-image
              v-if="row.cover_url"
              :src="row.cover_url"
              :preview-src-list="[row.cover_url]"
              preview-teleported
              fit="cover"
              class="cover"
            >
              <template #error><div class="cover-fallback"><el-icon><Picture /></el-icon></div></template>
            </el-image>
            <div v-else class="cover-fallback"><el-icon><Picture /></el-icon></div>
          </template>
        </el-table-column>

        <el-table-column label="文物" min-width="176">
          <template #default="{ row }">
            <div class="cell-main">
              <strong>{{ row.name }}</strong>
              <span class="mono sub">#{{ row.code }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="分类 / 年代" min-width="128">
          <template #default="{ row }">
            <div class="cell-main">
              <span>{{ row.category || '未分类' }}</span>
              <span class="sub">{{ row.era || '年代未填' }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="讲解语音" min-width="148">
          <template #default="{ row }">
            <div v-if="row.audio" class="cell-main">
              <span class="ellipsis">{{ row.audio.name }}</span>
              <span class="sub mono">{{ formatDuration(row.audio.duration_sec) }}</span>
            </div>
            <span v-else class="text-faint">未绑定</span>
          </template>
        </el-table-column>

        <el-table-column label="模型资源" min-width="132">
          <template #default="{ row }">
            <div class="cell-main">
              <span class="mono ellipsis small">{{ fileName(row.model_path) }}</span>
              <span class="sub">{{ row.fragment_model_url ? '含预切碎片 GLB' : '实时碎裂（无碎片 GLB）' }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="排序" width="62" align="center">
          <template #default="{ row }">
            <span class="mono">{{ row.sort_order }}</span>
          </template>
        </el-table-column>

        <el-table-column label="上架" width="76" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 1"
              :loading="statusLoadingId === row.id"
              @change="(v) => toggleStatus(row, Boolean(v))"
            />
          </template>
        </el-table-column>

        <el-table-column label="更新时间" width="140">
          <template #default="{ row }">
            <span class="text-faint small">{{ formatDateTime(row.updated_at) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="158" fixed="right" class-name="op-col">
          <template #default="{ row }">
            <el-button text type="primary" size="small" :icon="EditPen" @click="router.push(`/admin/artifacts/${row.id}/edit`)">
              编辑
            </el-button>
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
  </div>
</template>

<script setup lang="ts">
/**
 * 文物管理列表
 * - 支持关键字 / 分类 / 状态筛选与分页；
 * - 开关直接调用 PATCH /admin/artifacts/{id}/status 上下架；
 * - 删除为逻辑删除（status=0），需二次确认。
 */
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, EditPen, Picture, Plus, Search } from '@element-plus/icons-vue'
import { adminArtifactApi, adminStatsApi, type ArtifactQuery } from '../../api'
import type { ArtifactInfo } from '../../types'
import { formatDateTime, formatDuration } from '../../utils/format'

const router = useRouter()

const loading = ref(false)
const items = ref<ArtifactInfo[]>([])
const total = ref(0)
const categories = ref<string[]>([])
const statusLoadingId = ref<number | null>(null)

const query = reactive<ArtifactQuery>({
  keyword: '',
  category: '',
  status: '',
  page: 1,
  page_size: 10,
})

/** 取路径中的文件名（用于展示模型文件名） */
function fileName(path: string): string {
  const i = path.lastIndexOf('/')
  return i === -1 ? path : path.slice(i + 1)
}

async function load() {
  loading.value = true
  try {
    // 空字符串参数不发给后端，避免状态筛选校验失败
    const params: ArtifactQuery = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    if (query.category) params.category = query.category as string
    if (query.status === 0 || query.status === 1) params.status = query.status
    const res = await adminArtifactApi.list(params)
    items.value = res.items
    total.value = res.total
  } catch (err) {
    ElMessage.error((err as Error).message || '列表加载失败')
  } finally {
    loading.value = false
  }
}

/** 查询条件变化：回到第 1 页 */
function applyFilters() {
  query.page = 1
  load()
}

function resetFilters() {
  query.keyword = ''
  query.category = ''
  query.status = ''
  query.page = 1
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

/** 上下架 */
async function toggleStatus(row: ArtifactInfo, online: boolean) {
  statusLoadingId.value = row.id
  try {
    const next = online ? 1 : 0
    await adminArtifactApi.setStatus(row.id, next)
    row.status = next
    ElMessage.success(online ? `《${row.name}》已上架` : `《${row.name}》已下架`)
  } catch (err) {
    ElMessage.error((err as Error).message || '状态更新失败')
  } finally {
    statusLoadingId.value = null
  }
}

/** 删除（逻辑删除） */
async function remove(row: ArtifactInfo) {
  try {
    await ElMessageBox.confirm(
      `确定删除《${row.name}》吗？删除后该文物会立即从展厅消失（逻辑删除，静态资源文件仍保留）。`,
      '删除文物',
      { confirmButtonText: '确认删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await adminArtifactApi.remove(row.id)
    ElMessage.success('文物已删除')
    // 当前页删空时回到上一页
    if (items.value.length === 1 && query.page > 1) query.page -= 1
    await load()
  } catch (err) {
    ElMessage.error((err as Error).message || '删除失败')
  }
}

async function loadCategories() {
  try {
    categories.value = (await adminStatsApi.get()).categories
  } catch {
    // 分类下拉加载失败不阻塞主流程
  }
}

onMounted(() => {
  loadCategories()
  load()
})
</script>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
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
  width: 230px;
}
.w-select {
  width: 138px;
}

.panel {
  padding: 14px 16px 16px;
}
.panel-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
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
/* 操作列：缩小文字按钮内边距与间距，避免“编辑 / 删除”被迫换行 */
.table :deep(.op-col .el-button.is-text) {
  padding: 4px 6px;
}
.table :deep(.op-col .el-button + .el-button) {
  margin-left: 2px;
}
.cover,
.cover-fallback {
  display: block;
  width: 50px;
  height: 50px;
  border-radius: 9px;
  border: 1px solid var(--srh-border);
  overflow: hidden;
}
.cover-fallback {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--srh-text-3);
  background: rgba(16, 32, 58, 0.6);
  font-size: 18px;
}
.cell-main {
  display: flex;
  flex-direction: column;
  line-height: 1.45;
  min-width: 0;
}
.cell-main strong {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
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
