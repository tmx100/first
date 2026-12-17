<template>
  <div class="page">
    <!-- 筛选条 -->
    <section class="toolbar glass">
      <div class="filters">
        <el-input
          v-model.trim="query.keyword"
          placeholder="搜索用户名 / 昵称"
          clearable
          class="w-keyword"
          :prefix-icon="Search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.role" placeholder="全部角色" clearable class="w-select" @change="applyFilters">
          <el-option label="管理员" value="admin" />
          <el-option label="普通用户" value="user" />
        </el-select>
        <el-select v-model="query.status" placeholder="全部状态" clearable class="w-select" @change="applyFilters">
          <el-option label="正常" :value="1" />
          <el-option label="已禁用" :value="0" />
        </el-select>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
        <el-button text @click="resetFilters">重置</el-button>
      </div>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </section>

    <!-- 列表 -->
    <section class="panel glass">
      <div class="panel-meta">
        <span class="text-faint">共 <strong class="mono num">{{ total }}</strong> 个账号</span>
        <span class="text-faint">系统会保护当前登录账号与最后一名启用中的管理员，避免误操作把自己锁在门外</span>
      </div>

      <el-table v-loading="loading" :data="items" class="table" empty-text="没有符合条件的用户">
        <el-table-column label="用户" min-width="200">
          <template #default="{ row }">
            <div class="user-cell">
              <span class="mini-avatar" :class="row.role">{{ (row.nickname || row.username).slice(0, 1).toUpperCase() }}</span>
              <div class="user-text">
                <strong>
                  {{ row.nickname || row.username }}
                  <em v-if="row.id === auth.user?.id" class="self-tag">我</em>
                </strong>
                <span class="mono sub">@{{ row.username }} · UID {{ row.id }}</span>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="角色" width="150">
          <template #default="{ row }">
            <el-select
              :model-value="row.role"
              size="small"
              class="role-select"
              :disabled="row.id === auth.user?.id || roleLoadingId === row.id"
              :loading="roleLoadingId === row.id"
              @change="(v) => changeRole(row, v as string)"
            >
              <el-option label="管理员" value="admin" />
              <el-option label="普通用户" value="user" />
            </el-select>
          </template>
        </el-table-column>

        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 1"
              :disabled="row.id === auth.user?.id"
              :loading="statusLoadingId === row.id"
              @change="(v) => changeStatus(row, Boolean(v))"
            />
          </template>
        </el-table-column>

        <el-table-column label="最近登录" width="160">
          <template #default="{ row }">
            <span class="text-faint small">{{ formatDateTime(row.last_login_at) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="注册时间" width="160">
          <template #default="{ row }">
            <span class="text-faint small">{{ formatDateTime(row.created_at) }}</span>
          </template>
        </el-table-column>

        <el-table-column label="权限说明" min-width="190">
          <template #default="{ row }">
            <span v-if="row.role === 'admin'" class="perm admin">可进入控制台：文物 / 语音 / 用户管理</span>
            <span v-else class="perm">仅可进入 3D 展厅参观与交互</span>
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
 * 用户管理
 * - 支持关键字 / 角色 / 状态筛选与分页；
 * - 可直接切换普通用户 ↔ 管理员，以及启用 / 禁用账号；
 * - 当前登录账号的角色与状态不允许改（后端同样有校验，这里提前禁用开关）；
 * - 后端返回的业务错误（如“系统至少需要保留一名启用的管理员”）直接提示。
 */
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import { adminUserApi } from '../../api'
import type { UserInfo } from '../../types'
import { useAuthStore } from '../../stores/auth'
import { formatDateTime } from '../../utils/format'

const auth = useAuthStore()

const loading = ref(false)
const items = ref<UserInfo[]>([])
const total = ref(0)
const statusLoadingId = ref<number | null>(null)
const roleLoadingId = ref<number | null>(null)

const query = reactive<{
  keyword: string
  role: string
  status: number | ''
  page: number
  page_size: number
}>({
  keyword: '',
  role: '',
  status: '',
  page: 1,
  page_size: 10,
})

async function load() {
  loading.value = true
  try {
    const params: { keyword?: string; role?: string; status?: number; page: number; page_size: number } = {
      page: query.page,
      page_size: query.page_size,
    }
    if (query.keyword) params.keyword = query.keyword
    if (query.role) params.role = query.role
    if (query.status === 0 || query.status === 1) params.status = query.status
    const res = await adminUserApi.list(params)
    items.value = res.items
    total.value = res.total
  } catch (err) {
    ElMessage.error((err as Error).message || '用户列表加载失败')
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
  query.role = ''
  query.status = ''
  query.page = 1
  load()
}
function onSizeChange() {
  query.page = 1
  load()
}

/** 启用 / 禁用账号 */
async function changeStatus(row: UserInfo, enabled: boolean) {
  if (!enabled) {
    try {
      await ElMessageBox.confirm(
        `禁用后 @${row.username} 将无法登录，已登录的会话会在下次请求时被拒绝。确定禁用吗？`,
        '禁用账号',
        { confirmButtonText: '确认禁用', cancelButtonText: '取消', type: 'warning' },
      )
    } catch {
      return
    }
  }
  statusLoadingId.value = row.id
  try {
    const updated = await adminUserApi.setStatus(row.id, enabled ? 1 : 0)
    row.status = updated.status
    ElMessage.success(enabled ? `@${row.username} 已恢复正常` : `@${row.username} 已被禁用`)
  } catch (err) {
    ElMessage.error((err as Error).message || '状态更新失败')
  } finally {
    statusLoadingId.value = null
  }
}

/** 调整角色（普通用户 ↔ 管理员） */
async function changeRole(row: UserInfo, nextRole: string) {
  const nextLabel = nextRole === 'admin' ? '管理员' : '普通用户'
  try {
    await ElMessageBox.confirm(
      `确定将 @${row.username} 调整为「${nextLabel}」吗？${
        nextRole === 'admin' ? '调整后该账号可进入控制台管理文物、语音与用户。' : '调整后将失去控制台访问权限。'
      }`,
      '调整角色',
      { confirmButtonText: '确认调整', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  roleLoadingId.value = row.id
  try {
    const updated = await adminUserApi.setRole(row.id, nextRole)
    row.role = updated.role
    ElMessage.success(`@${row.username} 的角色已更新为「${nextLabel}」`)
  } catch (err) {
    ElMessage.error((err as Error).message || '角色调整失败')
  } finally {
    roleLoadingId.value = null
  }
}

onMounted(load)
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
  width: 132px;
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

.user-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.mini-avatar {
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 14px;
  color: #04121f;
  background: linear-gradient(140deg, #9dd6ff, #4d8fd6);
  box-shadow: 0 0 12px rgba(70, 200, 255, 0.25);
}
.mini-avatar.admin {
  background: linear-gradient(140deg, #ffd08a, #e08a2c);
  box-shadow: 0 0 12px rgba(255, 180, 84, 0.3);
}
.user-text {
  display: flex;
  flex-direction: column;
  line-height: 1.45;
  min-width: 0;
}
.user-text strong {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: var(--srh-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.self-tag {
  flex: none;
  font-style: normal;
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 999px;
  color: #04121f;
  background: var(--srh-accent);
  line-height: 1.5;
}
.sub {
  font-size: 11.5px;
  color: var(--srh-text-3);
}
.small {
  font-size: 12px;
}
.role-select {
  width: 112px;
}
.perm {
  font-size: 12.5px;
  color: var(--srh-text-2);
}
.perm.admin {
  color: #ffd9a3;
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
