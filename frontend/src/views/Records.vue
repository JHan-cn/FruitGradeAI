<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="任务号" clearable style="width: 200px" @keyup.enter="load(1)" />
      <el-select v-model="status" placeholder="全部状态" clearable style="width: 140px">
        <el-option label="排队中" value="PENDING" />
        <el-option label="处理中" value="PROCESSING" />
        <el-option label="成功" value="SUCCESS" />
        <el-option label="失败" value="FAILED" />
        <el-option label="未检出" value="SKIPPED" />
        <el-option label="已取消" value="CANCELLED" />
      </el-select>
      <el-button type="primary" @click="load(1)">查询</el-button>
      <el-button @click="reset">重置</el-button>
      <el-button type="success" plain @click="$router.push('/detect')">新建检测</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" size="small" @row-dblclick="goDetail">
      <el-table-column prop="task_no" label="任务号" width="170" align="center" />
      <el-table-column label="图片" width="90" align="center">
        <template #default="{ row }">
          <el-image
            v-if="row.image_url"
            :src="authFileUrl(row.image_url)"
            :preview-src-list="[authFileUrl(row.image_url)]"
            fit="cover"
            style="width: 52px; height: 40px; border-radius: 4px"
            preview-teleported
          />
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.status)">{{ statusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="result_count" label="目标数" width="80" align="center" />
      <el-table-column label="最高等级" width="96" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.top_grade" size="small" :type="gradeType(row.top_grade)">{{ row.top_grade }}</el-tag>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="160" align="center">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="水果名称" min-width="110" align="center">
        <template #default="{ row }">
          <span v-if="row.fruit_names && row.fruit_names.length">{{ row.fruit_names.join(" / ") }}</span>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right" align="center">
        <template #default="{ row }">
          <el-button link type="primary" @click="goDetail(row)">详情</el-button>
          <el-button link type="warning" @click="retry(row)">重试</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      style="margin-top: 14px; justify-content: flex-end"
      layout="total, sizes, prev, pager, next"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      :page-sizes="[10, 20, 50]"
      @current-change="load"
      @size-change="onSizeChange"
    />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, authFileUrl } from '../api'

const router = useRouter()
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const keyword = ref('')
const status = ref('')
const loading = ref(false)

function statusText(value) {
  return { PENDING: '排队中', PROCESSING: '处理中', SUCCESS: '成功', FAILED: '失败', SKIPPED: '未检出', CANCELLED: '已取消' }[value] || value
}
function statusType(value) {
  return { SUCCESS: 'success', FAILED: 'danger', PROCESSING: 'warning', PENDING: 'info', SKIPPED: 'warning', CANCELLED: 'info' }[value] || 'info'
}
function gradeType(grade) {
  return { 特级: 'success', 一级: 'primary', 二级: 'warning', 三级: 'danger' }[grade] || 'info'
}
function formatTime(value) {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load(targetPage = page.value) {
  page.value = targetPage
  loading.value = true
  try {
    const res = await api.listTasks({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
      status: status.value || undefined
    })
    rows.value = res.data?.items || []
    total.value = res.data?.total || 0
  } finally {
    loading.value = false
  }
}
function onSizeChange(size) {
  pageSize.value = size
  load(1)
}
function reset() {
  keyword.value = ''
  status.value = ''
  load(1)
}
function goDetail(row) {
  router.push(`/records/${row.id}`)
}
async function retry(row) {
  await api.retryTask(row.id)
  ElMessage.success('已重新提交')
  setTimeout(() => load(), 1200)
}
async function remove(row) {
  await ElMessageBox.confirm(`确定删除任务 ${row.task_no}？结果将一并删除。`, '删除确认', { type: 'warning' })
  await api.deleteTask(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(() => load(1))
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
.muted {
  color: #94a3b8;
  font-size: 12px;
}
</style>