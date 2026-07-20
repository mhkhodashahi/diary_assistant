<script setup lang="ts">
import { computed } from 'vue'

import type { AnalysisFinding, AssistantTask, CowAnalysis, CowPerformanceSummary } from '../lib/api'

type CowFilter = 'all' | 'attention' | 'economic' | 'quality' | 'below_expected' | 'negative_margin'
type CowSort = 'priority' | 'revenue_loss' | 'milk_gap' | 'margin' | 'cow_id' | 'dim'
type DetailMetricCard = { label: string; value: string; note: string }

const props = defineProps<{
  t: Record<string, string>
  activeFarmName: string
  cowSnapshots: CowPerformanceSummary[]
  visibleCowSnapshots: CowPerformanceSummary[]
  topPerformers: CowPerformanceSummary[]
  worstPerformers: CowPerformanceSummary[]
  selectedCowId: string | null
  selectedCowAnalysis: CowAnalysis | null
  latestMetric: CowAnalysis['metrics'][number] | null
  recentCowMetrics: CowAnalysis['metrics']
  detailFindings: AnalysisFinding[]
  selectedCowTasks: AssistantTask[]
  selectedCowDecisions: AssistantTask[]
  cowSearch: string
  cowFilter: CowFilter
  cowSort: CowSort
  loadingCowDetail: boolean
  formatDate: (value: string | null | undefined) => string
  formatNumber: (value: number | null | undefined, digits?: number) => string
  severityClass: (severity: 'monitor' | 'review' | 'urgent') => string
  snapshotStatus: (cow: CowPerformanceSummary) => string
  trendDirection: (value: number | null | undefined) => string
  currentFromPrevious: (previous: number | null | undefined, delta: number | null | undefined) => number | null
  cowSummaryFor: (cowId: string) => string | undefined
  cowSummaryLoading: (cowId: string) => boolean
  formatFindingTitle: (ruleId: AnalysisFinding['rule_id']) => string
  formatPattern: (pattern: AnalysisFinding['pattern']) => string
  formatCategory: (category: AnalysisFinding['category']) => string
  detailMetricCards: (metric: CowAnalysis['metrics'][number] | null) => DetailMetricCard[]
  formatEvidenceKey: (key: string) => string
}>()

const emit = defineEmits<{
  'update:cowSearch': [value: string]
  'update:cowFilter': [value: CowFilter]
  'update:cowSort': [value: CowSort]
  openCowDetail: [cowId: string]
  loadCowSummary: [cowId: string]
  navigateTo: [view: 'tasks']
}>()

const selectedSnapshot = computed(() => props.cowSnapshots.find((cow) => cow.cow_id === props.selectedCowId) || null)

const selectedStatus = computed(() => {
  if (selectedSnapshot.value) return props.snapshotStatus(selectedSnapshot.value)
  if (props.detailFindings[0]) return props.formatFindingTitle(props.detailFindings[0].rule_id)
  return props.t.cowDetail
})

const selectedStatusClass = computed(() => {
  if (selectedSnapshot.value) return props.severityClass(selectedSnapshot.value.severity)
  if (props.detailFindings[0]) return props.severityClass(props.detailFindings[0].severity)
  return 'info'
})

const chartMetrics = computed(() =>
  [...props.recentCowMetrics]
    .filter((metric) => metric.actual_milk_kg !== null || metric.expected_milk_kg !== null)
    .sort((left, right) => new Date(left.observation_date).getTime() - new Date(right.observation_date).getTime())
)

const chartMaxMilk = computed(() => {
  const values = chartMetrics.value.flatMap((metric) => [metric.actual_milk_kg || 0, metric.expected_milk_kg || 0])
  return Math.max(10, ...values) * 1.15
})

function chartX(index: number) {
  if (chartMetrics.value.length <= 1) return 194
  return 40 + (index / (chartMetrics.value.length - 1)) * 560
}

function chartY(value: number | null | undefined) {
  const safeValue = Math.max(0, value || 0)
  return 195 - (safeValue / chartMaxMilk.value) * 165
}

