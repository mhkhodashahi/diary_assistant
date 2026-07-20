<script setup lang="ts">
import type { Farm, FarmMember } from '../lib/api'

defineProps<{
  t: Record<string, string>
  selectedFarm: Farm | null
  members: FarmMember[]
  workerUserId: string
  workerEmail: string
  loading: boolean
}>()

defineEmits<{
  'update:workerUserId': [value: string]
  'update:workerEmail': [value: string]
  addWorkerMember: []
}>()
</script>

<template>
  <section class="workspace-grid">
    <article class="panel" id="members">
      <div class="panel-header">
        <div>
          <span class="section-eyebrow">{{ t.access }}</span>
          <h2>{{ t.members }}</h2>
          <p>{{ t.membersPanelText }}</p>
        </div>
      </div>

      <form v-if="selectedFarm?.current_user_role === 'owner'" class="member-form" @submit.prevent="$emit('addWorkerMember')">
        <input :value="workerUserId" :placeholder="t.workerUserId" @input="$emit('update:workerUserId', ($event.target as HTMLInputElement).value)" />
        <input :value="workerEmail" :placeholder="t.workerEmail" @input="$emit('update:workerEmail', ($event.target as HTMLInputElement).value)" />
        <button class="primary-button" :disabled="loading || !workerUserId.trim()">{{ t.addWorker }}</button>
      </form>

      <div class="member-list">
        <div v-for="member in members" :key="member.id" class="member-row">
          <div>
            <span>{{ member.email || member.supabase_user_id }}</span>
            <small>{{ member.supabase_user_id }}</small>
          </div>
          <span class="mini-chip">{{ member.role }} - {{ member.language }}</span>
        </div>
      </div>
    </article>
  </section>
</template>
