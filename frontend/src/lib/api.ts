const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export type AppSession = {
  access_token: string
  refresh_token: string
  expires_in: number
  expires_at: number | null
  token_type: string
  user: {
    id: string
    email: string | null
  }
}

export type Farm = {
  id: string
  name: string
  created_at: string
  current_user_role: 'owner' | 'worker'
}

export type FarmMember = {
  id: string
  farm_id: string
  supabase_user_id: string
  email: string | null
  role: 'owner' | 'worker'
  language: 'en' | 'de'
  created_at: string
}

export type ImportBatch = {
  id: string
  farm_id: string
  created_by_user_id: string | null
  status: 'created' | 'processing' | 'completed' | 'failed'
  files_count: number
  observations_imported: number
  observations_updated: number
  skipped_rows: number
  warnings_count: number
  report_json: Record<string, unknown>
  created_at: string
  completed_at: string | null
}

export type ImportFile = {
  id: string
  farm_id: string
  import_batch_id: string
  source_filename: string
  detected_cow_id: string | null
  file_hash: string | null
  status: 'created' | 'imported' | 'failed' | 'skipped'
  observations_imported: number
  observations_updated: number
  skipped_rows: number
  warnings_count: number
  created_at: string
}

export type ImportWarning = {
  id: string
  farm_id: string
  import_batch_id: string | null
  import_file_id: string | null
  row_number: number | null
  warning_code: string
  message: string | null
  details_json: Record<string, unknown>
  created_at: string
}

export type CsvImportResponse = {
  batch: ImportBatch
  files: ImportFile[]
  warnings: ImportWarning[]
}

export type FarmSettings = {
  farm_id: string
  milk_price_per_kg: number
  default_feed_cost_eur: number
  default_medicine_cost_eur: number
  default_vet_cost_eur: number
  default_other_cost_eur: number
  currency: string
  ration_group_costs_json: Record<string, number>
  updated_by_user_id: string | null
  created_at: string
  updated_at: string
}

export type FarmRuleSettings = {
  farm_id: string
  high_scc_threshold: number
  very_high_scc_threshold: number
  severe_scc_threshold: number
  low_protein_threshold: number
  good_protein_threshold: number
  low_margin_threshold: number
  fat_protein_ratio_low_threshold: number | null
  fat_protein_ratio_high_threshold: number | null
  urea_low_threshold: number | null
  urea_high_threshold: number | null
  early_lactation_min_milk_kg: number
  mid_lactation_min_milk_kg: number
  late_lactation_min_milk_kg: number
  updated_by_user_id: string | null
  created_at: string
  updated_at: string
}

export type MarginPreview = {
  milk_kg: number
  milk_price_per_kg: number
  milk_revenue: number
  feed_cost_eur: number
  medicine_cost_eur: number
  vet_cost_eur: number
  other_cost_eur: number
  estimated_daily_margin: number
  ration_group: string | null
}

export type AnalysisFinding = {
  farm_id: string
  cow_id: string | null
  observation_id: string | null
  rule_id: 'scc_risk' | 'low_milk' | 'low_protein' | 'low_margin' | 'positive_margin_decline' | 'data_quality'
  message_code: string
  category: 'attention' | 'economic_risk' | 'milk_quality_risk' | 'declining_performance' | 'data_quality'
  severity: 'monitor' | 'review' | 'urgent'
  pattern: 'new' | 'repeated' | 'chronic' | 'worsening' | 'improving' | 'recovered' | 'fluctuating' | null
  risk_score: number | null
  actionability_score: number | null
  economic_impact_estimate: number | null
  evidence_json: Record<string, unknown>
  thresholds_json: Record<string, unknown>
  created_at: string
}

export type CowAttentionSummary = {
  cow_id: string
  observation_date: string
  days_in_milk: number | null
  lactation_stage: string | null
  severity: 'monitor' | 'review' | 'urgent'
  total_findings: number
  max_risk_score: number
  priority_score: number
  categories: Array<'attention' | 'economic_risk' | 'milk_quality_risk' | 'declining_performance' | 'data_quality'>
  patterns: Array<'new' | 'repeated' | 'chronic' | 'worsening' | 'improving' | 'recovered' | 'fluctuating'>
  actual_milk_kg: number | null
  expected_milk_kg: number | null
  milk_gap_kg: number | null
  milk_loss_kg: number | null
  milk_loss_pct: number | null
  estimated_revenue_loss: number | null
  revenue_loss_eur_per_day: number | null
  recoverable_loss_estimate: number | null
  estimated_daily_margin: number | null
  confidence_level: string
  confidence_note: string | null
  main_reason: AnalysisFinding['rule_id'] | null
  suggested_action: string | null
  findings: AnalysisFinding[]
}