function chartLinePoints(kind: 'actual' | 'expected') {
  return chartMetrics.value
    .map((metric, index) => {
      const value = kind === 'actual' ? metric.actual_milk_kg : metric.expected_milk_kg
      if (value === null || value === undefined) return null
      return `${chartX(index)},${chartY(value)}`
    })
    .filter(Boolean)
    .join(' ')
}

const latestChartMetric = computed(() => chartMetrics.value[chartMetrics.value.length - 1] || null)
const latestChartIndex = computed(() => Math.max(0, chartMetrics.value.length - 1))
const latestChartX = computed(() => chartX(latestChartIndex.value))
const latestActualY = computed(() => chartY(latestChartMetric.value?.actual_milk_kg))
const latestExpectedY = computed(() => chartY(latestChartMetric.value?.expected_milk_kg))

const chartAxisLabels = computed(() => {
  const max = chartMaxMilk.value
  return [
    { y: 34, value: max },
    { y: 124, value: max / 2 },
    { y: 199, value: 0 }
  ]
})

const currentScc = computed(() => props.currentFromPrevious(props.latestMetric?.scc_previous, props.latestMetric?.scc_change_from_previous))
const currentProtein = computed(() =>
  props.currentFromPrevious(props.latestMetric?.protein_pct_previous, props.latestMetric?.protein_pct_change_from_previous)
)

const sourceEvidenceChips = computed(() => {
  const finding = props.detailFindings[0]
  if (!finding) return []
  return Object.entries(finding.evidence_json)
    .slice(0, 5)
    .map(([key, value]) => `${props.formatEvidenceKey(key)} ${typeof value === 'object' ? JSON.stringify(value) : String(value)}`)
})

function moneyClass(value: number | null | undefined) {
  if (value === null || value === undefined) return ''
  if (value < 0) return 'critical'
  if (value < 5) return 'warning'
  return 'success'
}

function displayCowName(cowId: string | null | undefined) {
  return cowId ? `${props.t.cowId} ${cowId}` : props.t.cowDetail
}

function onSummaryClick() {
  if (props.selectedCowId) emit('loadCowSummary', props.selectedCowId)
}
</script>

