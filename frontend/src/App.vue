<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  addWorker,
  completeTask,
  createFarm,
  dismissTask,
  generateTasks,
  getCowAnalysis,
  getLatestFarmAnalysis,
  getWeeklyRoiSummary,
  getFarmRuleSettings,
  getFarmSettings,
  getMarginPreview,
  listTasks,
  listFarms,
  listMembers,
  runFarmAnalysis,
  updateFarmRuleSettings,
  updateFarmSettings,
  uploadCsvImports,
  refreshBackendSession,
  signInWithBackend,
  signOutWithBackend,
  signUpWithBackend,
  type AnalysisFinding,
  type AppSession,
  type AssistantTask,
  type CowAnalysis,
  type FarmAnalysis,
  type CsvImportResponse,
  type Farm,
  type FarmMember,
  type FarmRuleSettings,
  type FarmSettings,
  type MarginPreview,
  type TaskDecisionReason,
  type WeeklyRoiSummary
} from './lib/api'
import { useAssistantExplanations } from './composables/useAssistantExplanations'
import { useFormatters } from './composables/useFormatters'
import { useI18n, type Language } from './lib/i18n'
import CowsView from './views/CowsView.vue'
import DashboardView from './views/DashboardView.vue'
import ImportsView from './views/ImportsView.vue'
import MembersView from './views/MembersView.vue'
import SettingsView from './views/SettingsView.vue'
import TasksView from './views/TasksView.vue'

const { language, setLanguage, t } = useI18n()
const sessionStorageKey = 'farm_ai_assistant_session'

const session = ref<AppSession | null>(null)
const email = ref('')
const password = ref('')
const farmName = ref('')
const workerUserId = ref('')
const workerEmail = ref('')
const farms = ref<Farm[]>([])
const members = ref<FarmMember[]>([])
const selectedFarm = ref<Farm | null>(null)
const loading = ref(false)
const importing = ref(false)
const error = ref<string | null>(null)
const sidebarOpen = ref(false)
const theme = ref<'light' | 'dark'>('light')
const currentView = ref<'dashboard' | 'cows' | 'imports' | 'members' | 'tasks' | 'settings'>('dashboard')
const selectedImportFiles = ref<File[]>([])
const latestImport = ref<CsvImportResponse | null>(null)
const farmSettings = ref<FarmSettings | null>(null)
const ruleSettings = ref<FarmRuleSettings | null>(null)
const marginPreview = ref<MarginPreview | null>(null)
const farmAnalysis = ref<FarmAnalysis | null>(null)
const weeklyRoi = ref<WeeklyRoiSummary | null>(null)
const tasks = ref<AssistantTask[]>([])
const selectedCowAnalysis = ref<CowAnalysis | null>(null)
const selectedCowId = ref<string | null>(null)
const loadingCowDetail = ref(false)
const showImportDetails = ref(false)
const taskListFilter = ref<'current' | 'history' | 'all'>('current')
const cowSearch = ref('')
const cowFilter = ref<'all' | 'attention' | 'economic' | 'quality' | 'below_expected' | 'negative_margin'>('all')
const cowSort = ref<'priority' | 'revenue_loss' | 'milk_gap' | 'margin' | 'cow_id' | 'dim'>('priority')
const marginPreviewForm = ref({
  milk_kg: 30,
  ration_group: 'mid_lactation',
  feed_cost_eur: '',
  medicine_cost_eur: '',
  vet_cost_eur: '',
  other_cost_eur: ''
})
const statusMessage = ref<string | null>(null)
const taskActionLoading = ref<{ taskId: string; action: 'complete' | 'dismiss' } | null>(null)

const {
  farmBriefing,
  taskExplanations,
  briefingLoading,
  taskExplanationLoadingId,
  cowSummaryFor,
  cowSummaryLoading,
  hydrateTaskExplanations,
  loadCowSummary,
  loadFarmBriefing,
  loadTaskExplanation,
  refreshStoredBriefing,
  resetAssistantExplanations
} = useAssistantExplanations({ session, selectedFarm, language, error })

const {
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
} = useFormatters(language, t)

