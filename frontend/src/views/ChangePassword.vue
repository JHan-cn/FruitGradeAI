<template>
  <div class="pwd-page">
    <div class="pwd-card">
      <div class="brand">
        <div class="logo">🍎</div>
        <h2>{{ forced ? '请先修改密码' : '修改密码' }}</h2>
        <p class="sub">
          {{
            forced
              ? '账号首次登录或密码被管理员重置，需先设置新密码后才能继续使用系统'
              : `当前账号：${store.user?.username || ''}`
          }}
        </p>
      </div>
      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <el-form-item label="原密码">
          <el-input v-model="form.oldPassword" size="large" type="password" show-password placeholder="请输入当前密码" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input
            v-model="form.newPassword"
            size="large"
            type="password"
            show-password
            placeholder="8-64 位，需同时包含字母和数字"
          />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input
            v-model="form.confirmPassword"
            size="large"
            type="password"
            show-password
            placeholder="请再次输入新密码"
            @keyup.enter="submit"
          />
        </el-form-item>
        <div class="tip">密码需 8-64 位，同时包含字母和数字，不能含空格。</div>
        <div class="actions">
          <el-button v-if="!forced" size="large" @click="router.push('/dashboard')">返回</el-button>
          <el-button type="primary" size="large" :loading="saving" class="submit-btn" @click="submit">
            确认修改
          </el-button>
        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { useUserStore } from '../stores/user'

const router = useRouter()
const store = useUserStore()
const saving = ref(false)
const form = reactive({ oldPassword: '', newPassword: '', confirmPassword: '' })

const forced = computed(() => Boolean(store.user?.must_change_password))

function validate() {
  if (!form.oldPassword) return '请输入原密码'
  if (form.newPassword.length < 8 || form.newPassword.length > 64) return '新密码长度需为 8-64 位'
  if (!/^(?=.*[A-Za-z])(?=.*\d)\S+$/.test(form.newPassword)) return '新密码需同时包含字母和数字，不能含空格'
  if (form.newPassword === form.oldPassword) return '新密码不能与原密码相同'
  if (form.newPassword !== form.confirmPassword) return '两次输入的新密码不一致'
  return ''
}

async function submit() {
  const error = validate()
  if (error) {
    ElMessage.warning(error)
    return
  }
  saving.value = true
  try {
    await api.changePassword({ old_password: form.oldPassword, new_password: form.newPassword })
    ElMessage.success('密码已修改')
    // 重新拉取用户信息，清掉“必须改密”标记
    await store.fetchMe().catch(() => {})
    if (store.user) store.user.must_change_password = false
    router.replace('/dashboard')
  } catch (e) {
    /* 错误提示由拦截器处理 */
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.pwd-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #e8f5e9 0%, #f1f8e9 45%, #fff8e1 100%);
}
.pwd-card {
  width: 420px;
  padding: 32px 32px 24px;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 18px 48px rgba(34, 84, 40, 0.12);
}
.brand {
  text-align: center;
  margin-bottom: 18px;
}
.logo {
  font-size: 40px;
  line-height: 1;
}
.brand h2 {
  margin: 10px 0 6px;
  font-size: 20px;
  color: #1f2d3d;
}
.sub {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: #8a9aa8;
}
.tip {
  margin: -2px 0 14px;
  font-size: 12px;
  color: #8a9aa8;
}
.actions {
  display: flex;
  gap: 10px;
}
.submit-btn {
  flex: 1;
}
</style>