export type CowPerformanceSummary = {
  cow_id: string
  observation_date: string
  days_in_milk: number | null
  lactation_stage: string | null
  severity: 'monitor' | 'review' | 'urgent'
  findings_count: number
  max_risk_score: number
  milk_kg: number | null
  expected_milk_kg: number | null
  milk_gap_kg: number | null
  milk_loss_kg: number | null
  milk_loss_pct: number | null
  estimated_revenue_loss: number | null
  revenue_loss_eur_per_day: number | null
  recoverable_loss_estimate: number | null
  somatic_cell_count: number | null
  protein_pct: number | null
  estimated_daily_margin: number | null
  confidence_level: string
  performance_score: number
}

export type FarmBottleneck = {
  rule_id: AnalysisFinding['rule_id']
  message_code: string
  category: AnalysisFinding['category']
  severity: AnalysisFinding['severity']
  affected_cows: number
  finding_count: number
  average_risk_score: number
  economic_impact_estimate: number | null
  evidence_json: Record<string, unknown>
}

export type FarmAnalysisSummary = {
  cows_analyzed: number
  latest_observation_date: string | null
  urgent_cows: number
  review_cows: number
  monitor_items: number
  total_estimated_daily_margin: number | null
  average_estimated_daily_margin: number | null
  recoverable_loss_estimate: number | null
  negative_margin_cows: number
  below_expected_milk_cows: number
  positive_margin_declining_cows: number
}

export type HerdMilkSeriesPoint = {
  observation_date: string
  actual_milk_kg: number
  expected_milk_kg: number
  milk_gap_kg: number
}

export type FarmAnalysis = {
  generated_at: string
  observations_analyzed: number
  summary: FarmAnalysisSummary | null
  cows_needing_attention: CowAttentionSummary[]
  cow_snapshots: CowPerformanceSummary[]
  herd_milk_series: HerdMilkSeriesPoint[]
  bottleneck: FarmBottleneck | null
  findings: AnalysisFinding[]
}

export type ObservationMetric = {
  cow_observation_id: string
  farm_id: string
  cow_id: string
  observation_date: string
  actual_milk_kg: number | null
  milk_kg_previous: number | null
  milk_kg_rolling_3: number | null
  milk_kg_rolling_5: number | null
  milk_kg_change_from_previous: number | null
  milk_kg_change_from_rolling_3: number | null
  scc_previous: number | null
  scc_rolling_3: number | null
  scc_rolling_5: number | null
  scc_change_from_previous: number | null
  scc_change_from_rolling_3: number | null
  protein_pct_previous: number | null
  protein_pct_rolling_3: number | null
  protein_pct_rolling_5: number | null
  protein_pct_change_from_previous: number | null
  fat_protein_ratio_rolling_3: number | null
  fat_protein_ratio_rolling_5: number | null
  urea_rolling_3: number | null
  urea_rolling_5: number | null
  estimated_daily_margin: number | null
  estimated_daily_margin_rolling_3: number | null
  estimated_daily_margin_rolling_5: number | null
  expected_milk_kg: number | null
  milk_gap_kg: number | null
  milk_loss_kg: number | null
  milk_loss_pct: number | null
  estimated_revenue_loss: number | null
  revenue_loss_eur_per_day: number | null
  recoverable_loss_estimate: number | null
  confidence_level: string
  confidence_note: string | null
  model_name: string | null
  model_version: string | null
  cow_baseline_milk_kg: number | null
  cow_baseline_scc: number | null
  cow_baseline_protein_pct: number | null
  herd_percentile_milk_similar_context: number | null
  herd_percentile_scc_similar_context: number | null
  herd_percentile_margin_similar_context: number | null
  created_at: string
  updated_at: string
}