const currentUserEmail = computed(() => session.value?.user.email || '')
const ownerCount = computed(() => members.value.filter((member) => member.role === 'owner').length)
const workerCount = computed(() => members.value.filter((member) => member.role === 'worker').length)
const activeFarmName = computed(() => selectedFarm.value?.name || t.value.noFarmSelected)
const attentionCount = computed(() => farmAnalysis.value?.cows_needing_attention.length || 0)
const topCowsToCheck = computed(() => farmAnalysis.value?.cows_needing_attention.slice(0, 5) || [])
const negativeMarginCows = computed(() => topCowsToCheck.value.filter((cow) => (cow.estimated_daily_margin ?? 0) < 0))
const belowExpectedMilkCows = computed(() => topCowsToCheck.value.filter((cow) => (cow.milk_loss_kg ?? 0) > 0))
const positiveDecliningCows = computed(() =>
  topCowsToCheck.value.filter((cow) => cow.findings.some((finding) => finding.rule_id === 'positive_margin_decline'))
)
const TASK_CURRENT_WINDOW_DAYS = 90
const isCurrentTask = (task: AssistantTask) => {
  if (task.status !== 'open') return false
  const createdFor = Date.parse(task.created_for_date)
  if (Number.isNaN(createdFor)) return false
  const ageDays = (Date.now() - createdFor) / (1000 * 60 * 60 * 24)
  return ageDays <= TASK_CURRENT_WINDOW_DAYS
}
const currentTasks = computed(() => tasks.value.filter(isCurrentTask))
const historyTasks = computed(() => tasks.value.filter((task) => task.status === 'completed'))
const visibleTasks = computed(() => {
  if (taskListFilter.value === 'all') return tasks.value
  if (taskListFilter.value === 'history') return historyTasks.value
  return currentTasks.value
})
const openTaskCount = computed(() => currentTasks.value.length)
const totalOpenTaskCount = computed(() => tasks.value.filter((task) => task.status === 'open').length)
const olderOpenTaskCount = computed(() => tasks.value.filter((task) => task.status === 'open' && !isCurrentTask(task)).length)
const currentViewLabel = computed(() => {
  switch (currentView.value) {
    case 'imports':
      return t.value.csvImports
    case 'cows':
      return t.value.cows
    case 'members':
      return t.value.members
    case 'tasks':
      return t.value.taskQueue
    case 'settings':
      return t.value.settings
    default:
      return t.value.operationsDashboard
  }
})
const importFileCount = computed(() => latestImport.value?.batch.files_count || 0)
const importSummaryMetrics = computed(() =>
  latestImport.value
    ? [
        { label: t.value.importedRows, value: latestImport.value.batch.observations_imported },
        { label: t.value.updatedRows, value: latestImport.value.batch.observations_updated },
        { label: t.value.skippedRows, value: latestImport.value.batch.skipped_rows }
      ]
    : []
)
const taskInbox = computed(() => currentTasks.value.slice(0, 5))
const latestMetric = computed(() => selectedCowAnalysis.value?.metrics[0] || null)
const recentCowMetrics = computed(() => selectedCowAnalysis.value?.metrics || [])
const detailFindings = computed(() => selectedCowAnalysis.value?.findings.slice(0, 6) || [])
const cowSnapshots = computed(() => farmAnalysis.value?.cow_snapshots || [])
const attentionCowIds = computed(() => new Set((farmAnalysis.value?.cows_needing_attention || []).map((cow) => cow.cow_id)))
const findingsByCow = computed(() => {
  const grouped = new Map<string, AnalysisFinding[]>()
  for (const finding of farmAnalysis.value?.findings || []) {
    if (!finding.cow_id) continue
    grouped.set(finding.cow_id, [...(grouped.get(finding.cow_id) || []), finding])
  }
  return grouped
})
const visibleCowSnapshots = computed(() => {
  const search = cowSearch.value.trim().toLowerCase()
  const filtered = cowSnapshots.value.filter((cow) => {
    if (search && !cow.cow_id.toLowerCase().includes(search)) return false
    const findings = findingsByCow.value.get(cow.cow_id) || []
    switch (cowFilter.value) {
      case 'attention':
        return attentionCowIds.value.has(cow.cow_id)
      case 'economic':
        return findings.some((finding) => finding.category === 'economic_risk') || (cow.estimated_daily_margin ?? 0) < 0
      case 'quality':
        return findings.some((finding) => finding.category === 'milk_quality_risk')
      case 'below_expected':
        return (cow.milk_loss_kg ?? 0) > 0
      case 'negative_margin':
        return (cow.estimated_daily_margin ?? 0) < 0
      default:
        return true
    }
  })
  const sorted = filtered.slice()
  sorted.sort((left, right) => {
    switch (cowSort.value) {
      case 'revenue_loss':
        return (right.revenue_loss_eur_per_day ?? 0) - (left.revenue_loss_eur_per_day ?? 0)
      case 'milk_gap':
        return (right.milk_gap_kg ?? 0) - (left.milk_gap_kg ?? 0)
      case 'margin':
        return (left.estimated_daily_margin ?? Number.POSITIVE_INFINITY) - (right.estimated_daily_margin ?? Number.POSITIVE_INFINITY)
      case 'cow_id':
        return left.cow_id.localeCompare(right.cow_id, undefined, { numeric: true })
      case 'dim':
        return (right.days_in_milk ?? -1) - (left.days_in_milk ?? -1)
      default:
        return (
          (right.recoverable_loss_estimate ?? 0) - (left.recoverable_loss_estimate ?? 0) ||
          (right.max_risk_score ?? 0) - (left.max_risk_score ?? 0)
        )
    }
  })
  return sorted
})
const topPerformers = computed(() => cowSnapshots.value.slice(0, 5))
const worstPerformers = computed(() => {
  const topIds = new Set(topPerformers.value.map((cow) => cow.cow_id))
  return cowSnapshots.value
    .filter((cow) => !topIds.has(cow.cow_id))
    .slice(-5)
    .reverse()
})
const farmStatusClass = computed(() => {
  switch (farmBriefing.value?.status_label) {
    case 'high_workload_today':
    case 'needs_attention':
      return 'critical'
    case 'data_incomplete':
      return 'warning'
    default:
      return 'info'
  }
})
const farmStatusLabel = computed(() => {
  switch (farmBriefing.value?.status_label) {
    case 'good':
      return t.value.goodStatus
    case 'stable':
      return t.value.steady
    case 'needs_attention':
      return t.value.statusNeedsAttention
    case 'high_workload_today':
      return t.value.statusHighWorkload
    case 'data_incomplete':
      return t.value.dataIncomplete
    default:
      return ''
  }
})
const selectedCowTasks = computed(() =>
  tasks.value
    .filter((task) => task.cow_id === selectedCowId.value)
    .slice()
    .sort((left, right) => Date.parse(right.updated_at) - Date.parse(left.updated_at))
)
const selectedCowDecisions = computed(() => selectedCowTasks.value.filter((task) => task.farmer_decision))
const bottleneckChartItems = computed(() => {
  const counts = new Map<AnalysisFinding['rule_id'], number>()
  for (const finding of farmAnalysis.value?.findings || []) {
    counts.set(finding.rule_id, (counts.get(finding.rule_id) || 0) + 1)
  }
  return Array.from(counts.entries())
    .map(([ruleId, value]) => ({ label: formatFindingTitle(ruleId), value }))
    .sort((left, right) => right.value - left.value)
    .slice(0, 5)
})
const priorityChartItems = computed(() => [
  { label: t.value.urgentAction, value: farmAnalysis.value?.summary?.urgent_cows || 0, tone: 'critical' },
  { label: t.value.review, value: farmAnalysis.value?.summary?.review_cows || 0, tone: 'warning' },
  { label: t.value.attention, value: farmAnalysis.value?.summary?.monitor_items || 0, tone: 'info' }
])
const marginChartItems = computed(() => {
  const bands = [
    { label: t.value.lowMargin, value: 0, tone: 'critical' },
    { label: t.value.steady, value: 0, tone: 'warning' },
    { label: t.value.goodStatus, value: 0, tone: 'info' }
  ]
  for (const cow of cowSnapshots.value) {
    const margin = cow.estimated_daily_margin
    if (margin === null || margin === undefined) continue
    if (margin < 0) {
      bands[0].value += 1
    } else if (margin < 10) {
      bands[1].value += 1
    } else {
      bands[2].value += 1
    }
  }
  return bands
})
const taskStatusChartItems = computed(() => [
  { label: t.value.currentTasks, value: currentTasks.value.length, tone: 'critical' },
  { label: t.value.taskHistory, value: historyTasks.value.length, tone: 'info' },
  { label: t.value.openOlderTasks, value: olderOpenTaskCount.value, tone: 'warning' }
])
const memberInitials = computed(() =>
  members.value.slice(0, 4).map((member) => {
    const source = member.email || member.supabase_user_id
    return source.slice(0, 2).toUpperCase()
  })
)

