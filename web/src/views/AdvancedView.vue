<script setup lang="ts">
import { ref } from 'vue';
import AuditTrailViewer from '../components/advanced/AuditTrailViewer.vue';
import McpToolInspector from '../components/advanced/McpToolInspector.vue';
import RawStateExplorer from '../components/advanced/RawStateExplorer.vue';
import EvalResultsViewer from '../components/advanced/EvalResultsViewer.vue';

type SubTab = 'audit' | 'mcp' | 'state' | 'eval';
const tab = ref<SubTab>('audit');

const tabs: { id: SubTab; label: string }[] = [
  { id: 'audit', label: 'Audit trail' },
  { id: 'mcp', label: 'MCP inspector' },
  { id: 'state', label: 'Raw state' },
  { id: 'eval', label: 'Eval results' },
];
</script>

<template>
  <div class="max-w-7xl mx-auto px-6 py-4 space-y-4">
    <nav class="flex gap-1 text-sm">
      <button
        v-for="t in tabs"
        :key="t.id"
        class="px-3 py-1.5 rounded-md transition"
        :class="tab === t.id ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'"
        @click="tab = t.id"
      >
        {{ t.label }}
      </button>
    </nav>

    <AuditTrailViewer v-if="tab === 'audit'" />
    <McpToolInspector v-else-if="tab === 'mcp'" />
    <RawStateExplorer v-else-if="tab === 'state'" />
    <EvalResultsViewer v-else />
  </div>
</template>