export type WeeklyRoiSummary = {
  week_start: string
  week_end: string
  detected_recoverable_loss: number
  actions_completed: number
  cows_improved_after_action: number
  estimated_value_recovered: number
  unresolved_cows: number
  next_week_bottlenecks: FarmBottleneck[]
}

export type CowAnalysis = {
  generated_at: string
  cow_id: string
  latest_observation_date: string | null
  metrics: ObservationMetric[]
  findings: AnalysisFinding[]
}

export type AssistantTask = {
  id: string
  farm_id: string
  cow_id: string | null
  created_for_date: string
  scope: 'farm' | 'cow' | 'data'
  priority: 'monitor' | 'review' | 'urgent'
  status: 'open' | 'completed' | 'dismissed'
  title: string
  title_code: string | null
  generated_task_key: string | null
  recommended_action: string | null
  reason: string | null
  evidence: string | null
  farmer_decision: string | null
  source_finding_id: string | null
  task_type: 'monitor' | 'review' | 'data_warning' | 'urgent_action'
  priority_score: number
  evidence_json: Record<string, unknown>
  expanded_explanation: string | null
  created_at: string
  updated_at: string
}

export type TaskDecisionReason =
  | 'resolved_on_own'
  | 'treated_it'
  | 'monitoring'
  | 'data_issue'
  | 'not_relevant'
  | 'other'

export type TaskOutcomeStatus = 'unknown' | 'improved' | 'unchanged' | 'worsened' | 'resolved'

export type FarmBriefing = {
  language: 'en' | 'de'
  source: 'openai' | 'fallback'
  text: string
  status_label: 'good' | 'stable' | 'needs_attention' | 'high_workload_today' | 'data_incomplete'
  main_bottleneck: string | null
  next_action: string | null
  confidence_note: string
  evidence_points: string[]
  model: string | null
  generated_at: string
}

export type TaskExplanation = {
  task_id: string
  language: 'en' | 'de'
  source: 'openai' | 'fallback' | 'cached'
  text: string
  model: string | null
  generated_at: string
}

export type CowSummary = {
  farm_id: string
  cow_id: string
  language: 'en' | 'de'
  source: 'openai' | 'fallback' | 'cached'
  text: string
  evidence_hash: string
  model: string | null
  generated_at: string
}

