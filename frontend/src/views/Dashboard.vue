<template>
  <div class="dashboard">
    <div class="stat-grid">
      <div class="stat-card" v-for="card in cards" :key="card.label">
        <div class="label">{{ card.label }}</div>
        <div class="value">{{ card.value }}</div>
        <div class="hint">{{ card.hint }}</div>
      </div>
    </div>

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

    <el-row :gutter="14" class="row-stretch" style="margin-top: 14px">
      <el-col :xs="24" :md="10">
        <el-card shadow="never" header="品种分布" class="card-fill">
          <div class="chart-scroll">
            <div ref="fruitRef" class="chart chart-fruit" :style="{ height: fruitHeight }"></div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="14">
        <el-card shadow="never" header="最近检测" class="card-fill">
          <el-table :data="recent" size="small" class="recent-table" v-loading="loading">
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
  { label: '平均耗时', value: `${Math.round(stats.value.avg_cost_ms ?? 0)} ms`, hint: '单图推理' },
  { label: '人工纠错率', value: stats.value.correction_rate != null ? `${stats.value.correction_rate}%` : '-', hint: `已复核 ${stats.value.reviewed_count ?? 0} / 纠错 ${stats.value.corrected_count ?? 0}` }
])

function statusText(status) {
  return {
    PENDING: '排队中',
    PROCESSING: '处理中',
    SUCCESS: '成功',
    FAILED: '失败',
    SKIPPED: '未检出',
    CANCELLED: '已取消'
  }[status] || status || '-'
}
function statusType(status) {
  return { SUCCESS: 'success', FAILED: 'danger', PROCESSING: 'warning', PENDING: 'info', CANCELLED: 'info' }[status] || 'info'
}
function formatTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

// 品种分布配色：每个品种一个稳定、互不重复的颜色
// 1) 内置品种用语义色（果色），同一品种在任意排序/刷新下颜色不变
// 2) 库外推测或新采纳的品种按名称哈希在备用色板取色，撞色时顺延取未用色
const FRUIT_COLOR_MAP = {
  苹果: '#e05a5a', 橙子: '#f08c2e', 香蕉: '#e6c229', 梨: '#a8c256',
  山楂: '#d1495b', 枇杷: '#e9a94a', 橘子: '#f5a623', 柚子: '#d4c95a',
  柠檬: '#f2d541', 葡萄柚: '#ef6f6c', 金桔: '#f5b942', 葡萄: '#8b5cf6',
  草莓: '#ef476f', 蓝莓: '#3b6fd4', 树莓: '#c026a0', 桑葚: '#6b3fa0',
  猕猴桃: '#7ab648', 石榴: '#c2255c', 杨梅: '#9e2a5b', 无花果: '#a35f9e',
  柿子: '#e07b39', 桃: '#f7b0c0', 油桃: '#f6895e', 李子: '#7a5bb5',
  杏: '#f0bd5a', 樱桃: '#c9184a', 枣: '#a04b3f', 西瓜: '#e64560',
  甜瓜: '#c9c05a', 哈密瓜: '#e59a3c', 芒果: '#ffca3a', 菠萝: '#c98a2a',
  荔枝: '#e5637e', 龙眼: '#b08d6a', 火龙果: '#e04f9a', 榴莲: '#b8a24a',
  山竹: '#8a4a72', 木瓜: '#f08a4b', 椰子: '#9c7a5f', 百香果: '#9b59b6',
  番石榴: '#8fc06a', 菠萝蜜: '#b8b03a', 牛油果: '#6b8e4a', 杨桃: '#c9d95a',
  蛇皮果: '#a1665e', 人参果: '#d9c05f'
}
const FALLBACK_COLORS = [
  '#4e79a7', '#59a14f', '#b07aa1', '#ff9d9a', '#76b7b2', '#edc948',
  '#e15759', '#9c755f', '#5b8ff9', '#61c0bf', '#b37feb', '#f6bd16',
  '#38761d', '#2f6db3', '#c27ba0', '#a6761d', '#1f9e89', '#d45087'
]
const UNKNOWN_FRUIT_COLOR = '#c2cbd4'
// 两个颜色在该距离内视为“看起来太像”，后者需改用备用色
const FRUIT_COLOR_MIN_DIST = 52

