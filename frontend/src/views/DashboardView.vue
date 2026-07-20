<script setup lang="ts">
import { computed } from 'vue'
import type { CowAttentionSummary, FarmAnalysis, Farm, FarmBriefing, WeeklyRoiSummary } from '../lib/api'

type ChartItem = {
  label: string
  value: number
  tone?: string
}

const props = defineProps<{
  t: Record<string, string>
  activeFarmName: string
  selectedFarm: Farm | null
  farmAnalysis: FarmAnalysis | null
  weeklyRoi: WeeklyRoiSummary | null
  farmBriefing: FarmBriefing | null
  topCowsToCheck: CowAttentionSummary[]
  negativeMarginCows: CowAttentionSummary[]
  belowExpectedMilkCows: CowAttentionSummary[]
  positiveDecliningCows: CowAttentionSummary[]
  attentionCount: number
  openTaskCount: number
  loading: boolean
  briefingLoading: boolean
  farmStatusClass: string
  farmStatusLabel: string
  bottleneckChartItems: ChartItem[]
  priorityChartItems: ChartItem[]
  marginChartItems: ChartItem[]
  taskStatusChartItems: ChartItem[]
  formatNumber: (value: number | null | undefined, digits?: number) => string
  formatDate: (value: string | null | undefined) => string
  formatFindingTitle: (ruleId: NonNullable<FarmAnalysis['bottleneck']>['rule_id']) => string
  formatCategory: (category: NonNullable<FarmAnalysis['bottleneck']>['category']) => string
  severityClass: (severity: 'monitor' | 'review' | 'urgent') => string
  cowReason: (cow: CowAttentionSummary) => string
  formatConfidence: (value: string | null | undefined) => string
  cowSummaryFor: (cowId: string) => string | undefined
  cowSummaryLoading: (cowId: string) => boolean
  hasChartData: (items: ChartItem[]) => boolean
  chartBarWidth: (value: number, items: ChartItem[]) => string
}>()

defineEmits<{
  loadFarmBriefing: []
  runAnalysisForExistingData: []
  navigateTo: [view: 'tasks' | 'cows']
  openCowDetail: [cowId: string]
  loadCowSummary: [cowId: string]
}>()

const herdMilkSeries = computed(() => props.farmAnalysis?.herd_milk_series || [])
const milkChartBounds = computed(() => {
  const values = herdMilkSeries.value.flatMap((item) => [item.actual_milk_kg, item.expected_milk_kg])
  if (values.length === 0) return { min: 0, max: 1 }
  const rawMin = Math.min(...values)
  const rawMax = Math.max(...values)
  const range = Math.max(1, rawMax - rawMin)
  return {
    min: Math.max(0, rawMin - range * 0.2),
    max: rawMax + range * 0.12
  }
})
const milkAxisLabels = computed(() => {
  const { min, max } = milkChartBounds.value
  return [max, (max + min) / 2, min]
})
const milkDateLabels = computed(() => {
  const series = herdMilkSeries.value
  if (series.length === 0) return []
  return [
    props.formatDate(series[0].observation_date),
    props.formatDate(series[Math.floor((series.length - 1) / 2)].observation_date),
    props.formatDate(series[series.length - 1].observation_date)
  ]
})

function milkPointX(index: number) {
  const count = Math.max(herdMilkSeries.value.length - 1, 1)
  return 30 + (index / count) * 544.7
}

function milkPointY(value: number) {
  const { min, max } = milkChartBounds.value
  return 190 - ((value - min) / Math.max(1, max - min)) * 160
}

function milkLinePoints(kind: 'actual_milk_kg' | 'expected_milk_kg') {
  return herdMilkSeries.value
    .map((item, index) => `${milkPointX(index).toFixed(1)},${milkPointY(item[kind]).toFixed(1)}`)
    .join(' ')
}

function milkAreaPoints() {
  const actualPoints = milkLinePoints('actual_milk_kg')
  if (!actualPoints) return ''
  return `${actualPoints} 574.7,190 30,190`
}
</script>

