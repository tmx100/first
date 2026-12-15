<template>
  <div class="page-center status-page">
    <div class="status-card glass">
      <p class="eyebrow">ACCESS DENIED · 403</p>
      <div class="code">403</div>
      <h2>权限不足，无法进入该区域</h2>
      <p class="text-dim">
        管理后台仅对管理员开放。当前账号为普通访客，可以前往 3D 展厅参观；<br />
        如需管理文物、语音与用户，请使用管理员账号登录。
      </p>
      <div class="actions">
        <el-button type="primary" @click="router.replace('/exhibition')">前往 3D 展厅</el-button>
        <el-button @click="switchAccount">切换账号</el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/** 403 无权限页面：普通用户误入 /admin 时展示 */
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const auth = useAuthStore()

function switchAccount() {
  auth.clear()
  void router.replace('/login')
}
</script>

<style scoped>
.status-page {
  height: 100%;
  background:
    radial-gradient(700px 460px at 50% 30%, rgba(160, 62, 70, 0.22), transparent 65%),
    linear-gradient(160deg, #050a15 0%, #04070f 100%);
}
.status-card {
  width: min(560px, 100%);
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
  background: linear-gradient(120deg, #ff9aa5, #ffb454);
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
