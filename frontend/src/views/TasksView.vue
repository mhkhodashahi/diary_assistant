<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AnalysisFinding, AssistantTask, CowAnalysis, Farm, FarmAnalysis, TaskDecisionReason } from '../lib/api'

const props = defineProps<{
  t: Record<string, string>
  activeFarmName: string
  selectedFarm: Farm | null
  selectedCowId: string | null
  selectedCowAnalysis: CowAnalysis | null
  latestMetric: CowAnalysis['metrics'][number] | null
  detailFindings: AnalysisFinding[]
  farmAnalysis: FarmAnalysis | null
  visibleTasks: AssistantTask[]
  currentTasks: AssistantTask[]
  historyTasks: AssistantTask[]
  tasks: AssistantTask[]
  taskListFilter: 'current' | 'history' | 'all'
  totalOpenTaskCount: number
  olderOpenTaskCount: number
  openTaskCount: number
  loadingCowDetail: boolean
  taskActionLoading: { taskId: string; action: 'complete' | 'dismiss' } | null
  taskExplanationLoadingId: string | null
  taskExplanations: Record<string, string>
  formatDate: (value: string | null | undefined) => string
  formatNumber: (value: number | null | undefined, digits?: number) => string
  formatPattern: (pattern: AnalysisFinding['pattern']) => string
  formatFindingTitle: (ruleId: AnalysisFinding['rule_id']) => string
  formatCategory: (category: AnalysisFinding['category']) => string
  severityClass: (severity: 'monitor' | 'review' | 'urgent') => string
}>()

const emit = defineEmits<{
  'update:taskListFilter': [value: 'current' | 'history' | 'all']
  openCowDetail: [cowId: string]
  loadTaskExplanation: [taskId: string]
  markTask: [taskId: string, action: 'complete' | 'dismiss', decisionReason?: TaskDecisionReason]
}>()

const selectedTaskId = ref<string | null>(null)
const selectedDecisionReason = ref<TaskDecisionReason | null>(null)
const expandedCowTaskGroups = ref<string[]>([])
const decisionReasons: TaskDecisionReason[] = ['monitoring', 'treated_it', 'resolved_on_own', 'data_issue', 'not_relevant', 'other']

type TaskListItem =
  | { type: 'task'; key: string; task: AssistantTask }
  | { type: 'cow-group'; key: string; cowId: string; tasks: AssistantTask[] }

const selectedTask = computed(() => {
  const taskPool = props.visibleTasks.length > 0 ? props.visibleTasks : props.tasks
  return taskPool.find((task) => task.id === selectedTaskId.value) || taskPool[0] || null
})

const completedThisWeekCount = computed(() => {
  const now = Date.now()
  const weekMs = 7 * 24 * 60 * 60 * 1000
  return props.tasks.filter((task) => {
    if (task.status !== 'completed') return false
    const updated = Date.parse(task.updated_at)
    return Number.isFinite(updated) && now - updated <= weekMs
  }).length
})

const dueTodayCount = computed(() =>
  props.currentTasks.filter((task) => task.priority === 'urgent' || task.task_type === 'urgent_action').length
)

const estimatedValueRecovered = computed(() =>
  props.tasks
    .filter((task) => task.status === 'completed')
    .reduce((total, task) => total + taskEconomicValue(task), 0)
)

const selectedTaskReasons = computed(() => (selectedTask.value ? reasonList(selectedTask.value) : []))

const groupedVisibleTasks = computed<TaskListItem[]>(() => {
  const cowTaskCounts = new Map<string, number>()
  for (const task of props.visibleTasks) {
    if (!task.cow_id) continue
    cowTaskCounts.set(task.cow_id, (cowTaskCounts.get(task.cow_id) || 0) + 1)
  }

  const groupedCowIds = new Set<string>()
  const taskListItems: TaskListItem[] = []

  for (const task of props.visibleTasks) {
    if (!task.cow_id || (cowTaskCounts.get(task.cow_id) || 0) < 2) {
      taskListItems.push({ type: 'task', key: task.id, task })
      continue
    }
    if (groupedCowIds.has(task.cow_id)) continue
    groupedCowIds.add(task.cow_id)
    taskListItems.push({
      type: 'cow-group',
      key: `cow-${task.cow_id}`,
      cowId: task.cow_id,
      tasks: props.visibleTasks
        .filter((visibleTask) => visibleTask.cow_id === task.cow_id)
        .sort(compareTaskImportance)
    })
  }

  return taskListItems
})

