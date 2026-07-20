<script setup lang="ts">
import type { Farm, FarmAnalysis, FarmMember, FarmRuleSettings, FarmSettings, MarginPreview } from '../lib/api'

type MarginPreviewForm = {
  milk_kg: number
  ration_group: string
  feed_cost_eur: string | number
  medicine_cost_eur: string | number
  vet_cost_eur: string | number
  other_cost_eur: string | number
}

defineProps<{
  t: Record<string, string>
  activeFarmName: string
  selectedFarm: Farm | null
  farms: Farm[]
  members: FarmMember[]
  farmName: string
  farmSettings: FarmSettings | null
  ruleSettings: FarmRuleSettings | null
  marginPreview: MarginPreview | null
  marginPreviewForm: MarginPreviewForm
  farmAnalysis: FarmAnalysis | null
  loading: boolean
  formatDate: (value: string | null | undefined) => string
}>()

defineEmits<{
  'update:farmName': [value: string]
  createFarmAccount: []
  selectFarm: [farm: Farm]
  saveFarmSettings: []
  saveRuleSettings: []
  updateRationGroupCost: [group: string, value: string]
  previewMargin: []
}>()
</script>

<template>
  <section class="page-shell" id="settings">
    <article class="hero-card page-hero">
      <div>
        <div class="hero-top">
          <span class="tag success">{{ t.settings }}</span>
          <span class="mini-chip">{{ activeFarmName }}</span>
        </div>
        <h1>{{ t.rulesAndMargins }}</h1>
        <p>{{ t.settingsIntro }}</p>
      </div>
      <div class="status-strip">
        <span class="status-chip">{{ farmSettings?.currency || 'EUR' }}</span>
        <span class="status-chip">{{ farmSettings?.milk_price_per_kg || 0 }} / kg</span>
        <span class="status-chip">{{ selectedFarm?.current_user_role || t.noRoleYet }}</span>
      </div>
    </article>

    <section class="workspace-grid">
      <article class="panel farm-panel">
        <div class="panel-header">
          <div>
            <span class="section-eyebrow">{{ t.setup }}</span>
            <h2>{{ t.farms }}</h2>
            <p>{{ t.farmsPanelText }}</p>
          </div>
        </div>

        <form class="inline-form" @submit.prevent="$emit('createFarmAccount')">
          <input
            :value="farmName"
            :placeholder="t.farmName"
            @input="$emit('update:farmName', ($event.target as HTMLInputElement).value)"
          />
          <button class="primary-button" :disabled="loading || !farmName.trim()">{{ t.createFarm }}</button>
        </form>

        <p v-if="farms.length === 0" class="muted">{{ t.emptyFarms }}</p>
        <div v-else class="farm-list">
          <button
            v-for="farm in farms"
            :key="farm.id"
            type="button"
            :class="{ selected: selectedFarm?.id === farm.id }"
            @click="$emit('selectFarm', farm)"
          >
            <span class="farm-avatar">{{ farm.name.slice(0, 1).toUpperCase() }}</span>
            <span class="farm-name">{{ farm.name }}</span>
            <small>{{ farm.current_user_role }}</small>
          </button>
        </div>
      </article>

      <article class="panel">
        <div class="panel-header">
          <div>
            <span class="section-eyebrow">{{ t.access }}</span>
            <h2>{{ t.activeAccount }}</h2>
            <p>{{ t.settingsIntro }}</p>
          </div>
          <span class="tag review">{{ selectedFarm?.current_user_role || t.noRoleYet }}</span>
        </div>
        <div class="detail-side-grid">
          <div>
            <strong>{{ t.activeAccount }}</strong>
            <span>{{ activeFarmName }}</span>
          </div>
          <div>
            <strong>{{ t.members }}</strong>
            <span>{{ members.length }}</span>
          </div>
          <div>
            <strong>{{ t.updatedAt }}</strong>
            <span>{{ formatDate(farmAnalysis?.summary?.latest_observation_date) }}</span>
          </div>
        </div>
      </article>
    </section>

    <div class="workspace-grid settings-grid">
      <article class="panel">
        <div class="panel-header">
          <div>
            <span class="section-eyebrow">{{ t.economics }}</span>
            <h2>{{ t.settings }}</h2>
            <p>{{ t.settingsIntro }}</p>
          </div>
          <span class="tag review">{{ t.economics }}</span>
        </div>

        <form v-if="farmSettings" class="settings-form" @submit.prevent="$emit('saveFarmSettings')">
          <div class="settings-columns">
            <label>
              {{ t.milkPricePerKg }}
              <input v-model.number="farmSettings.milk_price_per_kg" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.currencyCode }}
              <input v-model="farmSettings.currency" maxlength="8" />
            </label>
            <label>
              {{ t.defaultFeedCost }}
              <input v-model.number="farmSettings.default_feed_cost_eur" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.defaultMedicineCost }}
              <input v-model.number="farmSettings.default_medicine_cost_eur" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.defaultVetCost }}
              <input v-model.number="farmSettings.default_vet_cost_eur" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.defaultOtherCost }}
              <input v-model.number="farmSettings.default_other_cost_eur" min="0" step="0.01" type="number" />
            </label>
          </div>

          <div class="subsection">
            <span class="section-eyebrow">{{ t.rationGroupCosts }}</span>
            <div class="settings-columns">
              <label>
                {{ t.highYield }}
                <input :value="farmSettings.ration_group_costs_json.high_yield" min="0" step="0.01" type="number" @input="$emit('updateRationGroupCost', 'high_yield', ($event.target as HTMLInputElement).value)" />
              </label>
              <label>
                {{ t.midLactation }}
                <input :value="farmSettings.ration_group_costs_json.mid_lactation" min="0" step="0.01" type="number" @input="$emit('updateRationGroupCost', 'mid_lactation', ($event.target as HTMLInputElement).value)" />
              </label>
              <label>
                {{ t.lateLactation }}
                <input :value="farmSettings.ration_group_costs_json.late_lactation" min="0" step="0.01" type="number" @input="$emit('updateRationGroupCost', 'late_lactation', ($event.target as HTMLInputElement).value)" />
              </label>
              <label>
                {{ t.dry }}
                <input :value="farmSettings.ration_group_costs_json.dry" min="0" step="0.01" type="number" @input="$emit('updateRationGroupCost', 'dry', ($event.target as HTMLInputElement).value)" />
              </label>
              <label>
                {{ t.sick }}
                <input :value="farmSettings.ration_group_costs_json.sick" min="0" step="0.01" type="number" @input="$emit('updateRationGroupCost', 'sick', ($event.target as HTMLInputElement).value)" />
              </label>
            </div>
          </div>

          <button class="primary-button" :disabled="loading || selectedFarm?.current_user_role !== 'owner'">{{ t.saveSettings }}</button>
          <p v-if="selectedFarm?.current_user_role !== 'owner'" class="muted">{{ t.settingsOwnerOnly }}</p>
        </form>
      </article>

      <article class="panel">
        <div class="panel-header">
          <div>
            <span class="section-eyebrow">{{ t.ruleThresholds }}</span>
            <h2>{{ t.ruleThresholds }}</h2>
            <p>{{ t.settingsIntro }}</p>
          </div>
          <span class="tag warning">{{ t.rulesFirst }}</span>
        </div>

        <form v-if="ruleSettings" class="settings-form" @submit.prevent="$emit('saveRuleSettings')">
          <div class="settings-columns">
            <label>
              {{ t.highSccThreshold }}
              <input v-model.number="ruleSettings.high_scc_threshold" min="0" step="1" type="number" />
            </label>
            <label>
              {{ t.veryHighSccThreshold }}
              <input v-model.number="ruleSettings.very_high_scc_threshold" min="0" step="1" type="number" />
            </label>
            <label>
              {{ t.severeSccThreshold }}
              <input v-model.number="ruleSettings.severe_scc_threshold" min="0" step="1" type="number" />
            </label>
            <label>
              {{ t.lowProteinThreshold }}
              <input v-model.number="ruleSettings.low_protein_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.goodProteinThreshold }}
              <input v-model.number="ruleSettings.good_protein_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.lowMargin }}
              <input v-model.number="ruleSettings.low_margin_threshold" step="0.01" type="number" />
            </label>
            <label>
              {{ t.fatProteinRatioLow }}
              <input v-model.number="ruleSettings.fat_protein_ratio_low_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.fatProteinRatioHigh }}
              <input v-model.number="ruleSettings.fat_protein_ratio_high_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.ureaLowThreshold }}
              <input v-model.number="ruleSettings.urea_low_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.ureaHighThreshold }}
              <input v-model.number="ruleSettings.urea_high_threshold" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.earlyLactationMilk }}
              <input v-model.number="ruleSettings.early_lactation_min_milk_kg" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.midLactationMilk }}
              <input v-model.number="ruleSettings.mid_lactation_min_milk_kg" min="0" step="0.01" type="number" />
            </label>
            <label>
              {{ t.lateLactationMilk }}
              <input v-model.number="ruleSettings.late_lactation_min_milk_kg" min="0" step="0.01" type="number" />
            </label>
          </div>

          <button class="primary-button" :disabled="loading || selectedFarm?.current_user_role !== 'owner'">{{ t.saveThresholds }}</button>
        </form>
      </article>
    </div>

    <article class="panel">
      <div class="panel-header">
        <div>
          <span class="section-eyebrow">{{ t.marginPreview }}</span>
          <h2>{{ t.previewMargin }}</h2>
          <p>{{ t.previewText }}</p>
        </div>
        <span class="tag success">{{ t.estimatedDailyMargin }}</span>
      </div>

      <form class="settings-form" @submit.prevent="$emit('previewMargin')">
        <div class="settings-columns">
          <label>
            {{ t.milkKg }}
            <input v-model.number="marginPreviewForm.milk_kg" min="0" step="0.1" type="number" />
          </label>
          <label>
            {{ t.imports }}
            <select v-model="marginPreviewForm.ration_group">
              <option value="high_yield">{{ t.highYield }}</option>
              <option value="mid_lactation">{{ t.midLactation }}</option>
              <option value="late_lactation">{{ t.lateLactation }}</option>
              <option value="dry">{{ t.dry }}</option>
              <option value="sick">{{ t.sick }}</option>
            </select>
          </label>
          <label>
            {{ t.feedCost }}
            <input v-model="marginPreviewForm.feed_cost_eur" min="0" step="0.01" type="number" />
          </label>
          <label>
            {{ t.medicineCost }}
            <input v-model="marginPreviewForm.medicine_cost_eur" min="0" step="0.01" type="number" />
          </label>
          <label>
            {{ t.vetCost }}
            <input v-model="marginPreviewForm.vet_cost_eur" min="0" step="0.01" type="number" />
          </label>
          <label>
            {{ t.otherCost }}
            <input v-model="marginPreviewForm.other_cost_eur" min="0" step="0.01" type="number" />
          </label>
        </div>
        <button class="primary-button" :disabled="loading">{{ t.previewMargin }}</button>
      </form>

      <div v-if="marginPreview" class="import-summary-grid">
        <article class="import-stat">
          <span class="metric-label">{{ t.milkRevenue }}</span>
          <strong>{{ marginPreview.milk_revenue }}</strong>
        </article>
        <article class="import-stat">
          <span class="metric-label">{{ t.feedCost }}</span>
          <strong>{{ marginPreview.feed_cost_eur }}</strong>
        </article>
        <article class="import-stat">
          <span class="metric-label">{{ t.estimatedDailyMargin }}</span>
          <strong>{{ marginPreview.estimated_daily_margin }}</strong>
        </article>
      </div>
    </article>
  </section>
</template>