async function request<T>(session: AppSession, path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (!headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${session.access_token}`)
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...options,
    headers
  })

  if (!response.ok) {
    const detail = await response.text()
    throw new Error(detail || `Request failed with ${response.status}`)
  }

  return response.json() as Promise<T>
}

async function authRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (!headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...options,
    headers
  })
  if (!response.ok) {
    const detail = await response.text()
    throw new Error(detail || `Request failed with ${response.status}`)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return response.json() as Promise<T>
}

export function signInWithBackend(email: string, password: string) {
  return authRequest<AppSession>('/api/auth/sign-in', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  })
}

export function signUpWithBackend(email: string, password: string) {
  return authRequest<AppSession>('/api/auth/sign-up', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  })
}

export function refreshBackendSession(refreshToken: string) {
  return authRequest<AppSession>('/api/auth/refresh', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken })
  })
}

export function signOutWithBackend(session: AppSession) {
  return request<void>(session, '/api/auth/sign-out', {
    method: 'POST',
    body: JSON.stringify({ access_token: session.access_token })
  })
}

export function listFarms(session: AppSession) {
  return request<Farm[]>(session, '/api/farms')
}

export function createFarm(session: AppSession, name: string) {
  return request<Farm>(session, '/api/farms', {
    method: 'POST',
    body: JSON.stringify({ name })
  })
}

export function listMembers(session: AppSession, farmId: string) {
  return request<FarmMember[]>(session, `/api/farms/${farmId}/members`)
}

export function addWorker(session: AppSession, farmId: string, supabaseUserId: string, email: string) {
  return request<FarmMember>(session, `/api/farms/${farmId}/members`, {
    method: 'POST',
    body: JSON.stringify({
      supabase_user_id: supabaseUserId,
      email,
      role: 'worker',
      language: 'en'
    })
  })
}

export function uploadCsvImports(session: AppSession, farmId: string, files: File[]) {
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }

  return request<CsvImportResponse>(session, `/api/farms/${farmId}/imports/csv`, {
    method: 'POST',
    body: formData
  })
}

export function getFarmSettings(session: AppSession, farmId: string) {
  return request<FarmSettings>(session, `/api/farms/${farmId}/settings`)
}

export function updateFarmSettings(session: AppSession, farmId: string, payload: Omit<FarmSettings, 'farm_id' | 'updated_by_user_id' | 'created_at' | 'updated_at'>) {
  return request<FarmSettings>(session, `/api/farms/${farmId}/settings`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function getFarmRuleSettings(session: AppSession, farmId: string) {
  return request<FarmRuleSettings>(session, `/api/farms/${farmId}/settings/rules`)
}

export function updateFarmRuleSettings(
  session: AppSession,
  farmId: string,
  payload: Omit<FarmRuleSettings, 'farm_id' | 'updated_by_user_id' | 'created_at' | 'updated_at'>
) {
  return request<FarmRuleSettings>(session, `/api/farms/${farmId}/settings/rules`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function getMarginPreview(
  session: AppSession,
  farmId: string,
  payload: {
    milk_kg: number
    ration_group?: string
    feed_cost_eur?: number
    medicine_cost_eur?: number
    vet_cost_eur?: number
    other_cost_eur?: number
  }
) {
  return request<MarginPreview>(session, `/api/farms/${farmId}/settings/margin-preview`, {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function getLatestFarmAnalysis(session: AppSession, farmId: string) {
  return request<FarmAnalysis>(session, `/api/farms/${farmId}/analysis/latest`)
}

export function runFarmAnalysis(session: AppSession, farmId: string) {
  return request<FarmAnalysis>(session, `/api/farms/${farmId}/analysis/run`, {
    method: 'POST'
  })
}

export function getCowAnalysis(session: AppSession, farmId: string, cowId: string) {
  return request<CowAnalysis>(session, `/api/farms/${farmId}/analysis/cows/${cowId}`)
}

export function getWeeklyRoiSummary(session: AppSession, farmId: string) {
  return request<WeeklyRoiSummary>(session, `/api/farms/${farmId}/analysis/weekly-roi`)
}

export function getFarmBriefing(session: AppSession, farmId: string, language: 'en' | 'de') {
  return request<FarmBriefing>(session, `/api/farms/${farmId}/assistant/briefing?language=${language}`, {
    method: 'POST'
  })
}

export function getLatestFarmBriefing(session: AppSession, farmId: string, language: 'en' | 'de') {
  return request<FarmBriefing | null>(session, `/api/farms/${farmId}/assistant/briefing/latest?language=${language}`)
}

export function listTasks(session: AppSession, farmId: string) {
  return request<AssistantTask[]>(session, `/api/farms/${farmId}/tasks`)
}

export function generateTasks(session: AppSession, farmId: string) {
  return request<AssistantTask[]>(session, `/api/farms/${farmId}/tasks/generate`, {
    method: 'POST'
  })
}

export function completeTask(
  session: AppSession,
  farmId: string,
  taskId: string,
  note?: string,
  decisionReason?: TaskDecisionReason,
  outcomeStatus?: TaskOutcomeStatus
) {
  return request<{ task: AssistantTask }>(session, `/api/farms/${farmId}/tasks/${taskId}/complete`, {
    method: 'POST',
    body: JSON.stringify({ note, decision_reason: decisionReason, outcome_status: outcomeStatus })
  })
}

export function dismissTask(
  session: AppSession,
  farmId: string,
  taskId: string,
  note?: string,
  decisionReason?: TaskDecisionReason,
  outcomeStatus?: TaskOutcomeStatus
) {
  return request<{ task: AssistantTask }>(session, `/api/farms/${farmId}/tasks/${taskId}/dismiss`, {
    method: 'POST',
    body: JSON.stringify({ note, decision_reason: decisionReason, outcome_status: outcomeStatus })
  })
}

export function explainTask(session: AppSession, farmId: string, taskId: string, language: 'en' | 'de') {
  return request<TaskExplanation>(session, `/api/farms/${farmId}/assistant/tasks/${taskId}/explanation?language=${language}`, {
    method: 'POST'
  })
}

export function summarizeCow(session: AppSession, farmId: string, cowId: string, language: 'en' | 'de') {
  return request<CowSummary>(session, `/api/farms/${farmId}/assistant/cows/${cowId}/summary?language=${language}`, {
    method: 'POST'
  })
}
