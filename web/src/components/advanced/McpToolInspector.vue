<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import * as api from '../../api';
import type { McpResourceInfo, McpResourceTemplateInfo, McpToolInfo } from '../../api';

const tools = ref<McpToolInfo[]>([]);
const resources = ref<McpResourceInfo[]>([]);
const templates = ref<McpResourceTemplateInfo[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);

// Tool firing state.
const selected = ref<string | null>(null);
const argsText = ref('{}');
// Empty means "as the signed-in user". An override is honoured only when
// CLOSEGATE_ENV=dev; elsewhere the agent service refuses it with 403.
const actorId = ref('');
const result = ref<unknown>(null);
const calling = ref(false);
const callError = ref<string | null>(null);

// Resource read state.
const resourceUri = ref('');
const resourceResult = ref<unknown>(null);
const reading = ref(false);

const selectedTool = computed(() => tools.value.find((t) => t.name === selected.value) ?? null);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const [t, r] = await Promise.all([api.getMcpTools(), api.getMcpResources()]);
    tools.value = t.tools;
    resources.value = r.resources;
    templates.value = r.templates;
  } catch (e: unknown) {
    error.value = (e as { error?: string }).error ?? 'load failed';
  } finally {
    loading.value = false;
  }
}

async function fire() {
  if (!selected.value) return;
  calling.value = true;
  callError.value = null;
  result.value = null;
  let parsed: Record<string, unknown>;
  try {
    parsed = JSON.parse(argsText.value || '{}');
  } catch {
    callError.value = 'args must be valid JSON';
    calling.value = false;
    return;
  }
  try {
    result.value = await api.callMcpTool(selected.value, parsed, actorId.value || undefined);
  } catch (e: unknown) {
    callError.value = (e as { error?: string }).error ?? 'tool call failed';
  } finally {
    calling.value = false;
  }
}

async function readResource() {
  if (!resourceUri.value) return;
  reading.value = true;
  resourceResult.value = null;
  try {
    resourceResult.value = await api.readMcpResource(resourceUri.value, actorId.value || undefined);
  } catch (e: unknown) {
    resourceResult.value = { error: (e as { error?: string }).error ?? 'failed' };
  } finally {
    reading.value = false;
  }
}

// Pre-fill args with a stub matching the selected tool's schema.
watch(selected, (name) => {
  if (!name) return;
  const tool = tools.value.find((t) => t.name === name);
  if (!tool) return;
  const props = tool.input_schema?.properties ?? {};
  const stub: Record<string, unknown> = {};
  for (const k of Object.keys(props)) {
    const prop = props[k];
    stub[k] = prop?.type === 'array' ? [] : '';
  }
  argsText.value = JSON.stringify(stub, null, 2);
  result.value = null;
  callError.value = null;
});

const displayedResult = computed(() => {
  if (result.value === null) return '';
  return JSON.stringify(result.value, null, 2);
});

const displayedResource = computed(() => {
  if (resourceResult.value === null) return '';
  if (typeof resourceResult.value === 'string') return resourceResult.value;
  return JSON.stringify(resourceResult.value, null, 2);
});

onMounted(load);
</script>

<template>
  <section class="grid grid-cols-1 lg:grid-cols-2 gap-4">
    <!-- Tool inspector -->
    <div class="bg-white rounded-lg border border-slate-200">
      <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
        <h2 class="font-medium text-slate-900">MCP tools</h2>
        <span class="text-xs text-slate-500">{{ tools.length }} registered</span>
      </header>
      <div class="p-4 space-y-3 text-sm">
        <div>
          <label class="block text-xs text-slate-500 mb-1">Tool</label>
          <select
            v-model="selected"
            class="w-full border border-slate-300 rounded px-2 py-1.5 text-sm"
          >
            <option :value="null" disabled>— pick a tool —</option>
            <option v-for="t in tools" :key="t.name" :value="t.name">
              {{ t.name }}
            </option>
          </select>
          <p v-if="selectedTool" class="text-xs text-slate-500 mt-1">
            {{ selectedTool.description }}
          </p>
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">Actor (X-Actor-Id)</label>
          <input
            v-model="actorId"
            class="w-full border border-slate-300 rounded px-2 py-1.5 text-sm font-mono"
            placeholder="blank = you | llm:debug | engine:probe (dev only)"
          />
          <p class="text-xs text-slate-500 mt-1">
            Debug surface — change actor to test SoD &amp; identity rules. Works only when
            CLOSEGATE_ENV=dev.
          </p>
        </div>

        <div>
          <label class="block text-xs text-slate-500 mb-1">Arguments (JSON)</label>
          <textarea
            v-model="argsText"
            rows="6"
            class="w-full border border-slate-300 rounded px-2 py-1.5 text-xs font-mono"
          ></textarea>
        </div>

        <div class="flex items-center gap-2">
          <button
            class="px-3 py-1.5 rounded-md text-sm bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
            :disabled="!selected || calling"
            @click="fire"
          >
            {{ calling ? 'Calling…' : 'Call tool' }}
          </button>
          <span v-if="callError" class="text-xs text-rose-700">{{ callError }}</span>
        </div>

        <div v-if="result !== null">
          <label class="block text-xs text-slate-500 mb-1">Response</label>
          <pre class="text-[11px] whitespace-pre-wrap font-mono bg-slate-50 border border-slate-200 rounded px-2 py-1.5 max-h-60 overflow-auto">{{ displayedResult }}</pre>
        </div>
      </div>
    </div>

    <!-- Resource browser -->
    <div class="bg-white rounded-lg border border-slate-200">
      <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
        <h2 class="font-medium text-slate-900">MCP resources</h2>
        <span class="text-xs text-slate-500">
          {{ resources.length }} static · {{ templates.length }} templates
        </span>
      </header>
      <div class="p-4 space-y-3 text-sm">
        <ul class="space-y-1 text-xs">
          <li v-for="r in resources" :key="r.uri" class="flex justify-between gap-2">
            <button
              class="font-mono text-slate-700 hover:text-slate-900 truncate text-left"
              @click="resourceUri = r.uri"
            >
              {{ r.uri }}
            </button>
            <span class="text-slate-500 truncate">{{ r.description }}</span>
          </li>
          <li
            v-for="t in templates"
            :key="t.uri_template"
            class="flex justify-between gap-2 text-slate-500"
          >
            <button
              class="font-mono hover:text-slate-700 truncate text-left"
              @click="resourceUri = t.uri_template"
            >
              {{ t.uri_template }}
            </button>
            <span class="truncate">{{ t.description }}</span>
          </li>
        </ul>

        <div>
          <label class="block text-xs text-slate-500 mb-1">URI</label>
          <input
            v-model="resourceUri"
            class="w-full border border-slate-300 rounded px-2 py-1.5 text-xs font-mono"
            placeholder="recon://status or recon://entry/GL-2025-04-0001"
          />
        </div>
        <button
          class="px-3 py-1.5 rounded-md text-sm border border-slate-300 hover:bg-slate-50 disabled:opacity-50"
          :disabled="!resourceUri || reading"
          @click="readResource"
        >
          {{ reading ? 'Reading…' : 'Read' }}
        </button>
        <pre
          v-if="resourceResult !== null"
          class="text-[11px] whitespace-pre-wrap font-mono bg-slate-50 border border-slate-200 rounded px-2 py-1.5 max-h-72 overflow-auto"
        >{{ displayedResource }}</pre>
      </div>
    </div>
  </section>
</template>
