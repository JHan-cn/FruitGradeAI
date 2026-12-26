<template>
  <div class="login-page">
    <div class="login-card">
      <div class="brand">
        <div class="logo">🍎</div>
        <h2>水果智能分级分类系统</h2>
        <p class="sub">图片识别 · 分类 · 品质分级</p>
      </div>
      <el-form :model="form" @submit.prevent="submit">
        <el-form-item>
          <el-input v-model="form.username" size="large" placeholder="用户名" :prefix-icon="User" />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="form.password"
            size="large"
            type="password"
            show-password
            placeholder="密码"
            :prefix-icon="Lock"
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-button type="primary" size="large" :loading="loading" class="submit-btn" @click="submit">
          登 录
        </el-button>
      </el-form>
      <p class="tip">默认账号：admin / Admin@123　·　operator / Operator@123</p>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useUserStore } from '../stores/user'

const router = useRouter()
const store = useUserStore()
const loading = ref(false)
const form = reactive({ username: 'admin', password: 'Admin@123' })

async function submit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await store.login(form.username, form.password)
    ElMessage.success('登录成功')
    router.push('/dashboard')
  } catch (e) {
    /* 错误提示由拦截器处理 */
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #e8f5e9 0%, #f1f8e9 45%, #fff8e1 100%);
}
.login-card {
  width: 400px;
  padding: 36px 32px 24px;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 18px 48px rgba(34, 84, 40, 0.12);
}
.brand {
  text-align: center;
  margin-bottom: 24px;
}
.logo {
  font-size: 44px;
  line-height: 1;
}
.brand h2 {
  margin: 12px 0 6px;
  font-size: 20px;
  color: #1f2d3d;
}
.sub {
  margin: 0;
  font-size: 13px;
  color: #8a9aa8;
}
.submit-btn {
  width: 100%;
  margin-top: 4px;
}
.tip {
  margin: 18px 0 0;
  font-size: 12px;
  color: #9aa8b5;
  text-align: center;
}
</style>