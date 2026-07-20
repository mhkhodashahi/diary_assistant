import { ref, type Ref } from 'vue'

import {
  explainTask,
  getFarmBriefing,
  getLatestFarmBriefing,
  summarizeCow,
  type AppSession,
  type AssistantTask,
  type CowSummary,
  type Farm,
  type FarmBriefing
} from '../lib/api'
import type { Language } from '../lib/i18n'

type AssistantExplanationOptions = {
  session: Ref<AppSession | null>
  selectedFarm: Ref<Farm | null>
  language: Ref<Language>
  error: Ref<string | null>
}

export function useAssistantExplanations({ session, selectedFarm, language, error }: AssistantExplanationOptions) {
  const farmBriefing = ref<FarmBriefing | null>(null)
  const taskExplanations = ref<Record<string, string>>({})
  const cowSummaries = ref<Record<string, CowSummary>>({})
  const briefingLoading = ref(false)
  const taskExplanationLoadingId = ref<string | null>(null)
  const cowSummaryLoadingIds = ref<Set<string>>(new Set())

  function reset() {
    farmBriefing.value = null
    taskExplanations.value = {}
    cowSummaries.value = {}
    briefingLoading.value = false
    taskExplanationLoadingId.value = null
    cowSummaryLoadingIds.value = new Set()
  }

  function hydrateTaskExplanations(tasks: AssistantTask[]) {
    taskExplanations.value = Object.fromEntries(
      tasks
        .filter((task) => task.expanded_explanation)
        .map((task) => [task.id, task.expanded_explanation as string])
    )
  }

  async function loadFarmBriefing() {
    if (!session.value || !selectedFarm.value) return
    briefingLoading.value = true
    error.value = null
    try {
      farmBriefing.value = await getFarmBriefing(session.value, selectedFarm.value.id, language.value)
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : 'Unexpected error'
    } finally {
      briefingLoading.value = false
    }
  }

  async function refreshStoredBriefing() {
    if (!session.value || !selectedFarm.value) {
      farmBriefing.value = null
      return
    }
    try {
      farmBriefing.value = await getLatestFarmBriefing(session.value, selectedFarm.value.id, language.value)
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : 'Unexpected error'
    }
  }

  async function loadTaskExplanation(taskId: string) {
    if (!session.value || !selectedFarm.value) return
    taskExplanationLoadingId.value = taskId
    error.value = null
    try {
      const response = await explainTask(session.value, selectedFarm.value.id, taskId, language.value)
      taskExplanations.value = {
        ...taskExplanations.value,
        [taskId]: response.text
      }
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : 'Unexpected error'
    } finally {
      taskExplanationLoadingId.value = null
    }
  }

  async function loadCowSummary(cowId: string) {
    if (!session.value || !selectedFarm.value) return
    const key = `${cowId}:${language.value}`
    if (cowSummaryLoadingIds.value.has(key)) return
    cowSummaryLoadingIds.value = new Set(cowSummaryLoadingIds.value).add(key)
    try {
      const response = await summarizeCow(session.value, selectedFarm.value.id, cowId, language.value)
      cowSummaries.value = {
        ...cowSummaries.value,
        [key]: response
      }
    } catch {
      // Explanations are optional; deterministic cow evidence remains available.
    } finally {
      const next = new Set(cowSummaryLoadingIds.value)
      next.delete(key)
      cowSummaryLoadingIds.value = next
    }
  }

  function cowSummaryFor(cowId: string) {
    return cowSummaries.value[`${cowId}:${language.value}`]?.text || ''
  }

  function cowSummaryLoading(cowId: string) {
    return cowSummaryLoadingIds.value.has(`${cowId}:${language.value}`)
  }

  return {
    farmBriefing,
    taskExplanations,
    cowSummaries,
    briefingLoading,
    taskExplanationLoadingId,
    cowSummaryLoadingIds,
    cowSummaryFor,
    cowSummaryLoading,
    hydrateTaskExplanations,
    loadCowSummary,
    loadFarmBriefing,
    loadTaskExplanation,
    refreshStoredBriefing,
    resetAssistantExplanations: reset
  }
}