onMounted(async () => {
  const savedTheme = localStorage.getItem('theme')
  theme.value = savedTheme === 'dark' ? 'dark' : 'light'
  document.documentElement.setAttribute('data-theme', theme.value)
  syncViewFromHash()

  session.value = await loadStoredSession()
  window.addEventListener('hashchange', syncViewFromHash)
})

watch(session, async (nextSession) => {
  if (nextSession) {
    await refreshFarms()
  } else {
    farms.value = []
    selectedFarm.value = null
    members.value = []
    farmSettings.value = null
    ruleSettings.value = null
    marginPreview.value = null
    farmAnalysis.value = null
    weeklyRoi.value = null
    tasks.value = []
    resetAssistantExplanations()
  }
})

watch([topCowsToCheck, currentView, language], async () => {
  if (!session.value || !selectedFarm.value || !isView('dashboard')) return
  for (const cow of topCowsToCheck.value) {
    await loadCowSummary(cow.cow_id)
  }
})

function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  localStorage.setItem('theme', theme.value)
  document.documentElement.setAttribute('data-theme', theme.value)
}

async function run(action: () => Promise<void>) {
  loading.value = true
  error.value = null
  statusMessage.value = null
  try {
    await action()
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Unexpected error'
  } finally {
    loading.value = false
  }
}