watch(
  () => props.visibleTasks.map((task) => task.id).join('|'),
  () => {
    if (!selectedTask.value) {
      selectedTaskId.value = props.visibleTasks[0]?.id || null
      return
    }
    if (props.visibleTasks.length > 0 && !props.visibleTasks.some((task) => task.id === selectedTask.value?.id)) {
      selectedTaskId.value = props.visibleTasks[0].id
    }
  },
  { immediate: true }
)

function setFilter(value: 'current' | 'history' | 'all') {
  emit('update:taskListFilter', value)
}

function selectTask(task: AssistantTask) {
  selectedTaskId.value = task.id
}

function compareTaskImportance(firstTask: AssistantTask, secondTask: AssistantTask) {
  const firstStatusScore = firstTask.status === 'open' ? 1 : 0
  const secondStatusScore = secondTask.status === 'open' ? 1 : 0
  if (firstStatusScore !== secondStatusScore) return secondStatusScore - firstStatusScore

  const firstUrgencyScore = firstTask.priority === 'urgent' || firstTask.task_type === 'urgent_action' ? 1 : 0
  const secondUrgencyScore = secondTask.priority === 'urgent' || secondTask.task_type === 'urgent_action' ? 1 : 0
  if (firstUrgencyScore !== secondUrgencyScore) return secondUrgencyScore - firstUrgencyScore

  if (firstTask.priority_score !== secondTask.priority_score) {
    return secondTask.priority_score - firstTask.priority_score
  }

  return Date.parse(secondTask.created_at) - Date.parse(firstTask.created_at)
}

function isCowTaskGroupExpanded(cowId: string) {
  return expandedCowTaskGroups.value.includes(cowId)
}

function visibleCowGroupTasks(cowId: string, tasks: AssistantTask[]) {
  return isCowTaskGroupExpanded(cowId) ? tasks : tasks.slice(0, 1)
}

function hiddenCowTaskCount(cowId: string, tasks: AssistantTask[]) {
  return isCowTaskGroupExpanded(cowId) ? 0 : Math.max(0, tasks.length - 1)
}

function toggleCowTaskGroup(cowId: string) {
  expandedCowTaskGroups.value = isCowTaskGroupExpanded(cowId)
    ? expandedCowTaskGroups.value.filter((expandedCowId) => expandedCowId !== cowId)
    : [...expandedCowTaskGroups.value, cowId]
}

function priorityTone(task: AssistantTask) {
  if (task.priority === 'urgent' || task.priority_score >= 85) return 'critical'
  if (task.task_type === 'data_warning') return 'info'
  if (task.priority === 'review' || task.priority_score >= 65) return 'warning'
  return 'success'
}

function taskScopeLabel(task: AssistantTask) {
  if (task.cow_id) return `${props.t.cowId} #${task.cow_id}`
  if (task.scope === 'data') return props.t.dataQualityTask
  return props.activeFarmName
}

function taskTitle(task: AssistantTask) {
  const ruleId = findingRuleId(task)
  return ruleId ? props.formatFindingTitle(ruleId) : task.title
}

function findingRuleId(task: AssistantTask) {
  const ruleId = task.evidence_json?.rule_id
  return typeof ruleId === 'string' ? (ruleId as AnalysisFinding['rule_id']) : null
}

function findingCategory(task: AssistantTask) {
  const category = task.evidence_json?.category
  return typeof category === 'string' ? (category as AnalysisFinding['category']) : null
}

