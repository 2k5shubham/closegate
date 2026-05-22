<script setup lang="ts">
import { ref } from 'vue';
import AuditTrailViewer from '../components/advanced/AuditTrailViewer.vue';
import McpToolInspector from '../components/advanced/McpToolInspector.vue';
import RawStateExplorer from '../components/advanced/RawStateExplorer.vue';
import EvalResultsViewer from '../components/advanced/EvalResultsViewer.vue';
import RoiWidget from '../components/advanced/RoiWidget.vue';

type SubTab = 'audit' | 'mcp' | 'state' | 'eval' | 'roi';
const tab = ref<SubTab>('audit');

const tabs: { id: SubTab; label: string }[] = [
  { id: 'audit', label: 'Audit trail' },
  { id: 'mcp', label: 'MCP inspector' },
  { id: 'state', label: 'Raw state' },
  { id: 'eval', label: 'Eval results' },
  { id: 'roi', label: 'ROI calculator' },
];
</script>

<template>
  <div class="max-w-7xl mx-auto px-3 sm:px-4 lg:px-6 py-4 space-y-4">
    <nav class="flex gap-1 text-sm flex-wrap">
      <button
        v-for="t in tabs"
        :key="t.id"
        class="px-3 py-2 sm:py-1.5 rounded-md transition min-h-[40px] sm:min-h-0 text-xs sm:text-sm"
        :class="tab === t.id ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'"
        @click="tab = t.id"
      >
        {{ t.label }}
      </button>
    </nav>

    <AuditTrailViewer v-if="tab === 'audit'" />
    <McpToolInspector v-else-if="tab === 'mcp'" />
    <RawStateExplorer v-else-if="tab === 'state'" />
    <EvalResultsViewer v-else-if="tab === 'eval'" />
    <RoiWidget v-else />
  </div>
</template>