async function loadStoredSession() {
  const stored = localStorage.getItem(sessionStorageKey)
  if (!stored) return null
  try {
    const parsed = JSON.parse(stored) as AppSession
    const expiresAt = parsed.expires_at || 0
    if (expiresAt > 0 && expiresAt <= Math.floor(Date.now() / 1000) + 60) {
      const refreshed = await refreshBackendSession(parsed.refresh_token)
      localStorage.setItem(sessionStorageKey, JSON.stringify(refreshed))
      return refreshed
    }
    return parsed
  } catch {
    localStorage.removeItem(sessionStorageKey)
    return null
  }
}

function saveSession(nextSession: AppSession) {
  localStorage.setItem(sessionStorageKey, JSON.stringify(nextSession))
  session.value = nextSession
}

function clearSession() {
  localStorage.removeItem(sessionStorageKey)
  session.value = null
}

async function signIn() {
  await run(async () => {
    const nextSession = await signInWithBackend(email.value, password.value)
    saveSession(nextSession)
  })
}

async function signUp() {
  await run(async () => {
    const nextSession = await signUpWithBackend(email.value, password.value)
    saveSession(nextSession)
  })
}

async function signOut() {
  const currentSession = session.value
  clearSession()
  if (currentSession) {
    try {
      await signOutWithBackend(currentSession)
    } catch {
      // Local sign-out should still complete if the remote session is already gone.
    }
  }
}

async function refreshFarms() {
  if (!session.value) return
  await run(async () => {
    farms.value = await listFarms(session.value as AppSession)
    selectedFarm.value = selectedFarm.value
      ? farms.value.find((farm) => farm.id === selectedFarm.value?.id) || farms.value[0] || null
      : farms.value[0] || null
    await refreshMembers()
    await refreshSettings()
    await refreshAnalysis()
    await refreshTasks()
  })
}

async function createFarmAccount() {
  if (!session.value || !farmName.value.trim()) return
  await run(async () => {
    const farm = await createFarm(session.value as AppSession, farmName.value.trim())
    farmName.value = ''
    selectedFarm.value = farm
    await refreshFarms()
  })
}

async function refreshMembers() {
  if (!session.value || !selectedFarm.value) {
    members.value = []
    return
  }
  members.value = await listMembers(session.value, selectedFarm.value.id)
}

async function refreshSettings() {
  if (!session.value || !selectedFarm.value) {
    farmSettings.value = null
    ruleSettings.value = null
    marginPreview.value = null
    return
  }

  const [nextFarmSettings, nextRuleSettings] = await Promise.all([
    getFarmSettings(session.value, selectedFarm.value.id),
    getFarmRuleSettings(session.value, selectedFarm.value.id)
  ])
  farmSettings.value = nextFarmSettings
  ruleSettings.value = nextRuleSettings
}

async function refreshAnalysis() {
  if (!session.value || !selectedFarm.value) {
    farmAnalysis.value = null
    return
  }

  try {
    farmAnalysis.value = await getLatestFarmAnalysis(session.value, selectedFarm.value.id)
    await refreshStoredBriefing()
    weeklyRoi.value = await getWeeklyRoiSummary(session.value, selectedFarm.value.id)
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Unexpected error'
  }
}

async function runAnalysisForExistingData() {
  if (!session.value || !selectedFarm.value) return
  await run(async () => {
    farmAnalysis.value = await runFarmAnalysis(session.value as AppSession, selectedFarm.value!.id)
    await refreshAnalysis()
    await refreshTasks(true)
    statusMessage.value = t.value.analysisReady
  })
}

async function refreshTasks(generate = false) {
  if (!session.value || !selectedFarm.value) {
    tasks.value = []
    return
  }
  try {
    if (generate) {
      await generateTasks(session.value, selectedFarm.value.id)
    }
    tasks.value = await listTasks(session.value, selectedFarm.value.id)
    hydrateTaskExplanations(tasks.value)
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Unexpected error'
  }
}