<template>
  <section class="sample-dashboard" id="dashboard">
    <header class="sample-greeting">
      <div>
        <h1>{{ t.morningDecisionAssistant }}</h1>
        <p>{{ formatDate(farmAnalysis?.summary?.latest_observation_date) }} · {{ activeFarmName }} · {{ farmAnalysis?.summary?.cows_analyzed || 0 }} {{ t.cowsAnalyzed }}</p>
      </div>
      <button class="sample-pill-button" type="button" :disabled="loading || !selectedFarm" @click="$emit('runAnalysisForExistingData')">
        {{ t.runAnalysis }}
      </button>
    </header>

    <article class="sample-briefing">
      <div class="sample-briefing-copy">
        <div class="sample-briefing-kicker">
          <span class="sample-mark"></span>
          <span>{{ t.dailyBriefing }}</span>
          <span class="sample-ai-chip">{{ t.rulesFirst }}</span>
        </div>
        <div v-if="farmBriefing" class="sample-briefing-text">{{ farmBriefing.text }}</div>
        <h2 v-else>{{ t.briefingEmpty }}</h2>
        <p>
          {{ farmBriefing?.confidence_note || t.briefingIntro }}
        </p>
        <div class="sample-action-row">
          <button class="sample-gold-button" type="button" :disabled="briefingLoading || !farmAnalysis" @click="$emit('loadFarmBriefing')">
            {{ briefingLoading ? t.explaining : t.generateBriefing }}
          </button>
          <button class="sample-ghost-dark" type="button" @click="$emit('navigateTo', 'tasks')">{{ t.openTasks }}</button>
        </div>
      </div>
      <aside class="sample-next-action">
        <span>{{ t.next }}</span>
        <strong>{{ farmBriefing?.next_action || farmAnalysis?.bottleneck?.message_code || t.noAnalysisYet }}</strong>
        <small>{{ farmBriefing?.main_bottleneck || (farmAnalysis?.bottleneck ? formatFindingTitle(farmAnalysis.bottleneck.rule_id) : t.farmBottleneck) }}</small>
        <span class="tag" :class="farmStatusClass">{{ farmStatusLabel }}</span>
      </aside>
    </article>

    <section class="sample-kpi-grid" aria-label="Key performance indicators">
      <article class="sample-kpi-card">
        <span>{{ t.todaysHerdMargin }}</span>
        <strong>{{ formatNumber(farmAnalysis?.summary?.total_estimated_daily_margin, 1) }}</strong>
        <small>{{ t.averagePerCow }} {{ formatNumber(farmAnalysis?.summary?.average_estimated_daily_margin, 1) }}</small>
        <svg class="sample-kpi-sparkline success" viewBox="0 0 120 30" preserveAspectRatio="none" aria-hidden="true">
          <polyline points="0,18 17,16 34,19 51,12 68,14 85,9 102,11 120,7"></polyline>
        </svg>
      </article>
      <article class="sample-kpi-card critical">
        <span>{{ t.recoverableLoss }}</span>
        <strong>{{ formatNumber(farmAnalysis?.summary?.recoverable_loss_estimate, 1) }}</strong>
        <small>{{ farmAnalysis?.summary?.negative_margin_cows || 0 }} {{ t.cowsLosingMoney }}</small>
        <svg class="sample-kpi-sparkline critical" viewBox="0 0 120 30" preserveAspectRatio="none" aria-hidden="true">
          <polyline points="0,12 17,14 34,10 51,17 68,13 85,19 102,16 120,20"></polyline>
        </svg>
      </article>
      <article class="sample-kpi-card warning">
        <span>{{ t.belowExpectedMilk }}</span>
        <strong>{{ farmAnalysis?.summary?.below_expected_milk_cows || 0 }}</strong>
        <small>{{ t.expectedVsActual }}</small>
        <svg class="sample-kpi-sparkline warning" viewBox="0 0 120 30" preserveAspectRatio="none" aria-hidden="true">
          <polyline points="0,10 17,13 34,11 51,17 68,15 85,20 102,18 120,16"></polyline>
        </svg>
      </article>
      <article class="sample-kpi-card">
        <span>{{ t.cowsNeedingAttentionToday }}</span>
        <strong>{{ attentionCount }}</strong>
        <div class="sample-severity-strip" aria-hidden="true">
          <i></i>
          <i></i>
          <i></i>
        </div>
      </article>
    </section>

    <section class="sample-main-grid">
      <article class="sample-card sample-cow-queue">
        <div class="sample-card-header">
          <div>
            <h2>{{ t.cowsNeedingAttentionToday }}</h2>
            <p>{{ t.morningCowQueueText }}</p>
          </div>
          <button class="sample-light-button" type="button" @click="$emit('navigateTo', 'cows')">{{ t.viewCow }}</button>
        </div>

        <p v-if="topCowsToCheck.length === 0" class="muted">{{ t.noAnalysisYet }}</p>
        <button
          v-for="cow in topCowsToCheck"
          v-else
          :key="cow.cow_id"
          class="sample-cow-row"
          type="button"
          @click="$emit('openCowDetail', cow.cow_id)"
        >
          <span class="sample-score" :class="severityClass(cow.severity)">
            <small>{{ t.riskScore }}</small>
            <strong>{{ formatNumber(cow.priority_score, 0) }}</strong>
          </span>
          <span class="sample-cow-main">
            <strong>{{ cow.cow_id }}</strong>
            <span class="sample-reason">{{ cowReason(cow) }}</span>
            <small>{{ t.dim }} {{ cow.days_in_milk ?? '--' }} · {{ formatConfidence(cow.confidence_level) }}</small>
            <em v-if="cowSummaryFor(cow.cow_id)">{{ cowSummaryFor(cow.cow_id) }}</em>
            <em v-else-if="cowSummaryLoading(cow.cow_id)">{{ t.generatingCowSummary }}</em>
          </span>
          <span class="sample-cow-loss">
            <strong>{{ formatNumber(cow.revenue_loss_eur_per_day, 1) }}</strong>
            <small>{{ t.milkGap }} {{ formatNumber(cow.milk_gap_kg, 1) }}</small>
          </span>
        </button>
      </article>

      <aside class="sample-side-stack">
        <article class="sample-card sample-roi">
          <h2>{{ t.weeklyRoiProof }}</h2>
          <p>{{ t.weeklyRoiText }}</p>
          <div class="sample-roi-value">
            <strong>{{ formatNumber(weeklyRoi?.estimated_value_recovered, 1) }}</strong>
            <span>{{ t.valueRecovered }}</span>
          </div>
          <dl>
            <div><dt>{{ t.detectedRecoverableLoss }}</dt><dd>{{ formatNumber(weeklyRoi?.detected_recoverable_loss, 1) }}</dd></div>
            <div><dt>{{ t.actionsCompleted }}</dt><dd>{{ weeklyRoi?.actions_completed || 0 }}</dd></div>
            <div><dt>{{ t.cowsImproved }}</dt><dd>{{ weeklyRoi?.cows_improved_after_action || 0 }}</dd></div>
            <div><dt>{{ t.unresolvedCows }}</dt><dd>{{ weeklyRoi?.unresolved_cows || 0 }}</dd></div>
          </dl>
          <div class="sample-progress"><span></span></div>
        </article>

        <article class="sample-card sample-buckets">
          <h2>{{ t.whatChangedToday }}</h2>
          <button class="sample-bucket critical" type="button" @click="$emit('navigateTo', 'cows')">
            <strong>{{ farmAnalysis?.summary?.negative_margin_cows || negativeMarginCows.length }}</strong>
            <span>{{ t.cowsLosingMoney }}<small>{{ t.estimatedDailyMargin }}</small></span>
          </button>
          <button class="sample-bucket warning" type="button" @click="$emit('navigateTo', 'cows')">
            <strong>{{ farmAnalysis?.summary?.below_expected_milk_cows || belowExpectedMilkCows.length }}</strong>
            <span>{{ t.belowExpectedMilk }}<small>{{ t.expectedVsActual }}</small></span>
          </button>
          <button class="sample-bucket success" type="button" @click="$emit('navigateTo', 'cows')">
            <strong>{{ farmAnalysis?.summary?.positive_margin_declining_cows || positiveDecliningCows.length }}</strong>
            <span>{{ t.positiveButDeclining }}<small>{{ t.checkBeforeNegative }}</small></span>
          </button>
        </article>
      </aside>
    </section>

    <section class="sample-analytics-title">
      <h2>{{ t.herdAnalytics }}</h2>
      <span>{{ t.last14Days }}</span>
    </section>

    <section class="sample-chart-grid">
      <article class="sample-card sample-yield-card">
        <div class="sample-card-header sample-yield-header">
          <div>
            <h2>{{ t.milkYieldVsExpected }}</h2>
            <p>{{ t.dailyHerdAgainstForecast }}</p>
          </div>
          <div class="sample-chart-legend">
            <span><i class="actual"></i>{{ t.actualMilk }}</span>
            <span><i class="expected"></i>{{ t.expectedMilk }}</span>
          </div>
        </div>
        <p v-if="herdMilkSeries.length === 0" class="muted">{{ t.noAnalysisYet }}</p>
        <svg v-else class="sample-yield-line-chart" viewBox="0 0 600 210" aria-label="Milk yield vs expected">
          <line x1="30" y1="30" x2="585" y2="30"></line>
          <line x1="30" y1="70" x2="585" y2="70"></line>
          <line x1="30" y1="110" x2="585" y2="110"></line>
          <line x1="30" y1="150" x2="585" y2="150"></line>
          <line x1="30" y1="190" x2="585" y2="190" class="axis"></line>
          <text v-for="(label, index) in milkAxisLabels" :key="`milk-axis-${index}`" x="0" :y="34 + index * 80">{{ formatNumber(label, 0) }}</text>
          <polygon :points="milkAreaPoints()"></polygon>
          <polyline class="expected-line" :points="milkLinePoints('expected_milk_kg')"></polyline>
          <polyline class="actual-line" :points="milkLinePoints('actual_milk_kg')"></polyline>
          <circle
            v-for="(item, index) in herdMilkSeries"
            :key="`milk-point-${item.observation_date}`"
            :cx="milkPointX(index)"
            :cy="milkPointY(item.actual_milk_kg)"
            r="3.5"
            :class="item.actual_milk_kg < item.expected_milk_kg ? 'below' : 'above'"
          ></circle>
          <text v-for="(label, index) in milkDateLabels" :key="`milk-date-${index}`" :x="[26, 280, 546][index]" y="205">{{ label }}</text>
        </svg>
      </article>

      <article class="sample-card">
        <div class="sample-card-header">
          <div>
            <h2>{{ t.bottleneckChart }}</h2>
            <p>{{ t.farmBottleneck }}</p>
          </div>
        </div>
        <p v-if="!hasChartData(bottleneckChartItems)" class="muted">{{ t.noAnalysisYet }}</p>
        <div v-else class="sample-donut-layout">
          <svg width="130" height="130" viewBox="0 0 160 160" aria-hidden="true">
            <circle cx="80" cy="80" r="60" fill="none" stroke="#F2EFE7" stroke-width="22"></circle>
            <g transform="rotate(-90 80 80)">
              <circle cx="80" cy="80" r="60" fill="none" stroke="#C0492F" stroke-width="22" stroke-dasharray="158.3 218.7"></circle>
              <circle cx="80" cy="80" r="60" fill="none" stroke="#D08A1E" stroke-width="22" stroke-dasharray="101.8 275.2" stroke-dashoffset="-158.3"></circle>
              <circle cx="80" cy="80" r="60" fill="none" stroke="#2B7A8C" stroke-width="22" stroke-dasharray="71.6 305.4" stroke-dashoffset="-260.1"></circle>
            </g>
            <text x="80" y="78" text-anchor="middle">{{ formatNumber(farmAnalysis?.bottleneck?.economic_impact_estimate, 0) }}</text>
            <text x="80" y="96" text-anchor="middle">{{ t.recoverableLoss }}</text>
          </svg>
          <div class="sample-legend">
            <div v-for="item in bottleneckChartItems" :key="item.label"><i></i><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div>
          </div>
        </div>
      </article>
    </section>

    <article class="sample-card">
      <div class="sample-card-header">
        <div>
          <h2>{{ t.priorityChart }}</h2>
          <p>{{ t.attention }}</p>
        </div>
      </div>
      <p v-if="!hasChartData(priorityChartItems)" class="muted">{{ t.noAnalysisYet }}</p>
      <div v-else class="bar-chart">
        <div v-for="item in priorityChartItems" :key="item.label" class="bar-row">
          <div class="bar-row-label"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div>
          <div class="bar-track" :class="item.tone"><span :style="{ width: chartBarWidth(item.value, priorityChartItems) }"></span></div>
        </div>
      </div>
    </article>

    <article class="sample-card">
      <div class="sample-card-header">
        <div>
          <h2>{{ t.marginChart }}</h2>
          <p>{{ t.estimatedDailyMargin }}</p>
        </div>
      </div>
      <p v-if="!hasChartData(marginChartItems)" class="muted">{{ t.noAnalysisYet }}</p>
      <div v-else class="bar-chart">
        <div v-for="item in marginChartItems" :key="item.label" class="bar-row">
          <div class="bar-row-label"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div>
          <div class="bar-track" :class="item.tone"><span :style="{ width: chartBarWidth(item.value, marginChartItems) }"></span></div>
        </div>
      </div>
    </article>
  </section>
</template>
