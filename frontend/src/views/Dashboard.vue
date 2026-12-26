<template>
  <div class="dashboard">
    <el-row :gutter="14">
      <el-col :xs="12" :sm="6" v-for="card in cards" :key="card.label">
        <div class="stat-card">
          <div class="label">{{ card.label }}</div>
          <div class="value">{{ card.value }}</div>
          <div class="hint">{{ card.hint }}</div>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="14" style="margin-top: 14px">
      <el-col :xs="24" :md="14">
        <el-card shadow="never" header="近 7 天检测量">
          <div ref="trendRef" class="chart"></div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="10">
        <el-card shadow="never" header="等级分布">
          <div ref="gradeRef" class="chart"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="14" style="margin-top: 14px">
      <el-col :xs="24" :md="10">
        <el-card shadow="never" header="品种分布">
          <div class="chart-scroll">
            <div ref="fruitRef" class="chart"></div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="14">
        <el-card shadow="never" header="最近检测">
          <el-table :data="recent" size="small" v-loading="loading">
            <el-table-column prop="task_no" label="任务号" width="170" />
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusType(row.status)">{{ statusText(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="top_grade" label="最高等级" width="90" />
            <el-table-column prop="result_count" label="目标数" width="80" />
            <el-table-column label="时间">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api'

const loading = ref(false)
const stats = ref({})
const recent = ref([])
const trendRef = ref(null)
const gradeRef = ref(null)
const fruitRef = ref(null)
const fruitHeight = ref('260px')
let charts = []

const cards = computed(() => [
  { label: '图片总数', value: stats.value.total_images ?? 0, hint: `今日任务 ${stats.value.today_tasks ?? 0}` },
  { label: '检测任务', value: stats.value.total_tasks ?? 0, hint: `成功 ${stats.value.success_tasks ?? 0} / 失败 ${stats.value.failed_tasks ?? 0} / 未检出 ${stats.value.skipped_tasks ?? 0}` },
  { label: '平均得分', value: stats.value.avg_score ?? 0, hint: '四项加权综合分' },
  { label: '平均耗时', value: `${Math.round(stats.value.avg_cost_ms ?? 0)} ms`, hint: '单图推理' }
])

function statusText(status) {
  return { PENDING: '排队中', PROCESSING: '处理中', SUCCESS: '成功', FAILED: '失败', CANCELLED: '已取消' }[status] || status
}
function statusType(status) {
  return { SUCCESS: 'success', FAILED: 'danger', PROCESSING: 'warning', PENDING: 'info', CANCELLED: 'info' }[status] || 'info'
}
function formatTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function renderCharts() {
  charts.forEach((c) => c.dispose())
  charts = []

  if (trendRef.value) {
    const chart = echarts.init(trendRef.value)
    chart.setOption({
      grid: { left: 40, right: 16, top: 24, bottom: 28 },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: (stats.value.daily_trend || []).map((d) => d.date.slice(5)) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [
        {
          type: 'line',
          smooth: true,
          symbolSize: 6,
          data: (stats.value.daily_trend || []).map((d) => d.count),
          areaStyle: { opacity: 0.18 },
          itemStyle: { color: '#2e9e5b' }
        }
      ]
    })
    charts.push(chart)
  }

  if (gradeRef.value) {
    const chart = echarts.init(gradeRef.value)
    const colors = { 特级: '#16a34a', 一级: '#2563eb', 二级: '#ea580c', 三级: '#dc2626' }
    const data = Object.entries(stats.value.grade_distribution || {}).map(([name, value]) => ({
      name,
      value,
      itemStyle: { color: colors[name] || '#94a3b8' }
    }))
    chart.setOption({
      tooltip: { trigger: 'item' },
      legend: { bottom: 0 },
      series: [{ type: 'pie', radius: ['42%', '68%'], center: ['50%', '44%'], data, label: { formatter: '{b}\n{d}%' } }]
    })
    charts.push(chart)
  }

  if (fruitRef.value) {
    const chart = echarts.init(fruitRef.value)
    const entries = Object.entries(stats.value.fruit_distribution || {}).sort((a, b) => b[1] - a[1])
    if (!entries.length) {
      chart.setOption({
        title: {
          text: '暂无数据',
          left: 'center',
          top: 'middle',
          textStyle: { color: '#9aa8b5', fontSize: 13, fontWeight: 'normal' }
        }
      })
      charts.push(chart)
      return
    }
    const names = entries.map(([name]) => name)
    const values = entries.map(([, count]) => count)
    chart.setOption({
      grid: { left: 78, right: 44, top: 12, bottom: 24 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: {
        type: 'category',
        data: names,
        axisTick: { show: false },
        axisLabel: { width: 68, overflow: 'truncate', color: '#4b5b52' }
      },
      series: [
        {
          type: 'bar',
          barWidth: 16,
          data: values.map((count, index) => ({
            value: count,
            itemStyle: {
              color: names[index] === '未知水果' ? '#c2cbd4' : '#4ea86f',
              borderRadius: [0, 4, 4, 0]
            }
          })),
          label: { show: true, position: 'right', color: '#6b7a83', fontSize: 12 }
        }
      ]
    })
    charts.push(chart)
  }
}

async function load() {
  loading.value = true
  try {
    const [overviewRes, tasksRes] = await Promise.all([api.overview(), api.listTasks({ page: 1, page_size: 6 })])
    stats.value = overviewRes.data || {}
    recent.value = tasksRes.data?.items || []
    // 品种越多图表越高，外层容器限高滚动，避免条与标签被挤压
    const fruitCount = Object.keys(stats.value.fruit_distribution || {}).length
    fruitHeight.value = `${Math.max(260, fruitCount * 30 + 34)}px`
    await nextTick()
    renderCharts()
  } finally {
    loading.value = false
  }
}

function onResize() {
  charts.forEach((c) => c.resize())
}

onMounted(() => {
  load()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  charts.forEach((c) => c.dispose())
})
</script>

<style scoped>
.stat-card {
  background: #fff;
  border-radius: 10px;
  padding: 16px 18px;
  box-shadow: 0 1px 2px rgba(16, 40, 26, 0.06);
}
.stat-card .label {
  font-size: 13px;
  color: #7b8794;
}
.stat-card .value {
  font-size: 26px;
  font-weight: 700;
  color: #10291a;
  margin: 6px 0 2px;
}
.stat-card .hint {
  font-size: 12px;
  color: #9aa8b5;
}
.chart {
  height: 260px;
}
.chart-scroll {
  max-height: 420px;
  overflow-y: auto;
  overflow-x: hidden;
}
</style>