<template>
  <div class="login-page">
    <!-- 背景装饰：星点 + 光晕 -->
    <div class="starfield" aria-hidden="true"></div>
    <div class="glow glow-a" aria-hidden="true"></div>
    <div class="glow glow-b" aria-hidden="true"></div>

    <div class="login-shell">
      <!-- 左侧品牌区 -->
      <section class="brand">
        <div class="brand-mark">
          <svg viewBox="0 0 64 64" width="46" height="46" aria-hidden="true">
            <defs>
              <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#7fe3ff" />
                <stop offset="1" stop-color="#2b7fe0" />
              </linearGradient>
            </defs>
            <polygon points="32,5 53,18 55,42 32,59 9,42 11,18" fill="none" stroke="url(#lg)" stroke-width="2" />
            <polygon points="32,17 44,24 45,39 32,48 19,39 20,24" fill="url(#lg)" opacity="0.9" />
            <ellipse cx="32" cy="32" rx="29" ry="10" fill="none" stroke="#7fe3ff" stroke-width="1.4" opacity="0.55" transform="rotate(-24 32 32)" />
          </svg>
          <div>
            <p class="eyebrow">PORT LEADING TO THE WORLD</p>
            <h1>港通天下</h1>
          </div>
        </div>
        <p class="brand-sub">中国港口历史 · 海洋文明叙事展厅</p>
        <p class="brand-desc">
          在环形浮雕长墙的展厅里，自由漫游、细看每一件诉说中国港口故事的文物。<br />
          选中文物可聆听讲解，按下 <kbd>F</kbd> 将其抬离展台拖拽把玩，也可以亲手击碎它，再一键复原。
        </p>
        <ul class="feature-list">
          <li>
            <span class="dot cyan"></span>
            <div>
              <strong>3D 展厅漫游</strong>
              <span>WASD + 鼠标指针锁定，第一人称自由行走</span>
            </div>
          </li>
          <li>
            <span class="dot amber"></span>
            <div>
              <strong>拾取 · 碎裂 · 重置</strong>
              <span>预切碎片与 three-pinata 实时 Voronoi 碎裂双路径</span>
            </div>
          </li>
          <li>
            <span class="dot violet"></span>
            <div>
              <strong>WebXR 网页 VR</strong>
              <span>支持头显直接进入展厅（需 HTTPS 或 localhost）</span>
            </div>
          </li>
        </ul>
        <div class="hint-card glass-soft">
          <p class="hint-title"><el-icon><InfoFilled /></el-icon> 演示账号</p>
          <div class="hint-grid mono">
            <span>管理员</span><code>admin / admin123</code>
            <span>普通用户</span><code>visitor / user123</code>
          </div>
          <p class="hint-note">管理员登录后可进入控制台管理文物、语音与用户；普通用户仅可进入展厅参观。</p>
        </div>
      </section>

      <!-- 右侧表单卡片 -->
      <section class="panel glass">
        <div class="panel-head">
          <p class="eyebrow">{{ mode === 'login' ? 'ACCESS TERMINAL' : 'NEW CADET' }}</p>
          <h2>{{ mode === 'login' ? '登录通行证' : '注册新通行证' }}</h2>
          <p class="panel-sub">{{ mode === 'login' ? '使用你的馆员或访客账号进入展厅' : '注册后默认为普通访客，仅可进入展厅参观' }}</p>
        </div>

        <div v-if="allowRegister" class="mode-switch">
          <button type="button" :class="{ active: mode === 'login' }" @click="switchMode('login')">登录</button>
          <button type="button" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册</button>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          size="large"
          class="login-form"
          @submit.prevent="handleSubmit"
        >
          <el-form-item label="用户名" prop="username">
            <el-input v-model.trim="form.username" placeholder="请输入用户名" autocomplete="username" :prefix-icon="User" clearable />
          </el-form-item>
          <el-form-item v-if="mode === 'register'" label="昵称（可选）" prop="nickname">
            <el-input v-model.trim="form.nickname" placeholder="展示在展厅右上角的名字" :prefix-icon="Postcard" maxlength="32" />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="请输入密码"
              :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
              :prefix-icon="Lock"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-form-item v-if="mode === 'register'" label="确认密码" prop="confirm">
            <el-input
              v-model="form.confirm"
              type="password"
              show-password
              placeholder="请再次输入密码"
              autocomplete="new-password"
              :prefix-icon="Lock"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>

          <el-button type="primary" size="large" class="submit-btn" :loading="submitting" native-type="submit" @click.prevent="handleSubmit">
            {{ mode === 'login' ? '进入展厅' : '注册并前往登录' }}
            <el-icon class="el-icon--right"><Right /></el-icon>
          </el-button>
        </el-form>

        <p class="panel-foot text-faint">
          登录即表示遵守展厅参观守则：爱护文物，破碎后记得重置。
        </p>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 登录 / 注册页面
 * - 读取 /auth/config 判断是否开放自助注册；
 * - 登录成功后按角色跳转：管理员 → /admin，普通用户 → /exhibition（或 ?redirect= 指定地址）；
 * - ?expired=1 表示 token 过期被拦截回来，给出提示。
 */
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { InfoFilled, Lock, Postcard, Right, User } from '@element-plus/icons-vue'
import { authApi } from '../api'
import { useAuthStore } from '../stores/auth'