function findingPattern(task: AssistantTask) {
  const pattern = task.evidence_json?.pattern
  return typeof pattern === 'string' ? (pattern as AnalysisFinding['pattern']) : null
}

function taskSummary(task: AssistantTask) {
  return task.recommended_action || formattedEvidence(task) || task.reason || task.title
}

function formattedEvidence(task: AssistantTask) {
  const category = findingCategory(task)
  const pattern = findingPattern(task)
  if (!category && !pattern) return null
  const parts = []
  if (category) parts.push(props.formatCategory(category))
  if (pattern) parts.push(props.formatPattern(pattern))
  return parts.join(' - ')
}

function taskScopeSummary(task: AssistantTask) {
  const scopeLabels = {
    farm: props.activeFarmName,
    cow: props.t.cowDetail,
    data: props.t.dataQualityTask
  } as const
  const typeLabels = {
    urgent_action: props.t.urgentAction,
    review: props.t.review,
    monitor: props.t.monitor,
    data_warning: props.t.dataQualityTask
  } as const
  return `${scopeLabels[task.scope]} - ${typeLabels[task.task_type]}`
}

function statusLabel(task: AssistantTask) {
  if (task.status === 'completed') return props.t.completed
  if (task.status === 'dismissed') return props.t.dismissed
  return props.t.open
}

function dueLabel(task: AssistantTask) {
  if (task.status !== 'open') return statusLabel(task)
  if (task.priority === 'urgent' || task.task_type === 'urgent_action') return props.t.dueToday
  if (task.priority === 'review') return props.t.dueSoon
  return props.t.monitorNextTest
}

function taskEconomicValue(task: AssistantTask) {
  const evidence = task.evidence_json || {}
  const values = [
    evidence.recoverable_loss_eur_per_day,
    evidence.revenue_loss_eur_per_day,
    evidence.estimated_recoverable_loss_eur,
    evidence.economic_impact_estimate,
    evidence.estimated_daily_loss_eur,
    evidence.margin_gap_eur
  ]
  const firstNumber = values.find((value) => typeof value === 'number')
  return typeof firstNumber === 'number' ? Math.max(0, firstNumber) : 0
}

function formatEuro(value: number | null | undefined, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return '--'
  return `€${props.formatNumber(value, digits)}`
}

function taskMetric(task: AssistantTask, key: string) {
  const value = task.evidence_json?.[key]
  return typeof value === 'number' ? value : null
}

function reasonList(task: AssistantTask) {
  const categoryPattern = formattedEvidence(task)
  const reasons = [
    categoryPattern,
    task.recommended_action,
    evidenceLine(task, 'milk_gap_kg', props.t.milkGap, 'kg', 1),
    evidenceLine(task, 'revenue_loss_eur_per_day', props.t.revenueLoss, 'eur', 1),
    evidenceLine(task, 'estimated_daily_margin', props.t.estimatedDailyMargin, 'eur', 1),
    evidenceLine(task, 'scc', props.t.sccRiskTitleShort, '', 0),
    evidenceLine(task, 'protein_pct', props.t.lowProteinTitle, '%', 1)
  ].filter(Boolean)

  return Array.from(new Set(reasons)).slice(0, 5) as string[]
}

function evidenceLine(task: AssistantTask, key: string, label: string, unit: string, digits: number) {
  const value = taskMetric(task, key)
  if (value === null) return null
  if (unit === 'eur') return `${label}: ${formatEuro(value, digits)}/day`
  return `${label}: ${props.formatNumber(value, digits)}${unit ? ` ${unit}` : ''}`
}

function onTaskAction(task: AssistantTask, action: 'complete' | 'dismiss') {
  emit('markTask', task.id, action, selectedDecisionReason.value || undefined)
}