function hexToRgb(hex) {
  return [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)]
}
function colorDistance(c1, c2) {
  const [r1, g1, b1] = hexToRgb(c1)
  const [r2, g2, b2] = hexToRgb(c2)
  return Math.hypot(r1 - r2, g1 - g2, b1 - b2)
}
function isDistinctColor(color, used) {
  return !used.has(color) && [...used].every((c) => colorDistance(color, c) >= FRUIT_COLOR_MIN_DIST)
}
function nameHash(name) {
  let hash = 0
  for (const ch of name) hash = (hash * 31 + ch.codePointAt(0)) % 997
  return hash
}

function resolveFruitColor(name, used) {
  if (!name || name === '未知' || name === '未知水果') return UNKNOWN_FRUIT_COLOR
  const hash = nameHash(name)
  const base = FRUIT_COLOR_MAP[name] || FALLBACK_COLORS[hash % FALLBACK_COLORS.length]
  // 优先用品种语义色；与已分配的颜色太接近时改用备用色板里足够远的颜色
  let color = isDistinctColor(base, used) ? base : ''
  if (!color) {
    for (let i = 0; i < FALLBACK_COLORS.length; i++) {
      const candidate = FALLBACK_COLORS[(hash + i) % FALLBACK_COLORS.length]
      if (isDistinctColor(candidate, used)) {
        color = candidate
        break
      }
    }
  }
  // 备用色板也用完时（同屏品种极多），退化为只保证色值不重复
  if (!color) color = used.has(base) ? '' : base
  if (!color) color = FALLBACK_COLORS.find((c) => !used.has(c)) || base
  used.add(color)
  return color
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
    const usedColors = new Set()
    const fruitColors = names.map((name) => resolveFruitColor(name, usedColors))
    chart.setOption({
      grid: { left: 92, right: 48, top: 14, bottom: 26 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const p = Array.isArray(params) ? params[0] : params
          if (!p) return ''
          return `${p.marker}${p.name}　<b>${p.value}</b>`
        }
      },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: {
        type: 'category',
        data: names,
        axisTick: { show: false },
        axisLabel: { width: 84, overflow: 'truncate', color: '#4b5b52', fontSize: 12 }
      },
      series: [
        {
          type: 'bar',
          barWidth: '58%',
          barMaxWidth: 18,
          data: values.map((count, index) => ({
            value: count,
            itemStyle: {
              color: fruitColors[index],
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
    const [overviewRes, tasksRes] = await Promise.all([api.overview(), api.listTasks({ page: 1, page_size: 16 })])
    stats.value = overviewRes.data || {}
    recent.value = tasksRes.data?.items || []
    // 品种越多图表越高：每个品种固定 30px 行高（条 18px + 上下留 12px 空隙），
    // 默认全展开不滚动；品种极多时再兜底滚动，避免卡片无限拉长
    const fruitCount = Object.keys(stats.value.fruit_distribution || {}).length
    const fruitPixel = Math.min(Math.max(260, fruitCount * 30 + 40), 1400)
    fruitHeight.value = `${fruitPixel}px`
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
/* 左右两栏（品种分布 / 最近检测）等高，避免一栏高、一栏矮留出空白 */
.row-stretch {
  align-items: stretch;
}
.card-fill {
  height: 100%;
}
/* 最近检测表格：在保持 small 紧凑间距的前提下把字号提到正文级别 */
.recent-table {
  font-size: 14px;
}
.recent-table :deep(.el-table__cell) {
  font-size: 14px;
}
.recent-table :deep(.cell) {
  font-size: 14px;
  line-height: 22px;
}
.recent-table :deep(.el-tag) {
  font-size: 13px;
  height: 24px;
  padding: 0 9px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}
/* 中屏放下 5 列会挤，退化为 3 列；手机竖屏 2 列 */
@media (max-width: 1280px) {
  .stat-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 720px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.stat-card {
  background: #fff;
  border-radius: 10px;
  padding: 16px 18px;
  box-shadow: 0 1px 2px rgba(16, 40, 26, 0.06);
  min-width: 0;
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
  max-height: 1200px;
  overflow-y: auto;
  overflow-x: hidden;
}
</style>