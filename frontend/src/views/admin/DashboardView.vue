<template>
  <div class="dash">
    <!-- 顶部统计卡片 -->
    <section class="stat-grid">
      <article v-for="card in statCards" :key="card.key" class="stat-card glass" :class="card.tone">
        <div class="stat-top">
          <span class="stat-label">{{ card.label }}</span>
          <span class="stat-icon"><el-icon><component :is="card.icon" /></el-icon></span>
        </div>
        <strong class="stat-value mono">{{ card.value }}</strong>
        <span class="stat-hint">{{ card.hint }}</span>
      </article>
    </section>

    <div class="dash-cols">
      <!-- 最近更新的文物 -->
      <section class="panel glass">
        <header class="panel-head">
          <div>
            <p class="eyebrow">RECENT UPDATES</p>
            <h2>最近更新的文物</h2>
          </div>
          <el-button text type="primary" @click="router.push('/admin/artifacts')">
            全部文物<el-icon class="el-icon--right"><ArrowRight /></el-icon>
          </el-button>
        </header>

        <el-table v-loading="loading" :data="stats?.recent_artifacts ?? []" class="dash-table" empty-text="暂无文物数据">
          <el-table-column prop="code" label="编号" min-width="172">
            <template #default="{ row }">
              <span class="mono code">{{ row.code }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
          <el-table-column prop="category" label="分类" width="110">
            <template #default="{ row }">
              <span class="text-dim">{{ row.category || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <span class="state" :class="row.status === 1 ? 'on' : 'off'">
                {{ row.status === 1 ? '已上架' : '已下架' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="160">
            <template #default="{ row }">
              <span class="text-faint">{{ formatDateTime(row.updated_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" fixed="right">
            <template #default="{ row }">
              <el-button text type="primary" size="small" @click="router.push(`/admin/artifacts/${row.id}/edit`)">
                编辑
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <!-- 右侧：快捷入口 + 分类分布 -->
      <aside class="side-col">
        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">QUICK ACTIONS</p>
              <h2>快捷操作</h2>
            </div>
          </header>
          <div class="quick-list">
            <button v-for="q in quickActions" :key="q.to" type="button" class="quick-item glass-soft" @click="router.push(q.to)">
              <span class="quick-icon"><el-icon><component :is="q.icon" /></el-icon></span>
              <span class="quick-text">
                <strong>{{ q.title }}</strong>
                <small>{{ q.desc }}</small>
              </span>
              <el-icon class="quick-arrow"><ArrowRight /></el-icon>
            </button>
          </div>
        </section>

        <section class="panel glass">
          <header class="panel-head">
            <div>
              <p class="eyebrow">CATEGORIES</p>
              <h2>馆藏分类</h2>
            </div>
          </header>
          <div v-if="stats?.categories?.length" class="cat-tags">
            <span v-for="c in stats.categories" :key="c" class="cat-tag">{{ c }}</span>
          </div>
          <p v-else class="text-faint empty-line">还没有分类，新增文物时填写“分类”即可出现。</p>
        </section>

        <section class="panel glass tip">
          <p class="eyebrow">TIP</p>
          <p class="tip-text">
            上下架状态与展厅实时联动：文物设为<strong>已下架</strong>后，刷新 3D 展厅即刻移除该展品；
            <strong>展厅引导语音</strong>同一时间只有一条处于启用状态。
          </p>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 数据概览页
 * - 拉取 /admin/stats：文物总数 / 上架数 / 语音数 / 用户数、分类列表、最近更新 5 条；
 * - 提供常用操作入口，避免管理员在多个菜单之间来回切换。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  Collection,
  Headset,
  Microphone,
  Picture,
  Star,
  Upload,
  UserFilled,
} from '@element-plus/icons-vue'
import { adminStatsApi } from '../../api'
import type { AdminStats } from '../../types'
import { formatDateTime } from '../../utils/format'

const router = useRouter()
const loading = ref(false)
const stats = ref<AdminStats | null>(null)

/** 顶部四张统计卡 */
const statCards = computed(() => {
  const s = stats.value
  return [
    {
      key: 'artifacts',
      label: '文物总数',
      value: s ? s.artifact_total : '—',
      hint: s ? `其中已上架 ${s.artifact_online} 件 · 下架 ${s.artifact_total - s.artifact_online} 件` : '加载中…',
      icon: Collection,
      tone: 'cyan',
    },
    {
      key: 'online',
      label: '展厅在展',
      value: s ? s.artifact_online : '—',
      hint: '刷新展厅后生效的在线展品数量',
      icon: Star,
      tone: 'amber',
    },
    {
      key: 'audios',
      label: '语音资源',
      value: s ? s.audio_total : '—',
      hint: '包含展厅引导语音与文物讲解语音',
      icon: Headset,
      tone: 'violet',
    },
    {
      key: 'users',
      label: '注册用户',
      value: s ? s.user_total : '—',
      hint: '含管理员与普通访客账号',
      icon: UserFilled,
      tone: 'green',
    },
  ]
})

/** 快捷操作 */
const quickActions = [
  { to: '/admin/artifacts/new', title: '新增文物', desc: '填写资料并上传 GLB 模型与封面', icon: Collection },
  { to: '/admin/audios', title: '上传语音', desc: 'MP3 讲解 / 展厅引导语音', icon: Microphone },
  { to: '/admin/artifacts', title: '管理文物列表', desc: '上下架、编辑与移除展品', icon: Picture },
  { to: '/admin/users', title: '用户管理', desc: '调整角色与启用状态', icon: UserFilled },
]

async function load() {
  loading.value = true
  try {
    stats.value = await adminStatsApi.get()
  } catch (err) {
    ElMessage.error((err as Error).message || '统计数据加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.dash {
  display: flex;
  flex-direction: column;
  gap: 18px;
  animation: srh-fade-up 0.35s ease both;
}

/* ---------------- 统计卡 ---------------- */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.stat-card {
  position: relative;
  overflow: hidden;
  padding: 16px 18px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.stat-card::after {
  content: '';
  position: absolute;
  inset: auto -30px -46px auto;
  width: 130px;
  height: 130px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--tone-glow, rgba(70, 200, 255, 0.22)), transparent 68%);
  pointer-events: none;
}
.stat-card.cyan {
  --tone: #46c8ff;
  --tone-glow: rgba(70, 200, 255, 0.24);
}
.stat-card.amber {
  --tone: #ffb454;
  --tone-glow: rgba(255, 180, 84, 0.22);
}
.stat-card.violet {
  --tone: #a48cff;
  --tone-glow: rgba(164, 140, 255, 0.22);
}
.stat-card.green {
  --tone: #58e0a5;
  --tone-glow: rgba(88, 224, 165, 0.2);
}
.stat-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.stat-label {
  font-size: 12px;
  letter-spacing: 0.12em;
  color: var(--srh-text-2);
}
.stat-icon {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  color: var(--tone);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(96, 170, 255, 0.16);
}
.stat-value {
  font-size: 34px;
  font-weight: 700;
  line-height: 1.15;
  color: var(--tone);
  text-shadow: 0 0 22px var(--tone-glow);
}
.stat-hint {
  font-size: 11.5px;
  color: var(--srh-text-3);
  line-height: 1.5;
}

/* ---------------- 双栏 ---------------- */
.dash-cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 16px;
  align-items: start;
}
.panel {
  padding: 18px 20px 16px;
  min-width: 0;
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
.dash-table {
  width: 100%;
}
.code {
  color: #8fd8ff;
  font-size: 12.5px;
}
.state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
}
.state::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 8px currentColor;
}
.state.on {
  color: var(--srh-success);
}
.state.off {
  color: var(--srh-text-3);
}

/* ---------------- 右侧栏 ---------------- */
.side-col {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.quick-list {
  display: grid;
  gap: 8px;
}
.quick-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  color: var(--srh-text);
  background: rgba(16, 32, 58, 0.5);
  border: 1px solid var(--srh-border);
  border-radius: 10px;
  cursor: pointer;
  text-align: left;
  font-family: inherit;
  transition: border-color 0.18s ease, transform 0.18s ease, background 0.18s ease;
}
.quick-item:hover {
  border-color: var(--srh-border-strong);
  background: rgba(24, 50, 86, 0.6);
  transform: translateX(3px);
}
.quick-icon {
  flex: none;
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  color: var(--srh-accent);
  background: rgba(70, 200, 255, 0.12);
  font-size: 16px;
}
.quick-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  line-height: 1.4;
}
.quick-text strong {
  font-size: 13px;
  font-weight: 600;
}
.quick-text small {
  font-size: 11px;
  color: var(--srh-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.quick-arrow {
  color: var(--srh-text-3);
  font-size: 13px;
}
.cat-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.cat-tag {
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 12px;
  color: #bfe6ff;
  background: rgba(70, 200, 255, 0.1);
  border: 1px solid rgba(70, 200, 255, 0.26);
}
.empty-line {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.7;
}
.tip {
  border-style: dashed;
}
.tip-text {
  margin: 6px 0 0;
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--srh-text-2);
}
.tip-text strong {
  color: #cfe9ff;
  font-weight: 600;
}

@media (max-width: 1180px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .dash-cols {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 560px) {
  .stat-grid {
    grid-template-columns: 1fr;
  }
}
</style>