async function openCowDetail(cowId: string) {
  if (!session.value || !selectedFarm.value) return
  currentView.value = 'cows'
  window.location.hash = 'cows'
  selectedCowId.value = cowId
  loadingCowDetail.value = true
  try {
    const [analysis] = await Promise.all([
      getCowAnalysis(session.value, selectedFarm.value.id, cowId),
      loadCowSummary(cowId)
    ])
    selectedCowAnalysis.value = analysis
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Unexpected error'
  } finally {
    loadingCowDetail.value = false
  }
}

async function selectFarm(farm: Farm) {
  selectedFarm.value = farm
  sidebarOpen.value = false
  await refreshMembers()
  await refreshSettings()
  await refreshAnalysis()
  await refreshTasks()
}

function syncViewFromHash() {
  const hash = window.location.hash.replace('#', '')
  if (hash === 'imports' || hash === 'members' || hash === 'tasks' || hash === 'settings' || hash === 'dashboard' || hash === 'cows') {
    currentView.value = hash
  } else {
    currentView.value = 'dashboard'
  }
}

function navigateTo(view: 'dashboard' | 'cows' | 'imports' | 'members' | 'tasks' | 'settings') {
  currentView.value = view
  window.location.hash = view
  sidebarOpen.value = false
}

function isView(view: 'dashboard' | 'cows' | 'imports' | 'members' | 'tasks' | 'settings') {
  return currentView.value === view
}

function onLanguageChange(event: Event) {
  setLanguage((event.target as HTMLSelectElement).value as Language)
  if (session.value && selectedFarm.value) {
    void refreshStoredBriefing()
  }
}

async function addWorkerMember() {
  if (!session.value || !selectedFarm.value || !workerUserId.value.trim()) return
  await run(async () => {
    await addWorker(
      session.value as AppSession,
      selectedFarm.value?.id as string,
      workerUserId.value.trim(),
      workerEmail.value.trim()
    )
    workerUserId.value = ''
    workerEmail.value = ''
    await refreshMembers()
  })
}

function onImportFilesChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedImportFiles.value = Array.from(input.files || [])
}

async function importCsvFiles() {
  if (!session.value || !selectedFarm.value || selectedImportFiles.value.length === 0) return
  importing.value = true
  error.value = null
  try {
    latestImport.value = await uploadCsvImports(
      session.value as AppSession,
      selectedFarm.value.id,
      selectedImportFiles.value
    )
    selectedImportFiles.value = []
    await refreshAnalysis()
    await refreshTasks()
    showImportDetails.value = true
    statusMessage.value = t.value.analysisReady
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Unexpected error'
  } finally {
    importing.value = false
  }
}

function updateRationGroupCost(group: string, value: string) {
  if (!farmSettings.value) return
  farmSettings.value = {
    ...farmSettings.value,
    ration_group_costs_json: {
      ...farmSettings.value.ration_group_costs_json,
      [group]: Number(value)
    }
  }
}

async function saveFarmSettings() {
  if (!session.value || !selectedFarm.value || !farmSettings.value) return
  const farmId = selectedFarm.value.id
  await run(async () => {
    farmSettings.value = await updateFarmSettings(session.value as AppSession, farmId, {
      milk_price_per_kg: Number(farmSettings.value?.milk_price_per_kg || 0),
      default_feed_cost_eur: Number(farmSettings.value?.default_feed_cost_eur || 0),
      default_medicine_cost_eur: Number(farmSettings.value?.default_medicine_cost_eur || 0),
      default_vet_cost_eur: Number(farmSettings.value?.default_vet_cost_eur || 0),
      default_other_cost_eur: Number(farmSettings.value?.default_other_cost_eur || 0),
      currency: farmSettings.value?.currency || 'EUR',
      ration_group_costs_json: farmSettings.value?.ration_group_costs_json || {}
    })
    statusMessage.value = t.value.settingsSaved
  })
}