function decisionReasonLabel(reason: TaskDecisionReason) {
  const labels: Record<TaskDecisionReason, string> = {
    resolved_on_own: props.t.decisionResolvedOnOwn,
    treated_it: props.t.decisionTreatedIt,
    monitoring: props.t.decisionMonitoring,
    data_issue: props.t.decisionDataIssue,
    not_relevant: props.t.decisionNotRelevant,
    other: props.t.decisionOther
  }
  return labels[reason] || reason
}

function isTaskActionLoading(task: AssistantTask, action: 'complete' | 'dismiss') {
  return props.taskActionLoading?.taskId === task.id && props.taskActionLoading?.action === action
}

function isTaskBusy(task: AssistantTask) {
  return props.taskActionLoading?.taskId === task.id
}
</script>

<template>
  <section class="task-design-page">
    <header class="task-design-hero">
      <div>
        <span class="task-design-eyebrow">{{ t.taskQueue }}</span>
        <h2>{{ t.reviewAndAssign }}</h2>
        <p>{{ t.tasksPanelText }}</p>
      </div>
      <div class="task-design-hero-actions">
        <button class="task-ghost-button" type="button" @click="setFilter('all')">{{ t.allTasks }}</button>
        <button class="task-green-button" type="button" @click="setFilter('current')">{{ t.openTasks }}</button>
      </div>
    </header>

    <div class="task-stat-strip" aria-label="Task summary">
      <div class="task-stat-card">
        <span class="task-stat-icon critical" aria-hidden="true"></span>
        <div>
          <strong>{{ openTaskCount }}</strong>
          <span>{{ t.openTasks }}</span>
        </div>
      </div>
      <div class="task-stat-card">
        <span class="task-stat-icon warning" aria-hidden="true"></span>
        <div>
          <strong>{{ dueTodayCount }}</strong>
          <span>{{ t.dueToday }}</span>
        </div>
      </div>
      <div class="task-stat-card">
        <span class="task-stat-icon success" aria-hidden="true"></span>
        <div>
          <strong>{{ completedThisWeekCount }}</strong>
          <span>{{ t.doneThisWeek }}</span>
        </div>
      </div>
      <div class="task-stat-card">
        <span class="task-stat-icon gold" aria-hidden="true"></span>
        <div>
          <strong>{{ formatEuro(estimatedValueRecovered, 0) }}</strong>
          <span>{{ t.valueRecovered }}</span>
        </div>
      </div>
    </div>

    <div class="task-design-shell">
      <main class="task-design-list">
        <nav class="task-tabs" aria-label="Task filters">
          <button type="button" :class="{ active: taskListFilter === 'current' }" @click="setFilter('current')">
            {{ t.openTasks }} <span>{{ currentTasks.length }}</span>
          </button>
          <button type="button" :class="{ active: taskListFilter === 'history' }" @click="setFilter('history')">
            {{ t.completed }} <span>{{ historyTasks.length }}</span>
          </button>
          <button type="button" :class="{ active: taskListFilter === 'all' }" @click="setFilter('all')">
            {{ t.allTasks }} <span>{{ tasks.length }}</span>
          </button>
        </nav>

        <div v-if="taskListFilter === 'current' && olderOpenTaskCount > 0" class="task-old-notice">
          <span aria-hidden="true">!</span>
          <p>{{ olderOpenTaskCount }} {{ t.olderOpenTasksReview }}</p>
        </div>

        <p v-if="visibleTasks.length === 0" class="task-empty-state">
          {{
            taskListFilter === 'current' && totalOpenTaskCount > 0
              ? t.noCurrentTasks
              : taskListFilter === 'history'
                ? t.noTaskHistoryGeneral
                : t.noAnalysisYet
          }}
        </p>

        <div v-else class="task-design-card-list">
          <template v-for="item in groupedVisibleTasks" :key="item.key">
            <article
              v-if="item.type === 'task'"
              class="task-design-card"
              :class="{ selected: selectedTask?.id === item.task.id }"
              @click="selectTask(item.task)"
            >
              <div class="task-priority-box" :class="priorityTone(item.task)">
                <span>PRIO</span>
                <strong>{{ formatNumber(item.task.priority_score, 0) }}</strong>
              </div>
              <div class="task-card-main">
                <div class="task-card-title-row">
                  <h3>{{ taskTitle(item.task) }}</h3>
                  <span>{{ taskScopeLabel(item.task) }}</span>
                </div>
                <p>{{ taskSummary(item.task) }}</p>
                <div class="task-card-footer">
                  <span class="task-due" :class="priorityTone(item.task)">{{ dueLabel(item.task) }}</span>
                  <span class="task-dot">-</span>
                  <span>{{ statusLabel(item.task) }}</span>
                  <div class="task-card-actions" @click.stop>
                    <button
                      v-if="item.task.status === 'open'"
                      type="button"
                      class="task-mini-action primary"
                      :disabled="isTaskBusy(item.task)"
                      @click="onTaskAction(item.task, 'complete')"
                    >
                      {{ isTaskActionLoading(item.task, 'complete') ? t.completing : t.complete }}
                    </button>
                    <button
                      v-if="item.task.status === 'open'"
                      type="button"
                      class="task-mini-action"
                      :disabled="isTaskBusy(item.task)"
                      @click="onTaskAction(item.task, 'dismiss')"
                    >
                      {{ isTaskActionLoading(item.task, 'dismiss') ? t.dismissing : t.dismiss }}
                    </button>
                  </div>
                </div>
              </div>
            </article>

            <section v-else class="task-cow-group">
              <header class="task-cow-group-header">
                <strong>{{ t.cowId }} #{{ item.cowId }}</strong>
                <span>{{ item.tasks.length }} {{ t.tasks }}</span>
              </header>
              <article
                v-for="task in visibleCowGroupTasks(item.cowId, item.tasks)"
                :key="task.id"
                class="task-design-card"
                :class="{ selected: selectedTask?.id === task.id }"
                @click="selectTask(task)"
              >
                <div class="task-priority-box" :class="priorityTone(task)">
                  <span>PRIO</span>
                  <strong>{{ formatNumber(task.priority_score, 0) }}</strong>
                </div>
                <div class="task-card-main">
                  <div class="task-card-title-row">
                    <h3>{{ taskTitle(task) }}</h3>
                    <span>{{ taskScopeLabel(task) }}</span>
                  </div>
                  <p>{{ taskSummary(task) }}</p>
                  <div class="task-card-footer">
                    <span class="task-due" :class="priorityTone(task)">{{ dueLabel(task) }}</span>
                    <span class="task-dot">-</span>
                    <span>{{ statusLabel(task) }}</span>
                    <div class="task-card-actions" @click.stop>
                      <button
                        v-if="task.status === 'open'"
                        type="button"
                        class="task-mini-action primary"
                        :disabled="isTaskBusy(task)"
                        @click="onTaskAction(task, 'complete')"
                      >
                        {{ isTaskActionLoading(task, 'complete') ? t.completing : t.complete }}
                      </button>
                      <button
                        v-if="task.status === 'open'"
                        type="button"
                        class="task-mini-action"
                        :disabled="isTaskBusy(task)"
                        @click="onTaskAction(task, 'dismiss')"
                      >
                        {{ isTaskActionLoading(task, 'dismiss') ? t.dismissing : t.dismiss }}
                      </button>
                    </div>
                  </div>
                </div>
              </article>
              <button
                v-if="item.tasks.length > 1"
                type="button"
                class="task-show-more-button"
                @click="toggleCowTaskGroup(item.cowId)"
              >
                {{
                  isCowTaskGroupExpanded(item.cowId)
                    ? t.showFewerTasks
                    : `${t.showMoreTasks} (${hiddenCowTaskCount(item.cowId, item.tasks)})`
                }}
              </button>
            </section>
          </template>
        </div>
      </main>

      <aside class="task-detail-pane">
        <template v-if="selectedTask">
          <div class="task-detail-topline">
            <span>{{ t.taskDetail }}</span>
            <strong :class="priorityTone(selectedTask)">
              {{ statusLabel(selectedTask) }} - PRIO {{ formatNumber(selectedTask.priority_score, 0) }}
            </strong>
          </div>

          <h2>{{ taskTitle(selectedTask) }}</h2>
          <p class="task-detail-date">
            {{ t.autoCreated }} {{ formatDate(selectedTask.created_at) }} - {{ dueLabel(selectedTask) }}
          </p>

          <div v-if="selectedTask.cow_id" class="task-linked-cow">
            <div class="task-linked-cow-icon" aria-hidden="true">#</div>
            <div>
              <strong>{{ t.cowId }} #{{ selectedTask.cow_id }}</strong>
              <span>
                {{ formatDate(selectedTask.created_for_date) }} -
                {{ formatEuro(taskMetric(selectedTask, 'estimated_daily_margin'), 1) }}/day -
                {{ t.milkGap }} {{ formatNumber(taskMetric(selectedTask, 'milk_gap_kg'), 1) }} kg
              </span>
            </div>
            <button type="button" class="task-ghost-button compact" @click="$emit('openCowDetail', selectedTask.cow_id)">
              {{ t.viewCow }}
            </button>
          </div>
          <div v-else class="task-linked-cow">
            <div class="task-linked-cow-icon farm" aria-hidden="true"></div>
            <div>
              <strong>{{ activeFarmName }}</strong>
              <span>{{ taskScopeSummary(selectedTask) }}</span>
            </div>
          </div>

          <section class="task-detail-section">
            <h3>{{ t.whyThisTask }}</h3>
            <div class="task-reason-list">
              <div v-for="reason in selectedTaskReasons" :key="reason" class="task-reason-item">
                <span :class="priorityTone(selectedTask)" aria-hidden="true"></span>
                <p>{{ reason }}</p>
              </div>
            </div>
          </section>

          <section class="task-ai-box">
            <div class="task-ai-heading">
              <span aria-hidden="true"></span>
              <strong>{{ t.aiExplanation }}</strong>
            </div>
            <p v-if="taskExplanations[selectedTask.id]">{{ taskExplanations[selectedTask.id] }}</p>
            <p v-else>{{ t.taskExplanationPrompt }}</p>
            <button type="button" class="task-ai-button" @click="$emit('loadTaskExplanation', selectedTask.id)">
              {{ taskExplanationLoadingId === selectedTask.id ? t.explaining : t.generateTaskExplanation }}
            </button>
            <small>{{ t.aiRulesNotice }}</small>
          </section>

          <section v-if="selectedTask.status === 'open'" class="task-detail-section">
            <h3>{{ t.decisionReason }}</h3>
            <div class="task-decision-reasons">
              <button
                v-for="reason in decisionReasons"
                :key="reason"
                type="button"
                class="task-decision-reason"
                :class="{ selected: selectedDecisionReason === reason }"
                @click="selectedDecisionReason = reason"
              >
                {{ decisionReasonLabel(reason) }}
              </button>
            </div>
          </section>

          <div class="task-detail-actions">
            <button
              type="button"
              class="task-green-button full"
              :disabled="selectedTask.status !== 'open' || isTaskBusy(selectedTask)"
              @click="onTaskAction(selectedTask, 'complete')"
            >
              {{ isTaskActionLoading(selectedTask, 'complete') ? t.completing : t.markComplete }}
            </button>
            <button
              type="button"
              class="task-ghost-button"
              :disabled="selectedTask.status !== 'open' || isTaskBusy(selectedTask)"
              @click="onTaskAction(selectedTask, 'dismiss')"
            >
              {{ isTaskActionLoading(selectedTask, 'dismiss') ? t.dismissing : t.dismiss }}
            </button>
          </div>
        </template>

        <template v-else>
          <div class="task-detail-empty">
            <span>{{ t.taskDetail }}</span>
            <p>{{ t.noAnalysisYet }}</p>
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>