<template>
  <section class="cow-design-page" id="cows">
    <aside class="cow-design-list">
      <div class="cow-design-list-header">
        <div>
          <span class="cow-design-kicker">{{ t.cows }}</span>
          <h2>{{ t.allCows }}</h2>
        </div>
        <span class="cow-count-chip">{{ visibleCowSnapshots.length }} / {{ cowSnapshots.length }}</span>
      </div>

      <div class="cow-design-controls">
        <input
          :value="cowSearch"
          :placeholder="t.cowIdPlaceholder"
          type="search"
          @input="$emit('update:cowSearch', ($event.target as HTMLInputElement).value)"
        />
        <select :value="cowSort" @change="$emit('update:cowSort', ($event.target as HTMLSelectElement).value as CowSort)">
          <option value="priority">{{ t.priorityReason }}</option>
          <option value="revenue_loss">{{ t.revenueLoss }}</option>
          <option value="milk_gap">{{ t.milkGap }}</option>
          <option value="margin">{{ t.estimatedDailyMargin }}</option>
          <option value="cow_id">{{ t.cowId }}</option>
          <option value="dim">{{ t.dim }}</option>
        </select>
      </div>

      <div class="cow-design-filter" role="group" :aria-label="t.filterCows">
        <button :class="{ active: cowFilter === 'all' }" type="button" @click="$emit('update:cowFilter', 'all')">{{ t.allCows }}</button>
        <button :class="{ active: cowFilter === 'attention' }" type="button" @click="$emit('update:cowFilter', 'attention')">{{ t.cowsNeedingAttentionToday }}</button>
        <button :class="{ active: cowFilter === 'economic' }" type="button" @click="$emit('update:cowFilter', 'economic')">{{ t.economicRisk }}</button>
        <button :class="{ active: cowFilter === 'quality' }" type="button" @click="$emit('update:cowFilter', 'quality')">{{ t.milkQualityRisk }}</button>
        <button :class="{ active: cowFilter === 'below_expected' }" type="button" @click="$emit('update:cowFilter', 'below_expected')">{{ t.belowExpectedMilk }}</button>
        <button :class="{ active: cowFilter === 'negative_margin' }" type="button" @click="$emit('update:cowFilter', 'negative_margin')">{{ t.cowsLosingMoney }}</button>
      </div>

      <p v-if="cowSnapshots.length === 0" class="muted">{{ t.noAnalysisYet }}</p>
      <p v-else-if="visibleCowSnapshots.length === 0" class="muted">{{ t.noMatchingCows }}</p>
      <div v-else class="cow-design-list-scroll">
        <button
          v-for="cow in visibleCowSnapshots"
          :key="`cow-design-${cow.cow_id}`"
          class="cow-design-item"
          :class="{ selected: selectedCowId === cow.cow_id }"
          type="button"
          @click="$emit('openCowDetail', cow.cow_id)"
        >
          <span class="cow-design-item-top">
            <strong>{{ displayCowName(cow.cow_id) }}</strong>
            <em :class="severityClass(cow.severity)">{{ snapshotStatus(cow) }}</em>
          </span>
          <span class="cow-design-item-bottom">
            <span>{{ t.dim }} {{ cow.days_in_milk ?? '--' }}</span>
            <span aria-hidden="true">-</span>
            <span>{{ formatNumber(cow.milk_kg, 1) }} / {{ formatNumber(cow.expected_milk_kg, 1) }} L</span>
            <strong :class="moneyClass(cow.revenue_loss_eur_per_day ? -Math.abs(cow.revenue_loss_eur_per_day) : 0)">
              {{ formatNumber(cow.revenue_loss_eur_per_day ? -Math.abs(cow.revenue_loss_eur_per_day) : 0, 0) }}€/d
            </strong>
          </span>
        </button>
      </div>
    </aside>

    <main class="cow-design-detail">
      <div class="cow-design-detail-inner">
        <p v-if="loadingCowDetail" class="muted">{{ t.loadingCowDetail }}</p>
        <div v-else-if="!selectedCowAnalysis" class="cow-design-empty">
          <h1>{{ t.cowsPageHeadline }}</h1>
          <p>{{ t.selectCowPrompt }}</p>
        </div>
        <template v-else>
          <header class="cow-design-detail-header">
            <div>
              <div class="cow-design-title-row">
                <h1>{{ displayCowName(selectedCowId) }}</h1>
                <span class="cow-risk-pill" :class="selectedStatusClass">{{ selectedStatus }}</span>
              </div>
              <div class="cow-design-meta">
                <span>{{ t.dim }} {{ latestMetric ? selectedSnapshot?.days_in_milk ?? '--' : '--' }}</span>
                <span>|</span>
                <span>{{ t.observationDate }} {{ formatDate(selectedCowAnalysis.latest_observation_date) }}</span>
                <span>|</span>
                <span>{{ t.confidence }} {{ latestMetric?.confidence_level || selectedSnapshot?.confidence_level || '--' }}</span>
              </div>
            </div>
            <div class="cow-design-actions">
              <button
                class="cow-ghost-button"
                type="button"
                :disabled="!selectedCowId || cowSummaryLoading(selectedCowId)"
                @click="onSummaryClick"
              >
                {{ t.generateCowSummary }}
              </button>
              <button class="cow-green-button" type="button" @click="$emit('navigateTo', 'tasks')">{{ t.createTask }}</button>
            </div>
          </header>

          <section class="cow-key-metrics" aria-label="Selected cow metrics">
            <article>
              <span>{{ t.actualMilk }}</span>
              <strong>{{ formatNumber(latestMetric?.actual_milk_kg, 1) }}<small> L</small></strong>
            </article>
            <article>
              <span>{{ t.expectedMilk }}</span>
              <strong class="muted-value">{{ formatNumber(latestMetric?.expected_milk_kg, 1) }}<small> L</small></strong>
            </article>
            <article class="loss">
              <span>{{ t.milkGap }}</span>
              <strong>{{ formatNumber(latestMetric?.milk_gap_kg, 1) }}<small> L</small></strong>
            </article>
            <article>
              <span>{{ t.sccRiskTitleShort }}</span>
              <strong :class="currentScc && currentScc > 200000 ? 'critical-text' : ''">{{ formatNumber(currentScc, 0) }}</strong>
            </article>
            <article>
              <span>{{ t.lowProteinTitle }}</span>
              <strong>{{ formatNumber(currentProtein, 2) }}<small>%</small></strong>
            </article>
            <article>
              <span>{{ t.estimatedDailyMargin }}</span>
              <strong :class="moneyClass(latestMetric?.estimated_daily_margin)">
                {{ formatNumber(latestMetric?.estimated_daily_margin, 0) }}€
              </strong>
            </article>
          </section>

          <section class="cow-curve-card">
            <div class="cow-card-head">
              <div>
                <h3>{{ t.lactationCurve }}</h3>
                <p>{{ t.dailyMilkVsExpected }} - {{ t.confidence }} {{ latestMetric?.confidence_level || '--' }}</p>
              </div>
              <div class="cow-chart-legend">
                <span><i class="actual"></i>{{ t.actualMilk }}</span>
                <span><i class="expected"></i>{{ t.expectedMilk }}</span>
              </div>
            </div>
            <p v-if="chartMetrics.length === 0" class="muted">{{ t.noAnalysisYet }}</p>
            <svg v-else class="cow-curve-chart" width="100%" viewBox="0 0 620 230" role="img" :aria-label="t.lactationCurve">
              <line x1="40" y1="30" x2="600" y2="30"></line>
              <line x1="40" y1="75" x2="600" y2="75"></line>
              <line x1="40" y1="120" x2="600" y2="120"></line>
              <line x1="40" y1="165" x2="600" y2="165"></line>
              <line class="axis" x1="40" y1="195" x2="600" y2="195"></line>
              <text v-for="label in chartAxisLabels" :key="label.y" x="6" :y="label.y">{{ formatNumber(label.value, 0) }}</text>
              <polyline class="expected-line" :points="chartLinePoints('expected')"></polyline>
              <polyline class="actual-line" :points="chartLinePoints('actual')"></polyline>
              <template v-if="latestChartMetric?.actual_milk_kg !== null && latestChartMetric?.expected_milk_kg !== null">
                <line
                  class="gap-line"
                  :x1="latestChartX"
                  :y1="latestActualY"
                  :x2="latestChartX"
                  :y2="latestExpectedY"
                ></line>
                <circle class="expected-dot" :cx="latestChartX" :cy="latestExpectedY" r="3.5"></circle>
                <circle class="actual-dot" :cx="latestChartX" :cy="latestActualY" r="5"></circle>
                <text class="gap-label" :x="Math.min(520, latestChartX + 10)" :y="Math.max(42, latestActualY - 8)">
                  {{ formatNumber(latestMetric?.milk_gap_kg, 1) }} L
                </text>
              </template>
              <text x="36" y="212">{{ t.dim }} 0</text>
              <text x="176" y="212">{{ latestMetric ? selectedSnapshot?.days_in_milk ?? '--' : '--' }}</text>
              <text x="576" y="212">305</text>
            </svg>
          </section>

          <section class="cow-summary-card">
            <div class="cow-summary-kicker">
              <span class="cow-summary-mark"><i></i></span>
              <span>{{ t.situationSummary }}</span>
            </div>
            <p v-if="selectedCowId && cowSummaryFor(selectedCowId)">{{ cowSummaryFor(selectedCowId) }}</p>
            <p v-else-if="selectedCowId && cowSummaryLoading(selectedCowId)">{{ t.generatingCowSummary }}</p>
            <p v-else>{{ latestMetric?.confidence_note || t.deterministicCowSummaryNote }}</p>
            <small>{{ t.aiRulesNotice }}</small>
          </section>

          <section class="cow-detail-two-col">
            <article class="cow-card">
              <h3>{{ t.latestFindings }}</h3>
              <p v-if="detailFindings.length === 0" class="muted">{{ t.noAnalysisYet }}</p>
              <div v-else class="cow-finding-stack">
                <article
                  v-for="finding in detailFindings.slice(0, 3)"
                  :key="`${finding.observation_id}-${finding.rule_id}`"
                  class="cow-finding-card"
                  :class="severityClass(finding.severity)"
                >
                  <div>
                    <strong>{{ formatFindingTitle(finding.rule_id) }}</strong>
                    <span>{{ formatCategory(finding.category) }} - {{ formatPattern(finding.pattern) }}</span>
                  </div>
                  <em>{{ t.riskScore }} {{ formatNumber(finding.risk_score, 0) }}</em>
                </article>
              </div>
              <div v-if="sourceEvidenceChips.length" class="cow-source-chips">
                <span class="cow-source-title">{{ t.sourceEvidence }}</span>
                <span v-for="chip in sourceEvidenceChips" :key="chip">{{ chip }}</span>
              </div>
            </article>

            <article class="cow-card">
              <h3>{{ t.recentTrend }}</h3>
              <div class="cow-trend-table">
                <span>{{ t.updatedAt }}</span>
                <span>{{ t.actualMilk }}</span>
                <span>{{ t.milkGap }}</span>
                <span>{{ t.estimatedDailyMargin }}</span>
                <template v-for="metric in recentCowMetrics.slice(0, 5)" :key="metric.cow_observation_id">
                  <strong>{{ formatDate(metric.observation_date) }}</strong>
                  <strong>{{ formatNumber(metric.actual_milk_kg, 1) }}</strong>
                  <strong :class="metric.milk_gap_kg && metric.milk_gap_kg > 0 ? 'critical-text' : 'success-text'">
                    {{ formatNumber(metric.milk_gap_kg, 1) }}
                  </strong>
                  <strong :class="moneyClass(metric.estimated_daily_margin)">{{ formatNumber(metric.estimated_daily_margin, 0) }}€</strong>
                </template>
              </div>
            </article>
          </section>

          <section class="cow-card">
            <h3>{{ t.taskDecisionHistory }}</h3>
            <p v-if="selectedCowTasks.length === 0 && selectedCowDecisions.length === 0" class="muted">{{ t.noTaskHistory }}</p>
            <div v-else class="cow-history-list">
              <article v-for="task in selectedCowTasks" :key="task.id" class="cow-history-item" :class="severityClass(task.priority)">
                <i></i>
                <div>
                  <div class="cow-history-head">
                    <strong>{{ task.title }}</strong>
                    <span>{{ formatDate(task.created_for_date) }} - {{ task.status }}</span>
                  </div>
                  <p>{{ task.recommended_action || task.evidence || task.reason || '--' }}</p>
                </div>
              </article>
              <article v-for="task in selectedCowDecisions" :key="`${task.id}-decision`" class="cow-history-item success">
                <i></i>
                <div>
                  <div class="cow-history-head">
                    <strong>{{ task.title }}</strong>
                    <span>{{ formatDate(task.updated_at) }} - {{ task.status }}</span>
                  </div>
                  <p>{{ task.farmer_decision || '--' }}</p>
                </div>
              </article>
            </div>
          </section>

          <section class="cow-card">
            <h3>{{ t.sourceEvidence }}</h3>
            <div class="cow-evidence-grid">
              <div v-for="card in detailMetricCards(latestMetric)" :key="card.label">
                <strong>{{ card.label }}</strong>
                <span>{{ card.value }}</span>
                <small>{{ card.note }}</small>
              </div>
              <div>
                <strong>{{ t.curveModel }}</strong>
                <span>{{ latestMetric?.model_name || '--' }}</span>
                <small>{{ latestMetric?.model_version || latestMetric?.confidence_note || '--' }}</small>
              </div>
            </div>
          </section>
        </template>
      </div>
    </main>
  </section>
</template>