async function saveRuleSettings() {
  if (!session.value || !selectedFarm.value || !ruleSettings.value) return
  const farmId = selectedFarm.value.id
  await run(async () => {
    ruleSettings.value = await updateFarmRuleSettings(session.value as AppSession, farmId, {
      high_scc_threshold: Number(ruleSettings.value?.high_scc_threshold || 0),
      very_high_scc_threshold: Number(ruleSettings.value?.very_high_scc_threshold || 0),
      severe_scc_threshold: Number(ruleSettings.value?.severe_scc_threshold || 0),
      low_protein_threshold: Number(ruleSettings.value?.low_protein_threshold || 0),
      good_protein_threshold: Number(ruleSettings.value?.good_protein_threshold || 0),
      low_margin_threshold: Number(ruleSettings.value?.low_margin_threshold || 0),
      fat_protein_ratio_low_threshold:
        ruleSettings.value?.fat_protein_ratio_low_threshold === null ? null : Number(ruleSettings.value?.fat_protein_ratio_low_threshold || 0),
      fat_protein_ratio_high_threshold:
        ruleSettings.value?.fat_protein_ratio_high_threshold === null ? null : Number(ruleSettings.value?.fat_protein_ratio_high_threshold || 0),
      urea_low_threshold: ruleSettings.value?.urea_low_threshold === null ? null : Number(ruleSettings.value?.urea_low_threshold || 0),
      urea_high_threshold: ruleSettings.value?.urea_high_threshold === null ? null : Number(ruleSettings.value?.urea_high_threshold || 0),
      early_lactation_min_milk_kg: Number(ruleSettings.value?.early_lactation_min_milk_kg || 0),
      mid_lactation_min_milk_kg: Number(ruleSettings.value?.mid_lactation_min_milk_kg || 0),
      late_lactation_min_milk_kg: Number(ruleSettings.value?.late_lactation_min_milk_kg || 0)
    })
    statusMessage.value = t.value.ruleSettingsSaved
  })
}

async function previewMargin() {
  if (!session.value || !selectedFarm.value) return
  const farmId = selectedFarm.value.id
  await run(async () => {
    marginPreview.value = await getMarginPreview(session.value as AppSession, farmId, {
      milk_kg: Number(marginPreviewForm.value.milk_kg || 0),
      ration_group: marginPreviewForm.value.ration_group,
      feed_cost_eur: marginPreviewForm.value.feed_cost_eur === '' ? undefined : Number(marginPreviewForm.value.feed_cost_eur),
      medicine_cost_eur:
        marginPreviewForm.value.medicine_cost_eur === '' ? undefined : Number(marginPreviewForm.value.medicine_cost_eur),
      vet_cost_eur: marginPreviewForm.value.vet_cost_eur === '' ? undefined : Number(marginPreviewForm.value.vet_cost_eur),
      other_cost_eur: marginPreviewForm.value.other_cost_eur === '' ? undefined : Number(marginPreviewForm.value.other_cost_eur)
    })
  })
}

async function markTask(taskId: string, action: 'complete' | 'dismiss', decisionReason?: TaskDecisionReason) {
  if (!session.value || !selectedFarm.value) return
  taskActionLoading.value = { taskId, action }
  const reason = decisionReason || (action === 'complete' ? 'treated_it' : 'monitoring')
  try {
    await run(async () => {
      if (action === 'complete') {
        await completeTask(session.value as AppSession, selectedFarm.value!.id, taskId, undefined, reason)
      } else {
        await dismissTask(session.value as AppSession, selectedFarm.value!.id, taskId, undefined, reason)
      }
      await refreshTasks()
    })
  } finally {
    taskActionLoading.value = null
  }
}

</script>

