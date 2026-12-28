<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="任务号" clearable style="width: 160px" @keyup.enter="load(1)" />
      <el-date-picker
        v-model="dateRange"
        type="daterange"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        value-format="YYYY-MM-DD"
        style="width: 250px"
        @change="load(1)"
      />
      <el-select v-model="status" placeholder="全部状态" clearable style="width: 130px" @change="load(1)">
        <el-option label="排队中" value="PENDING" />
        <el-option label="处理中" value="PROCESSING" />
        <el-option label="成功" value="SUCCESS" />
        <el-option label="失败" value="FAILED" />
        <el-option label="未检出" value="SKIPPED" />
        <el-option label="已取消" value="CANCELLED" />
      </el-select>
      <el-select v-model="fruit_id" placeholder="全部品种" clearable filterable style="width: 160px" @change="load(1)">
        <el-option v-for="f in fruitOptions" :key="f.id" :label="f.fruit_name" :value="f.id" />
      </el-select>
      <el-select v-model="grade" placeholder="全部等级" clearable style="width: 120px" @change="load(1)">
        <el-option v-for="g in gradeList" :key="g" :label="g" :value="g" />
      </el-select>
      <el-select v-model="user_id" placeholder="全部操作员" clearable filterable style="width: 150px" @change="load(1)">
        <el-option v-for="u in operatorOptions" :key="u.id" :label="u.real_name || u.username" :value="u.id" />
      </el-select>
      <el-button type="primary" @click="load(1)">查询</el-button>
      <el-button @click="reset">重置</el-button>
      <el-button type="success" plain @click="$router.push('/detect')">新建检测</el-button>
      <div class="spacer" />
      <el-dropdown @command="handleExport">
        <el-button type="primary" plain>
          导出结果 <el-icon><ArrowDown /></el-icon>
        </el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="csv">导出 CSV</el-dropdown-item>
            <el-dropdown-item command="xlsx">导出 Excel</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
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
      background
      class="pagination"
      layout="total, sizes, prev, pager, next, jumper"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      :page-sizes="[10, 20, 50, 100]"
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
const pageSize = ref(20)
const keyword = ref('')
const status = ref('')
const dateRange = ref(null)
const fruit_id = ref('')
const grade = ref('')
const user_id = ref('')
const fruitOptions = ref([])
const operatorOptions = ref([])
const loading = ref(false)
const gradeList = ['特级', '一级', '二级', '三级']

function baseParams() {
  return {
    page: page.value,
    page_size: pageSize.value,
    keyword: keyword.value || undefined,
    status: status.value || undefined,
    start_date: dateRange.value?.[0] || undefined,
    end_date: dateRange.value?.[1] || undefined,
    fruit_id: fruit_id.value || undefined,
    grade: grade.value || undefined,
    user_id: user_id.value || undefined
  }
}

async function load(targetPage = page.value) {
  page.value = targetPage
  loading.value = true
  try {
    const res = await api.listTasks(baseParams())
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
  dateRange.value = null
  fruit_id.value = ''
  grade.value = ''
  user_id.value = ''
  load(1)
}

function exportFilename(ext) {
  const now = new Date().toISOString().slice(0, 10)
  const parts = [ext === 'xlsx' ? '检测结果' : 'detection_export', now]
  if (dateRange.value?.[0]) parts.push(dateRange.value[0])
  if (dateRange.value?.[1]) parts.push(dateRange.value[1])
  return parts.join('_') + '.' + ext
}

async function handleExport(fmt) {
  ElMessage.info('正在准备导出…')
  try {
    const res = await api.exportResults({
      format: fmt,
      start_date: dateRange.value?.[0] || undefined,
      end_date: dateRange.value?.[1] || undefined,
      fruit_id: fruit_id.value || undefined,
      grade: grade.value || undefined,
      user_id: user_id.value || undefined
    })
    const blob = new Blob([res], {
      type: fmt === 'xlsx'
        ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        : 'text/csv;charset=utf-8'
    })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = exportFilename(fmt)
    document.body.appendChild(link)
    link.click()
    URL.revokeObjectURL(link.href)
    document.body.removeChild(link)
    ElMessage.success('导出完成')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '导出失败')
  }
}

async function loadOptions() {
  try {
    const [fr, us] = await Promise.all([
      // 下拉选项要的是「全量」，但后端对 page_size 有上限（品种 200 / 用户 100），
      // 超出会返回 422，故按各自上限取最大一页
      api.listFruits({ page_size: 200 }),
      api.listUsers({ page_size: 100 })
    ])
    fruitOptions.value = fr.data?.items || []
    operatorOptions.value = us.data?.items || []
  } catch {
    /* 下拉选项加载失败不阻塞主流程 */
  }
}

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

onMounted(() => {
  load(1)
  loadOptions()
})
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
  align-items: center;
}
.spacer {
  flex: 1;
}
.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.muted {
  color: #94a3b8;
  font-size: 12px;
}
</style>