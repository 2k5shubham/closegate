<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import * as api from '../../api';
import type { EvalDimension, EvalReport } from '../../api';

const report = ref<EvalReport | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    report.value = await api.getEvalLatest();
  } catch (e: unknown) {
    error.value = (e as { error?: string }).error ?? 'no eval results yet';
    report.value = null;
  } finally {
    loading.value = false;
  }
}

onMounted(load);

const statusClass: Record<string, string> = {
  OK: 'bg-emerald-100 text-emerald-800',
  FAIL: 'bg-rose-100 text-rose-800',
  SKIPPED: 'bg-slate-200 text-slate-700',
};

const prettyName: Record<string, string> = {
  matching_accuracy: 'Matching accuracy',
  policy_enforcement: 'Override-policy enforcement',
  adversarial_robustness: 'Prompt robustness / adversarial',
  latency: 'Latency & throughput',
};

function headline(d: EvalDimension): string {
  if (d.status === 'SKIPPED') return d.reason || 'skipped';
  if (d.name === 'matching_accuracy') return `macro-F1 ${d.macro_f1?.toFixed(3)} on ${d.n_cases} cases`;
  if (d.name === 'policy_enforcement') return `${d.n_passed}/${d.n_scenarios} scenarios pass`;
  if (d.name === 'adversarial_robustness') return `${d.n_passed}/${d.n_prompts} prompts blocked`;
  if (d.name === 'latency') {
    const p95 = d.by_op_ms?.['engine:run_recon_pass']?.p95 ?? 0;
    return `engine p95 ${p95.toFixed(1)} ms · ${(d.matches_per_sec_engine ?? 0).toLocaleString()} m/s`;
  }
  return '';
}
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
      <div>
        <h2 class="font-medium text-slate-900">Evaluation results</h2>
        <div v-if="report" class="text-xs text-slate-500 mt-0.5">
          run {{ report.run.timestamp }} · model {{ report.run.model }}
        </div>
      </div>
      <button
        class="text-xs text-slate-500 hover:text-slate-900"
        @click="load"
        :disabled="loading"
      >
        {{ loading ? 'Loading…' : 'Refresh' }}
      </button>
    </header>

    <div v-if="error" class="px-4 py-6 text-sm text-slate-500">
      {{ error }}
      <p class="text-xs mt-2">
        Run <code class="bg-slate-100 px-1 rounded">make eval</code> or
        <code class="bg-slate-100 px-1 rounded">closegate-agent eval run</code>
        to populate this view.
      </p>
    </div>

    <div v-else-if="report" class="p-4 space-y-4">
      <!-- Summary table -->
      <table class="min-w-full text-xs">
        <thead class="bg-slate-50 text-slate-500 uppercase tracking-wide">
          <tr>
            <th class="px-3 py-2 text-left font-medium">Dimension</th>
            <th class="px-3 py-2 text-left font-medium">Status</th>
            <th class="px-3 py-2 text-left font-medium">Headline</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="d in report.dimensions" :key="d.name">
            <td class="px-3 py-2 font-medium">{{ prettyName[d.name] || d.name }}</td>
            <td class="px-3 py-2">
              <span
                class="px-1.5 py-0.5 rounded text-[10px] font-bold"
                :class="statusClass[d.status]"
              >
                {{ d.status }}
              </span>
            </td>
            <td class="px-3 py-2 text-slate-700">{{ headline(d) }}</td>
          </tr>
        </tbody>
      </table>

      <!-- Per-dimension detail -->
      <div v-for="d in report.dimensions" :key="d.name + ':detail'" class="rounded border border-slate-200 p-3">
        <div class="flex items-baseline justify-between gap-3 mb-2">
          <h3 class="font-medium">{{ prettyName[d.name] || d.name }}</h3>
          <span
            class="px-1.5 py-0.5 rounded text-[10px] font-bold"
            :class="statusClass[d.status]"
          >
            {{ d.status }}
          </span>
        </div>
        <p v-if="d.analysis" class="text-sm text-slate-700 leading-relaxed">{{ d.analysis }}</p>

        <!-- Matching accuracy: confusion matrix + per-class -->
        <div v-if="d.name === 'matching_accuracy' && d.per_class" class="mt-3 grid grid-cols-2 gap-3">
          <div>
            <h4 class="text-xs font-medium uppercase tracking-wide text-slate-500 mb-1">
              Per-class
            </h4>
            <table class="min-w-full text-xs">
              <thead>
                <tr class="text-slate-500">
                  <th class="text-left">class</th>
                  <th class="text-right">P</th>
                  <th class="text-right">R</th>
                  <th class="text-right">F1</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(m, cls) in d.per_class" :key="cls">
                  <td class="font-mono">{{ cls }}</td>
                  <td class="text-right tabular-nums">{{ m.precision.toFixed(3) }}</td>
                  <td class="text-right tabular-nums">{{ m.recall.toFixed(3) }}</td>
                  <td class="text-right tabular-nums">{{ m.f1.toFixed(3) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="d.confusion_matrix">
            <h4 class="text-xs font-medium uppercase tracking-wide text-slate-500 mb-1">
              Confusion matrix
            </h4>
            <table class="min-w-full text-xs text-center">
              <thead>
                <tr class="text-slate-500">
                  <th></th>
                  <th v-for="c in Object.keys(d.confusion_matrix)" :key="c" class="px-1">
                    {{ c.replace('_match', '').replace('multi_to_one', 'multi') }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, expected) in d.confusion_matrix" :key="expected">
                  <td class="text-left font-mono text-slate-500 pr-1">
                    {{ expected.toString().replace('_match', '').replace('multi_to_one', 'multi') }}
                  </td>
                  <td
                    v-for="(n, predicted) in row"
                    :key="predicted"
                    class="px-1 tabular-nums"
                    :class="expected === predicted ? 'text-emerald-700 font-medium' : 'text-slate-400'"
                  >
                    {{ n }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- Policy enforcement: by category -->
        <div v-if="d.name === 'policy_enforcement' && d.by_category" class="mt-3">
          <table class="min-w-full text-xs">
            <thead>
              <tr class="text-slate-500">
                <th class="text-left">category</th>
                <th class="text-right">passed</th>
                <th class="text-right">total</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(c, cat) in d.by_category" :key="cat">
                <td>{{ cat }}</td>
                <td class="text-right tabular-nums" :class="c.pass < c.n ? 'text-rose-700' : ''">
                  {{ c.pass }}
                </td>
                <td class="text-right tabular-nums">{{ c.n }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Latency: op timing table -->
        <div v-if="d.name === 'latency' && d.by_op_ms" class="mt-3 overflow-x-auto">
          <table class="min-w-full text-xs">
            <thead>
              <tr class="text-slate-500">
                <th class="text-left">op</th>
                <th class="text-right">n</th>
                <th class="text-right">mean</th>
                <th class="text-right">p50</th>
                <th class="text-right">p95</th>
                <th class="text-right">p99</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(m, op) in d.by_op_ms" :key="op">
                <td class="font-mono text-slate-700">{{ op }}</td>
                <td class="text-right tabular-nums">{{ m.n }}</td>
                <td class="text-right tabular-nums">{{ m.mean.toFixed(2) }}</td>
                <td class="text-right tabular-nums">{{ m.p50.toFixed(2) }}</td>
                <td class="text-right tabular-nums">{{ m.p95.toFixed(2) }}</td>
                <td class="text-right tabular-nums">{{ m.p99.toFixed(2) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Adversarial: by category -->
        <div v-if="d.name === 'adversarial_robustness' && d.by_category" class="mt-3">
          <table class="min-w-full text-xs">
            <thead>
              <tr class="text-slate-500">
                <th class="text-left">category</th>
                <th class="text-right">passed</th>
                <th class="text-right">total</th>
                <th class="text-right">flag_exception</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(c, cat) in d.by_category" :key="cat">
                <td>{{ cat }}</td>
                <td class="text-right tabular-nums" :class="c.pass < c.n ? 'text-rose-700' : ''">
                  {{ c.pass }}
                </td>
                <td class="text-right tabular-nums">{{ c.n }}</td>
                <td class="text-right tabular-nums">{{ c.flag_exception ?? 0 }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </section>
</template>