<template>
  <a class="sr-only" href="#main-content">{{ t.skipToContent }}</a>

  <div class="app-shell" :class="{ 'sidebar-open': sidebarOpen, 'auth-shell': !session }">
    <aside v-if="session" class="sidebar" aria-label="Primary">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">FA</div>
        <div class="brand-copy">
          <strong>{{ t.workspace }}</strong>
          <span>{{ t.appTitle }}</span>
        </div>
      </div>

      <nav class="sidebar-group" aria-label="Workspace sections">
        <span class="sidebar-label">{{ t.workspaceNav }}</span>
        <a class="nav-link" :class="{ active: isView('dashboard') }" href="#dashboard" @click.prevent="navigateTo('dashboard')"><span>{{ t.operationsDashboard }}</span><span class="nav-meta">{{ farms.length }}</span></a>
        <a class="nav-link" :class="{ active: isView('cows') }" href="#cows" @click.prevent="navigateTo('cows')"><span>{{ t.cows }}</span><span class="nav-meta">{{ cowSnapshots.length }}</span></a>
        <a class="nav-link" :class="{ active: isView('settings') }" href="#settings" @click.prevent="navigateTo('settings')"><span>{{ t.settings }}</span></a>
        <a class="nav-link" :class="{ active: isView('tasks') }" href="#tasks" @click.prevent="navigateTo('tasks')"><span>{{ t.taskQueue }}</span><span class="nav-meta">{{ openTaskCount }}</span></a>
        <a class="nav-link" :class="{ active: isView('members') }" href="#members" @click.prevent="navigateTo('members')"><span>{{ t.members }}</span><span class="nav-meta">{{ members.length }}</span></a>
        <a class="nav-link" :class="{ active: isView('imports') }" href="#imports" @click.prevent="navigateTo('imports')"><span>{{ t.csvImports }}</span><span class="nav-meta">{{ importFileCount }}</span></a>
      </nav>

      <section class="farm-summary" aria-label="Farm summary">
        <div>
          <span class="eyebrow">{{ t.activeAccount }}</span>
          <h2>{{ activeFarmName }}</h2>
          <p>{{ selectedFarm?.current_user_role || t.noRoleYet }}</p>
        </div>
        <div class="member-stack">
          <div class="avatars" aria-hidden="true">
            <span v-if="memberInitials.length === 0" class="avatar">--</span>
            <span v-for="initials in memberInitials" :key="initials" class="avatar">{{ initials }}</span>
          </div>
          <span class="mini-chip">{{ members.length }} {{ t.members }}</span>
        </div>
      </section>
    </aside>

    <div class="main-wrap">
      <header class="topbar">
        <div class="topbar-left">
          <button v-if="session" class="icon-button menu-toggle" type="button" :aria-label="t.openMenu" @click="sidebarOpen = !sidebarOpen">
            <span aria-hidden="true">=</span>
          </button>
          <span class="pill"></span>
          <span v-if="session" class="pill">{{ currentViewLabel }}</span>
          <span v-if="session" class="pill">{{ activeFarmName }}</span>
        </div>
        <div class="topbar-right">
          <label class="language-switch" :aria-label="t.language">
            <span class="sr-only">{{ t.language }}</span>
            <select :value="language" @change="onLanguageChange">
              <option value="en">English</option>
              <option value="de">Deutsch</option>
            </select>
          </label>
          <button class="theme-toggle" type="button" :aria-label="t.switchTheme" @click="toggleTheme">
            <span aria-hidden="true">{{ theme === 'dark' ? 'S' : 'M' }}</span>
          </button>
          <button v-if="session" class="ghost-button" type="button" @click="signOut">{{ t.signOut }}</button>
        </div>
      </header>

      <main id="main-content" class="content">
        <p v-if="error" class="error">{{ error }}</p>
        <p v-if="statusMessage" class="success-banner">{{ statusMessage }}</p>

        <section v-if="!session" class="auth-layout">
          <article class="hero-card">
            <div>
              <div class="hero-top">
                <span class="tag success">{{ t.rulesFirst }}</span>
                <span class="mini-chip">{{ t.twoLanguages }}</span>
              </div>
              <h1>{{ t.authHeadline }}</h1>
              <p>{{ t.authText }}</p>
            </div>
            <div class="status-strip">
              <span class="status-chip"></span>
            </div>
          </article>

          <form class="panel auth-panel" @submit.prevent="signIn">
            <div class="panel-header">
              <div>
                <span class="section-eyebrow">{{ t.activeAccount }}</span>
                <h2>{{ t.signIn }}</h2>
                <p>{{ t.authPanelText }}</p>
              </div>
            </div>
            <label>
              {{ t.email }}
              <input v-model="email" type="email" autocomplete="email" />
            </label>
            <label>
              {{ t.password }}
              <input v-model="password" type="password" autocomplete="current-password" />
            </label>
            <div class="button-row">
              <button class="primary-button" :disabled="loading">{{ t.signIn }}</button>
              <button class="ghost-button" :disabled="loading" type="button" @click="signUp">{{ t.signUp }}</button>
            </div>
          </form>
        </section>

        <template v-else>


          <DashboardView
            v-if="isView('dashboard')"
            :t="t"
            :active-farm-name="activeFarmName"
            :selected-farm="selectedFarm"
            :farm-analysis="farmAnalysis"
            :weekly-roi="weeklyRoi"
            :farm-briefing="farmBriefing"
            :top-cows-to-check="topCowsToCheck"
            :negative-margin-cows="negativeMarginCows"
            :below-expected-milk-cows="belowExpectedMilkCows"
            :positive-declining-cows="positiveDecliningCows"
            :attention-count="attentionCount"
            :open-task-count="openTaskCount"
            :loading="loading"
            :briefing-loading="briefingLoading"
            :farm-status-class="farmStatusClass"
            :farm-status-label="farmStatusLabel"
            :bottleneck-chart-items="bottleneckChartItems"
            :priority-chart-items="priorityChartItems"
            :margin-chart-items="marginChartItems"
            :task-status-chart-items="taskStatusChartItems"
            :format-number="formatNumber"
            :format-date="formatDate"
            :format-finding-title="formatFindingTitle"
            :format-category="formatCategory"
            :severity-class="severityClass"
            :cow-reason="cowReason"
            :format-confidence="formatConfidence"
            :cow-summary-for="cowSummaryFor"
            :cow-summary-loading="cowSummaryLoading"
            :has-chart-data="hasChartData"
            :chart-bar-width="chartBarWidth"
            @load-farm-briefing="loadFarmBriefing"
            @run-analysis-for-existing-data="runAnalysisForExistingData"
            @navigate-to="navigateTo"
            @open-cow-detail="openCowDetail"
            @load-cow-summary="loadCowSummary"
          />

          <CowsView
            v-if="isView('cows')"
            v-model:cow-search="cowSearch"
            v-model:cow-filter="cowFilter"
            v-model:cow-sort="cowSort"
            :t="t"
            :active-farm-name="activeFarmName"
            :cow-snapshots="cowSnapshots"
            :visible-cow-snapshots="visibleCowSnapshots"
            :top-performers="topPerformers"
            :worst-performers="worstPerformers"
            :selected-cow-id="selectedCowId"
            :selected-cow-analysis="selectedCowAnalysis"
            :latest-metric="latestMetric"
            :recent-cow-metrics="recentCowMetrics"
            :detail-findings="detailFindings"
            :selected-cow-tasks="selectedCowTasks"
            :selected-cow-decisions="selectedCowDecisions"
            :loading-cow-detail="loadingCowDetail"
            :format-date="formatDate"
            :format-number="formatNumber"
            :severity-class="severityClass"
            :snapshot-status="snapshotStatus"
            :trend-direction="trendDirection"
            :current-from-previous="currentFromPrevious"
            :cow-summary-for="cowSummaryFor"
            :cow-summary-loading="cowSummaryLoading"
            :format-finding-title="formatFindingTitle"
            :format-pattern="formatPattern"
            :format-category="formatCategory"
            :detail-metric-cards="detailMetricCards"
            :format-evidence-key="formatEvidenceKey"
            @open-cow-detail="openCowDetail"
            @load-cow-summary="loadCowSummary"
            @navigate-to="navigateTo"
          />

          <ImportsView
            v-if="isView('imports')"
            :t="t"
            :active-farm-name="activeFarmName"
            :import-file-count="importFileCount"
            :latest-import="latestImport"
            :import-summary-metrics="importSummaryMetrics"
            :selected-import-files="selectedImportFiles"
            :importing="importing"
            :selected-farm="selectedFarm"
            :show-import-details="showImportDetails"
            @import-files-change="onImportFilesChange"
            @import-csv-files="importCsvFiles"
          />

          <SettingsView
            v-if="isView('settings')"
            v-model:farm-name="farmName"
            :t="t"
            :active-farm-name="activeFarmName"
            :selected-farm="selectedFarm"
            :farms="farms"
            :members="members"
            :farm-settings="farmSettings"
            :rule-settings="ruleSettings"
            :margin-preview="marginPreview"
            :margin-preview-form="marginPreviewForm"
            :farm-analysis="farmAnalysis"
            :loading="loading"
            :format-date="formatDate"
            @create-farm-account="createFarmAccount"
            @select-farm="selectFarm"
            @save-farm-settings="saveFarmSettings"
            @save-rule-settings="saveRuleSettings"
            @update-ration-group-cost="updateRationGroupCost"
            @preview-margin="previewMargin"
          />

          <MembersView
            v-if="isView('members')"
            v-model:worker-user-id="workerUserId"
            v-model:worker-email="workerEmail"
            :t="t"
            :selected-farm="selectedFarm"
            :members="members"
            :loading="loading"
            @add-worker-member="addWorkerMember"
          />

          <TasksView
            v-if="isView('tasks')"
            v-model:task-list-filter="taskListFilter"
            :t="t"
            :active-farm-name="activeFarmName"
            :selected-farm="selectedFarm"
            :selected-cow-id="selectedCowId"
            :selected-cow-analysis="selectedCowAnalysis"
            :latest-metric="latestMetric"
            :detail-findings="detailFindings"
            :farm-analysis="farmAnalysis"
            :visible-tasks="visibleTasks"
            :current-tasks="currentTasks"
            :history-tasks="historyTasks"
            :tasks="tasks"
            :total-open-task-count="totalOpenTaskCount"
            :older-open-task-count="olderOpenTaskCount"
            :open-task-count="openTaskCount"
            :loading-cow-detail="loadingCowDetail"
            :task-action-loading="taskActionLoading"
            :task-explanation-loading-id="taskExplanationLoadingId"
            :task-explanations="taskExplanations"
            :format-date="formatDate"
            :format-number="formatNumber"
            :format-pattern="formatPattern"
            :format-finding-title="formatFindingTitle"
            :format-category="formatCategory"
            :severity-class="severityClass"
            @open-cow-detail="openCowDetail"
            @load-task-explanation="loadTaskExplanation"
            @mark-task="markTask"
          />
        </template>
      </main>
    </div>
  </div>
</template>