type Mode = 'login' | 'register'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const mode = ref<Mode>('login')
const allowRegister = ref(true)
const submitting = ref(false)
const formRef = ref<FormInstance>()

const form = reactive({
  username: '',
  nickname: '',
  password: '',
  confirm: '',
})

const rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 32, message: '用户名长度需在 3–32 位之间', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_]+$/, message: '用户名只能包含字母、数字和下划线', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 64, message: '密码长度需在 6–64 位之间', trigger: 'blur' },
  ],
  confirm: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value !== form.password) callback(new Error('两次输入的密码不一致'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
}

function switchMode(next: Mode) {
  mode.value = next
  formRef.value?.clearValidate()
}

// 切换到登录时清空确认密码，避免干扰
watch(mode, () => {
  form.confirm = ''
})

function targetAfterLogin(role: string): string {
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  // 只允许站内相对路径，避免开放重定向
  if (redirect && redirect.startsWith('/') && !redirect.startsWith('//') && !redirect.startsWith('/login')) {
    // 普通用户不允许被重定向进管理后台
    if (role !== 'admin' && redirect.startsWith('/admin')) return '/exhibition'
    return redirect
  }
  return role === 'admin' ? '/admin' : '/exhibition'
}

async function handleSubmit() {
  if (submitting.value) return
  const formEl = formRef.value
  if (!formEl) return
  const valid = await formEl.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    if (mode.value === 'register') {
      await auth.register({
        username: form.username,
        password: form.password,
        nickname: form.nickname || undefined,
      })
      ElMessage.success('注册成功，请使用新账号登录')
      mode.value = 'login'
      form.password = ''
      form.confirm = ''
      return
    }
    const user = await auth.login(form.username, form.password)
    ElMessage.success(`欢迎回来，${user.nickname || user.username}`)
    await router.replace(targetAfterLogin(user.role))
  } catch (error) {
    ElMessage.error((error as Error).message || '操作失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  if (route.query.expired) ElMessage.warning('登录已过期，请重新登录')
  try {
    const cfg = await authApi.config()
    allowRegister.value = cfg.allow_register
    if (!cfg.allow_register) mode.value = 'login'
  } catch {
    // 后端不可用时保持默认（允许注册入口展示，提交时再提示具体错误）
  }
})
</script>

<style scoped>
.login-page {
  position: relative;
  height: 100%;
  overflow: auto;
  background:
    radial-gradient(1000px 620px at 12% 8%, rgba(31, 86, 168, 0.35), transparent 60%),
    radial-gradient(900px 600px at 92% 90%, rgba(18, 60, 120, 0.4), transparent 62%),
    linear-gradient(160deg, #050a15 0%, #04070f 55%, #060c19 100%);
}

/* 用重复径向渐变模拟星点 */
.starfield {
  position: fixed;
  inset: 0;
  pointer-events: none;
  background-image:
    radial-gradient(1.2px 1.2px at 20% 30%, rgba(210, 232, 255, 0.85), transparent 100%),
    radial-gradient(1px 1px at 70% 18%, rgba(180, 214, 255, 0.7), transparent 100%),
    radial-gradient(1.4px 1.4px at 84% 64%, rgba(255, 255, 255, 0.7), transparent 100%),
    radial-gradient(1px 1px at 34% 82%, rgba(160, 208, 255, 0.65), transparent 100%),
    radial-gradient(1.3px 1.3px at 55% 48%, rgba(255, 255, 255, 0.5), transparent 100%),
    radial-gradient(1px 1px at 10% 60%, rgba(190, 222, 255, 0.6), transparent 100%),
    radial-gradient(1.1px 1.1px at 93% 22%, rgba(200, 230, 255, 0.65), transparent 100%);
  background-size: 520px 520px, 380px 380px, 640px 640px, 460px 460px, 300px 300px, 560px 560px, 420px 420px;
  opacity: 0.9;
  animation: star-drift 90s linear infinite alternate;
}

@keyframes star-drift {
  from {
    background-position: 0 0, 0 0, 0 0, 0 0, 0 0, 0 0, 0 0;
  }
  to {
    background-position: 60px 40px, -40px 60px, 50px -30px, -60px -20px, 30px 30px, -30px 50px, 40px -40px;
  }
}

.glow {
  position: fixed;
  border-radius: 50%;
  filter: blur(80px);
  opacity: 0.5;
  pointer-events: none;
}
.glow-a {
  width: 380px;
  height: 380px;
  left: -120px;
  bottom: -140px;
  background: #1a4fa8;
}
.glow-b {
  width: 320px;
  height: 320px;
  right: -100px;
  top: -120px;
  background: #0f6ea8;
}

.login-shell {
  position: relative;
  z-index: 1;
  min-height: 100%;
  max-width: 1180px;
  margin: 0 auto;
  padding: 48px 28px;
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(360px, 420px);
  gap: 56px;
  align-items: center;
}

/* ---------- 左侧品牌 ---------- */
.brand {
  animation: srh-fade-up 0.6s ease both;
}
.brand-mark {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 10px;
}
.brand-mark h1 {
  margin: 2px 0 0;
  font-size: 46px;
  line-height: 1.05;
  letter-spacing: 0.14em;
  font-weight: 700;
  background: linear-gradient(120deg, #ffffff 10%, #9fdcff 55%, #4aa8ff 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.brand-sub {
  margin: 6px 0 18px;
  font-size: 18px;
  letter-spacing: 0.32em;
  color: var(--srh-text-2);
}
.brand-desc {
  margin: 0 0 26px;
  max-width: 520px;
  color: #b6c8e2;
  font-size: 14.5px;
  line-height: 1.9;
}
kbd {
  display: inline-block;
  padding: 0 7px;
  border-radius: 5px;
  border: 1px solid var(--srh-border-strong);
  background: rgba(70, 200, 255, 0.12);
  color: var(--srh-accent);
  font-family: var(--srh-mono);
  font-size: 12px;
  line-height: 20px;
}

.feature-list {
  list-style: none;
  margin: 0 0 26px;
  padding: 0;
  display: grid;
  gap: 12px;
  max-width: 520px;
}
.feature-list li {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 12px 14px;
  border-radius: 12px;
  border: 1px solid rgba(96, 170, 255, 0.12);
  background: rgba(10, 22, 42, 0.46);
}
.feature-list strong {
  display: block;
  font-size: 14px;
  color: var(--srh-text);
  font-weight: 600;
}
.feature-list span {
  font-size: 12.5px;
  color: var(--srh-text-3);
}
.dot {
  flex: none;
  width: 8px;
  height: 8px;
  margin-top: 7px;
  border-radius: 50%;
}
.dot.cyan {
  background: #46c8ff;
  box-shadow: 0 0 10px #46c8ff;
}
.dot.amber {
  background: #ffb454;
  box-shadow: 0 0 10px #ffb454;
}
.dot.violet {
  background: #9b8cff;
  box-shadow: 0 0 10px #9b8cff;
}

.hint-card {
  max-width: 520px;
  padding: 14px 16px;
}
.hint-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 8px;
  font-size: 12.5px;
  color: var(--srh-text-2);
  letter-spacing: 0.08em;
}
.hint-grid {
  display: grid;
  grid-template-columns: 76px 1fr;
  gap: 6px 10px;
  font-size: 13px;
  color: var(--srh-text-2);
}
.hint-grid code {
  color: var(--srh-accent);
  background: rgba(70, 200, 255, 0.08);
  border: 1px solid rgba(70, 200, 255, 0.2);
  border-radius: 6px;
  padding: 1px 8px;
  width: fit-content;
}
.hint-note {
  margin: 10px 0 0;
  font-size: 12px;
  color: var(--srh-text-3);
}

/* ---------- 右侧表单 ---------- */
.panel {
  padding: 30px 30px 26px;
  box-shadow: 0 24px 70px rgba(0, 0, 0, 0.5), inset 0 1px 0 rgba(255, 255, 255, 0.05);
  animation: srh-fade-up 0.6s 0.08s ease both;
}
.panel-head h2 {
  margin: 6px 0 6px;
  font-size: 24px;
  font-weight: 650;
  letter-spacing: 0.04em;
}
.panel-sub {
  margin: 0 0 18px;
  color: var(--srh-text-3);
  font-size: 13px;
}

.mode-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 4px;
  border-radius: 10px;
  background: rgba(6, 14, 28, 0.75);
  border: 1px solid var(--srh-border);
  margin-bottom: 18px;
}
.mode-switch button {
  border: 0;
  background: transparent;
  color: var(--srh-text-2);
  padding: 8px 0;
  border-radius: 7px;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s;
}
.mode-switch button.active {
  background: linear-gradient(180deg, rgba(63, 169, 255, 0.3), rgba(31, 127, 214, 0.2));
  color: #fff;
  box-shadow: inset 0 0 0 1px rgba(96, 184, 255, 0.45);
}

.login-form :deep(.el-form-item) {
  margin-bottom: 16px;
}
.login-form :deep(.el-input__wrapper) {
  background: rgba(6, 14, 28, 0.7);
}
.submit-btn {
  width: 100%;
  margin-top: 4px;
  height: 44px;
  font-size: 15px;
  letter-spacing: 0.08em;
  background: linear-gradient(120deg, #1f7fd6, #2fa6e8);
  border: none;
  box-shadow: 0 8px 24px rgba(31, 127, 214, 0.35);
}
.panel-foot {
  margin: 16px 0 0;
  text-align: center;
  font-size: 12px;
}

@media (max-width: 960px) {
  .login-shell {
    grid-template-columns: 1fr;
    gap: 28px;
    padding: 28px 18px 40px;
  }
  .brand-mark h1 {
    font-size: 36px;
  }
  .feature-list,
  .hint-card {
    display: none;
  }
}
</style>
