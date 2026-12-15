<template>
  <div class="page-center status-page">
    <div class="status-card glass">
      <p class="eyebrow">LOST IN ORBIT · 404</p>
      <div class="code">404</div>
      <h2>这条航道不存在</h2>
      <p class="text-dim">你访问的页面可能已被移出轨道，或链接地址有误。</p>
      <div class="actions">
        <el-button type="primary" @click="goHome">返回首页</el-button>
        <el-button @click="router.replace('/exhibition')">前往 3D 展厅</el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/** 404 页面：未知路由 */
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const auth = useAuthStore()

function goHome() {
  if (!auth.isLoggedIn) return router.replace('/login')
  return router.replace(auth.isAdmin ? '/admin' : '/exhibition')
}
</script>

<style scoped>
.status-page {
  height: 100%;
  background:
    radial-gradient(700px 460px at 50% 30%, rgba(31, 86, 168, 0.3), transparent 65%),
    linear-gradient(160deg, #050a15 0%, #04070f 100%);
}
.status-card {
  width: min(520px, 100%);
  padding: 40px 36px;
  text-align: center;
  animation: srh-fade-up 0.45s ease both;
}
.code {
  font-family: var(--srh-mono);
  font-size: 78px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: 0.08em;
  background: linear-gradient(120deg, #7fe3ff, #3f8fff);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.status-card h2 {
  margin: 6px 0 12px;
  font-size: 22px;
  font-weight: 650;
}
.status-card p {
  margin: 0 0 24px;
  font-size: 13.5px;
  line-height: 1.9;
}
.actions {
  display: flex;
  justify-content: center;
  gap: 10px;
}
</style>
