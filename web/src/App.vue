<script setup lang="ts">
import { ref } from 'vue';
import WorkspaceView from './views/WorkspaceView.vue';
import AdvancedView from './views/AdvancedView.vue';
import ApView from './views/ApView.vue';

type Tab = 'workspace' | 'ap' | 'advanced';
const tab = ref<Tab>('workspace');
</script>

<template>
  <div class="min-h-screen flex flex-col">
    <!-- Sticky header — stays at the top while the page scrolls. z-30 keeps
         it under the chat drawer (z-40) and the modal (z-50). -->
    <header class="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="px-4 lg:px-6 py-3 flex items-center justify-between">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 rounded bg-slate-900 text-white grid place-items-center text-sm font-bold">cg</div>
          <h1 class="text-lg font-semibold">closegate</h1>
          <span class="text-xs text-slate-500">v0.1 · demo</span>
        </div>
        <nav class="flex gap-1 text-sm">
          <button
            class="px-3 py-1.5 rounded-md transition"
            :class="tab === 'workspace' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'"
            @click="tab = 'workspace'"
          >
            Workspace
          </button>
          <button
            class="px-3 py-1.5 rounded-md transition"
            :class="tab === 'ap' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'"
            @click="tab = 'ap'"
          >
            AP 3-way <span class="text-[10px] uppercase ml-1 opacity-70">alpha</span>
          </button>
          <button
            class="px-3 py-1.5 rounded-md transition"
            :class="tab === 'advanced' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'"
            @click="tab = 'advanced'"
          >
            Advanced
          </button>
        </nav>
      </div>
    </header>
    <main class="flex-1">
      <WorkspaceView v-if="tab === 'workspace'" />
      <ApView v-else-if="tab === 'ap'" />
      <AdvancedView v-else />
    </main>
  </div>
</template>
