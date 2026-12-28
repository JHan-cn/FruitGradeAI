<template>
  <el-card shadow="never">
    <el-tabs v-model="activeTab" @tab-change="onTabChange">
      <el-tab-pane label="操作日志" name="operations">
        <div class="toolbar">
          <el-select v-model="queryModule" clearable placeholder="模块" style="width: 140px" @change="load(1)">
            <el-option v-for="m in moduleOptions" :key="m.value" :label="m.value" :value="m.value" />
          </el-select>
          <el-input
            v-model="keyword"
            placeholder="路径 / 模块 / 动作关键词"
            clearable
            style="width: 240px"
            @keyup.enter="load(1)"
          />
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 260px"
            @change="load(1)"
          />
          <el-button type="primary" @click="load(1)">查询</el-button>
        </div>

        <el-table :data="rows" v-loading="loading" size="small">
          <el-table-column prop="id" label="ID" width="70" align="center" />
          <el-table-column prop="module" label="模块" width="110" align="center" />
          <el-table-column prop="action" label="动作" width="90" align="center" />
          <el-table-column label="操作人" width="120" align="center">
            <template #default="{ row }">{{ row.real_name || row.username || '-' }}</template>
          </el-table-column>
          <el-table-column prop="path" label="路径" min-width="220" show-overflow-tooltip />
          <el-table-column label="状态码" width="90" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status_code >= 400 ? 'danger' : 'success'">
                {{ row.status_code }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="cost_ms" label="耗时(ms)" width="90" align="center" />
          <el-table-column label="时间" width="170" align="center">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="详情" width="70" align="center">
            <template #default="{ row }">
              <el-button link type="primary" @click="showOperation(row)">查看</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="模型推理日志" name="inference">
        <div class="toolbar">
          <el-select v-model="infSuccess" clearable placeholder="是否成功" style="width: 120px" @change="load(1)">
            <el-option label="成功" :value="1" />
            <el-option label="失败" :value="0" />
          </el-select>
          <el-input
            v-model="infMinCost"
            placeholder="最小耗时(ms)"
            clearable
            style="width: 140px"
            @keyup.enter="load(1)"
          />
          <el-input
            v-model="infMaxCost"
            placeholder="最大耗时(ms)"
            clearable
            style="width: 140px"
            @keyup.enter="load(1)"
          />
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 260px"
            @change="load(1)"
          />
          <el-button type="primary" @click="load(1)">查询</el-button>
        </div>

        <el-table :data="rows" v-loading="loading" size="small">
          <el-table-column prop="id" label="ID" width="70" align="center" />
          <el-table-column prop="model_name" label="模型" width="160" show-overflow-tooltip />
          <el-table-column prop="task_no" label="任务号" width="180" align="center" />
          <el-table-column label="类型" width="120" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ row.model_type || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="输出摘要" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ JSON.stringify(row.output_summary || {}) }}</template>
          </el-table-column>
          <el-table-column prop="cost_ms" label="耗时(ms)" width="90" align="center" />
          <el-table-column label="结果" width="80" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.success ? 'success' : 'danger'">{{ row.success ? '成功' : '失败' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="error_message" label="错误信息" min-width="160" show-overflow-tooltip />
          <el-table-column label="时间" width="170" align="center">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="推理明细（置信度）" name="results">
        <div class="toolbar">
          <el-select v-model="resBackend" clearable placeholder="推理后端" style="width: 150px" @change="load(1)">
            <el-option v-for="b in backendOptions" :key="b.value" :label="b.label" :value="b.value" />
          </el-select>
          <el-select v-model="resReviewed" clearable placeholder="复核状态" style="width: 140px" @change="load(1)">
            <el-option label="已复核" :value="1" />
            <el-option label="未复核" :value="0" />
          </el-select>
          <el-input
            v-model="resMinConf"
            placeholder="最低置信度 0~1"
            clearable
            style="width: 150px"
            @keyup.enter="load(1)"
          />
          <el-input
            v-model="resMaxConf"
            placeholder="最高置信度 0~1"
            clearable
            style="width: 150px"
            @keyup.enter="load(1)"
          />
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 260px"
            @change="load(1)"
          />
          <el-button type="primary" @click="load(1)">查询</el-button>
        </div>

        <el-table :data="rows" v-loading="loading" size="small">
          <el-table-column label="任务号" width="180" align="center">
            <template #default="{ row }">
              <el-link type="primary" @click="$router.push(`/records/${row.result_id}`)">{{ row.task_no }}</el-link>
            </template>
          </el-table-column>
          <el-table-column label="目标序号" width="80" align="center">
            <template #default="{ row }">#{{ row.fruit_index + 1 }}</template>
          </el-table-column>
          <el-table-column prop="backend" label="推理后端" width="130" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ row.backend }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="fruit_name" label="品种" width="130" align="center" />
          <el-table-column label="等级" width="130" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="gradeType(row.grade)">{{ row.grade }}</el-tag>
              <el-tag v-if="row.reviewed_grade" size="small" type="success" effect="plain">→ {{ row.reviewed_grade }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="置信度" width="160" align="center">
            <template #default="{ row }">
              <el-progress
                :percentage="Math.round((row.confidence || 0) * 100)"
                :stroke-width="10"
                :color="confColor(row.confidence)"
                style="width: 120px"
              />
            </template>
          </el-table-column>
          <el-table-column prop="score" label="综合得分" width="90" align="center" />
          <el-table-column label="时间" width="170" align="center">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <el-pagination
      style="margin-top: 14px; justify-content: flex-end"
      layout="total, prev, pager, next"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      @current-change="load"
    />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

const activeTab = ref('operations')
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const keyword = ref('')
const queryModule = ref('')
const infSuccess = ref('')
const infMinCost = ref('')
const infMaxCost = ref('')
const resBackend = ref('')
const resReviewed = ref('')
const resMinConf = ref('')
const resMaxConf = ref('')
const dateRange = ref(null)

const moduleOptions = ['images', 'detection', 'fruits', 'grading', 'models', 'users', 'statistics', 'export', 'logs', 'auth'].map(
  (m) => ({ value: m })
)
const backendOptions = [
  { value: 'yolo', label: 'yolo' },
  { value: 'opencv', label: 'opencv' },
  { value: 'vlm', label: 'vlm' },
  { value: 'yolo+vlm', label: 'yolo+vlm' },
  { value: 'opencv+vlm', label: 'opencv+vlm' }
]

function formatTime(value) {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '-'
}
function gradeType(grade) {
  return { 特级: 'success', 一级: 'primary', 二级: 'warning', 三级: 'danger' }[grade] || 'info'
}
function confColor(conf) {
  if (conf == null) return '#94a3b8'
  if (conf >= 0.8) return '#16a34a'
  if (conf >= 0.6) return '#ea580c'
  return '#dc2626'
}

function dateParams() {
  return {
    start_date: dateRange.value?.[0] || undefined,
    end_date: dateRange.value?.[1] || undefined
  }
}

async function load(targetPage = page.value) {
  page.value = targetPage
  loading.value = true
  try {
    let res
    const common = { page: page.value, page_size: pageSize.value, ...dateParams() }
    if (activeTab.value === 'operations') {
      res = await api.operationLogs({
        ...common,
        module: queryModule.value || undefined,
        keyword: keyword.value || undefined
      })
    } else if (activeTab.value === 'inference') {
      res = await api.inferenceLogs({
        ...common,
        success: infSuccess.value === '' ? undefined : Number(infSuccess.value),
        min_cost_ms: infMinCost.value ? Number(infMinCost.value) : undefined,
        max_cost_ms: infMaxCost.value ? Number(infMaxCost.value) : undefined
      })
    } else {
      res = await api.resultLogs({
        ...common,
        backend: resBackend.value || undefined,
        reviewed: resReviewed.value === '' ? undefined : Number(resReviewed.value),
        min_confidence: resMinConf.value ? Number(resMinConf.value) : undefined,
        max_confidence: resMaxConf.value ? Number(resMaxConf.value) : undefined
      })
    }
    rows.value = res.data?.items || []
    total.value = res.data?.total || 0
  } finally {
    loading.value = false
  }
}

function onTabChange() {
  page.value = 1
  load(1)
}

function showOperation(row) {
  alert(
    [
      `请求: ${row.method} ${row.path}`,
      `状态码: ${row.status_code}   耗时: ${row.cost_ms}ms`,
      `操作人: ${row.real_name || row.username || '-'}   IP: ${row.ip || '-'}`,
      `时间: ${formatTime(row.created_at)}`,
      `参数: ${JSON.stringify(row.params || {}, null, 2)}`
    ].join('\n')
  )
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
</style>