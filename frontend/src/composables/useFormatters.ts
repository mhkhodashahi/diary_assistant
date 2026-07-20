import type { ComputedRef, Ref } from 'vue'

import type { AnalysisFinding, CowAnalysis, CowPerformanceSummary } from '../lib/api'
import type { Language } from '../lib/i18n'

type Messages = Record<string, string>

export function useFormatters(language: Ref<Language>, t: ComputedRef<Messages>) {
  function severityClass(severity: 'monitor' | 'review' | 'urgent') {
    if (severity === 'urgent') return 'critical'
    if (severity === 'review') return 'warning'
    return 'info'
  }

  function formatFindingTitle(ruleId: AnalysisFinding['rule_id']) {
    const titles = {
      scc_risk: t.value.sccRiskTitle,
      low_milk: t.value.lowMilkTitle,
      low_protein: t.value.lowProteinTitle,
      low_margin: t.value.lowMarginTitle,
      positive_margin_decline: t.value.positiveMarginDeclineTitle,
      data_quality: t.value.importWarnings
    }
    return titles[ruleId]
  }

  function formatCategory(category: AnalysisFinding['category']) {
    const labels = {
      attention: t.value.attention,
      economic_risk: t.value.economicRisk,
      milk_quality_risk: t.value.milkQualityRisk,
      declining_performance: t.value.decliningPerformance,
      data_quality: t.value.importWarnings
    }
    return labels[category]
  }

  function formatPattern(pattern: AnalysisFinding['pattern']) {
    const labels = {
      new: t.value.newPattern,
      repeated: t.value.repeated,
      chronic: t.value.chronic,
      worsening: t.value.worsening,
      improving: t.value.improving,
      recovered: t.value.recovered,
      fluctuating: t.value.fluctuating
    } as const
    return pattern ? labels[pattern] : '--'
  }

  function formatDate(value: string | null | undefined) {
    if (!value) return '--'
    return new Intl.DateTimeFormat(language.value === 'de' ? 'de-DE' : 'en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric'
    }).format(new Date(value))
  }

  function formatNumber(value: number | null | undefined, digits = 1) {
    if (value === null || value === undefined) return '--'
    return new Intl.NumberFormat(language.value === 'de' ? 'de-DE' : 'en-US', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    }).format(value)
  }

  function formatConfidence(level: string | null | undefined) {
    if (level === 'high') return t.value.highConfidence
    if (level === 'low') return t.value.lowConfidence
    return t.value.mediumConfidence
  }

  function cowReason(cow: { main_reason?: AnalysisFinding['rule_id'] | null; findings?: AnalysisFinding[] }) {
    const reason = cow.main_reason || cow.findings?.[0]?.rule_id
    return reason ? formatFindingTitle(reason) : t.value.noAnalysisYet
  }

  function trendDirection(value: number | null | undefined) {
    if (value === null || value === undefined) return t.value.steady
    if (value > 0) return t.value.rising
    if (value < 0) return t.value.falling
    return t.value.steady
  }

  function currentFromPrevious(previous: number | null | undefined, delta: number | null | undefined) {
    if (previous === null || previous === undefined || delta === null || delta === undefined) return null
    return previous + delta
  }

  function maxChartValue(items: Array<{ value: number }>) {
    return Math.max(1, ...items.map((item) => item.value))
  }

  function chartBarWidth(value: number, items: Array<{ value: number }>) {
    return `${Math.max(4, (value / maxChartValue(items)) * 100)}%`
  }

  function hasChartData(items: Array<{ value: number }>) {
    return items.some((item) => item.value > 0)
  }

  function formatEvidenceKey(value: string) {
    return value
      .replace(/_/g, ' ')
      .replace(/\bjson\b/gi, '')
      .replace(/\s+/g, ' ')
      .trim()
  }

  function detailMetricCards(metric: CowAnalysis['metrics'][number] | null) {
    if (!metric) return []
    return [
      {
        label: t.value.previousValues,
        value: formatNumber(metric.milk_kg_previous, 1),
        note: `${t.value.milkKg} / ${t.value.observationDate}`
      },
      {
        label: t.value.expectedMilk,
        value: formatNumber(metric.expected_milk_kg, 1),
        note: `${t.value.milkGap} ${formatNumber(metric.milk_gap_kg, 1)}`
      },
      {
        label: t.value.milkLoss,
        value: formatNumber(metric.milk_loss_kg, 1),
        note: `${t.value.revenueLoss} ${formatNumber(metric.revenue_loss_eur_per_day, 1)}`
      },
      {
        label: t.value.rolling3,
        value: formatNumber(metric.milk_kg_rolling_3, 1),
        note: t.value.milkKg
      },
      {
        label: t.value.rolling5,
        value: formatNumber(metric.scc_rolling_5, 0),
        note: t.value.sccRiskTitleShort
      },
      {
        label: t.value.herdContext,
        value: formatNumber(metric.herd_percentile_margin_similar_context, 0),
        note: t.value.estimatedDailyMargin
      }
    ]
  }

  function snapshotStatus(snapshot: CowPerformanceSummary) {
    if (snapshot.severity === 'urgent') return t.value.needsAttention
    if (snapshot.severity === 'review') return t.value.review
    return t.value.steady
  }

  return {
    chartBarWidth,
    cowReason,
    currentFromPrevious,
    detailMetricCards,
    formatCategory,
    formatConfidence,
    formatDate,
    formatEvidenceKey,
    formatFindingTitle,
    formatNumber,
    formatPattern,
    hasChartData,
    severityClass,
    snapshotStatus,
    trendDirection
  }
}
