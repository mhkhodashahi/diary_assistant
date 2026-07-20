<script setup lang="ts">
import type { CsvImportResponse } from '../lib/api'

defineProps<{
  t: Record<string, string>
  activeFarmName: string
  importFileCount: number
  latestImport: CsvImportResponse | null
  importSummaryMetrics: Array<{ label: string; value: number }>
  selectedImportFiles: File[]
  importing: boolean
  selectedFarm: { id: string } | null
  showImportDetails: boolean
}>()

defineEmits<{
  importFilesChange: [event: Event]
  importCsvFiles: []
}>()
</script>

<template>
  <section class="page-shell" id="imports">
    <article class="hero-card page-hero">
      <div>
        <div class="hero-top">
          <span class="tag success">{{ t.csvImports }}</span>
          <span class="mini-chip">{{ activeFarmName }}</span>
        </div>
        <h1>{{ t.importCsv }}</h1>
        <p>{{ t.importIntro }}</p>
      </div>
      <div class="status-strip">
        <span class="status-chip">{{ importFileCount }} {{ t.importFilesSelected }}</span>
        <span class="status-chip">{{ latestImport?.batch.observations_imported || 0 }} {{ t.importedRows }}</span>
        <span class="status-chip">{{ latestImport?.batch.warnings_count || 0 }} {{ t.importWarnings }}</span>
      </div>
    </article>

    <div class="workspace-grid import-page-grid">
      <article class="panel">
        <div class="panel-header">
          <div>
            <span class="section-eyebrow">{{ t.imports }}</span>
            <h2>{{ t.importCsv }}</h2>
            <p>{{ t.importIntro }}</p>
          </div>
          <span class="tag success">{{ t.importReady }}</span>
        </div>

        <form class="import-form" @submit.prevent="$emit('importCsvFiles')">
          <label class="file-picker">
            <span>{{ t.selectedFiles }}</span>
            <input accept=".csv,text/csv" multiple type="file" @change="$emit('importFilesChange', $event)" />
          </label>
          <div class="button-row-single">
            <button class="primary-button" :disabled="importing || !selectedImportFiles.length || !selectedFarm">
              {{ importing ? t.importing : t.importCsv }}
            </button>
          </div>
        </form>

        <div class="file-selection">
          <span class="mini-chip">{{ selectedImportFiles.length }} {{ t.importFilesSelected }}</span>
          <p v-if="selectedImportFiles.length === 0" class="muted">{{ t.importNoFiles }}</p>
          <div v-else class="selected-file-list">
            <div v-for="file in selectedImportFiles" :key="`${file.name}-${file.size}`" class="selected-file-row">
              <span class="file-name">{{ file.name }}</span>
              <small>{{ Math.max(1, Math.round(file.size / 1024)) }} KB</small>
            </div>
          </div>
        </div>

        <section class="csv-schema-example" aria-label="CSV schema example">
          <div class="panel-header compact">
            <div>
              <span class="section-eyebrow">{{ t.csvSchemaExample }}</span>
              <h3>{{ t.csvSchemaTitle }}</h3>
              <p>{{ t.csvSchemaIntro }}</p>
            </div>
            <span class="mini-chip">test_60017.csv</span>
          </div>
          <div class="csv-schema-list">
            <span>{{ t.csvSchemaFilename }}</span>
            <span>{{ t.csvSchemaLactationMarker }}</span>
            <span>{{ t.csvSchemaColumns }}</span>
          </div>
          <pre class="csv-example-code">MLP,,,,,,,,,,,,,,
Datum,,Tag,Mkg,ECM,Fett%,Eiweiß%,F/E,Laktose%,Zellzahl,Harnstoff,Status,Trocken,LMU,Notiz
-,Lakt. : 2 (1),,,,,,,,,,,,,
,2026-06-04 00:00:00,42,31.8,33.2,4.12,3.46,1.19,4.72,185,178,0,,,
,2026-07-03 00:00:00,71,33.4,34.1,3.98,3.38,1.18,4.68,210,165,0,,,</pre>
        </section>
      </article>

      <article class="panel">
        <div class="panel-header compact">
          <div>
            <span class="section-eyebrow">{{ t.latestBatch }}</span>
            <h2>{{ t.importSummary }}</h2>
            <p>{{ t.importHistory }}</p>
          </div>
          <span v-if="latestImport" class="mini-chip">{{ latestImport.batch.status }}</span>
        </div>

        <div v-if="latestImport" class="import-report">
          <div class="import-summary-grid">
            <article v-for="metric in importSummaryMetrics" :key="metric.label" class="import-stat">
              <span class="metric-label">{{ metric.label }}</span>
              <strong>{{ metric.value }}</strong>
            </article>
          </div>
          <div class="selected-file-list">
            <div v-for="file in latestImport.files" :key="file.id" class="selected-file-row">
              <span class="file-name">{{ file.source_filename }}</span>
              <small>{{ file.observations_imported }} / {{ file.observations_updated }} / {{ file.skipped_rows }}</small>
            </div>
          </div>
          <div class="warning-block">
            <span class="metric-label">{{ t.importWarnings }}</span>
            <p v-if="latestImport.warnings.length === 0" class="muted">{{ t.importWarningsEmpty }}</p>
            <div v-else class="warning-list">
              <details v-for="warning in latestImport.warnings.slice(0, 6)" :key="warning.id" class="evidence-details warning-details">
                <summary>
                  <div>
                    <span>{{ warning.message || warning.warning_code }}</span>
                    <small>{{ warning.warning_code }}<template v-if="warning.row_number"> · row {{ warning.row_number }}</template></small>
                  </div>
                  <span class="mini-chip">{{ warning.import_file_id ? 'file' : 'batch' }}</span>
                </summary>
                <pre class="evidence-json">{{ JSON.stringify(warning.details_json, null, 2) }}</pre>
              </details>
            </div>
          </div>
        </div>
        <p v-else class="muted">{{ t.noImportYet }}</p>
      </article>
    </div>
  </section>
</template>
