<script setup lang="ts">
import { computed, ref } from 'vue';
import WorkspaceView from './views/WorkspaceView.vue';
import AdvancedView from './views/AdvancedView.vue';
import ApView from './views/ApView.vue';
import DevBanner from './components/DevBanner.vue';
import { useCurrentUser } from './composables/useCurrentUser';

type Tab = 'workspace' | 'ap' | 'advanced';
const tab = ref<Tab>('workspace');

const { user, signOut } = useCurrentUser();
const userMenuOpen = ref(false);

// Show the user widget when we have any identity (real or dev fallback).
const userVisible = computed(() => Boolean(user.value.actor_id));
const userInitial = computed(() => {
  const name = user.value.display_name || user.value.actor_id || '';
  return name.replace(/^human:/, '').replace(/^oidc:/, '').charAt(0).toUpperCase() || 'U';
});
const userLabel = computed(() => {
  return user.value.display_name || user.value.actor_id || 'Unknown';
});
</script>

<template>
  <div class="min-h-screen flex flex-col">
    <!-- DevBanner sits above the sticky header so it's always visible.
         Hidden entirely in production-built + production-backend deploys. -->
    <DevBanner />
    <!-- Sticky header — stays at the top while the page scrolls. z-30 keeps
         it under the chat drawer (z-40) and the modal (z-50). -->
    <header class="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="px-4 lg:px-6 py-3 flex items-center justify-between">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 rounded bg-slate-900 text-white grid place-items-center text-sm font-bold">cg</div>
          <h1 class="text-lg font-semibold">closegate</h1>
          <span class="text-xs text-slate-500">v0.1 · demo</span>
        </div>
        <nav class="flex items-center gap-3 text-sm">
          <div class="flex gap-1">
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
          </div>
          <!-- User widget -->
          <div v-if="userVisible" class="relative">
            <button
              type="button"
              class="flex items-center gap-2 pl-1 pr-2 py-1 rounded-md text-slate-700 hover:bg-slate-100 transition"
              :aria-expanded="userMenuOpen"
              @click="userMenuOpen = !userMenuOpen"
            >
              <span class="w-7 h-7 rounded-full bg-slate-200 text-slate-700 grid place-items-center text-xs font-semibold">
                {{ userInitial }}
              </span>
              <span class="hidden md:inline text-xs">{{ userLabel }}</span>
            </button>
            <div
              v-if="userMenuOpen"
              class="absolute right-0 mt-1 w-56 bg-white border border-slate-200 rounded-md shadow-lg py-1 z-40"
              @click.stop
            >
              <div class="px-3 py-2 border-b border-slate-100">
                <div class="text-xs text-slate-500">Signed in as</div>
                <div class="text-sm font-medium text-slate-900 truncate">{{ userLabel }}</div>
                <div class="text-[10px] text-slate-400 font-mono mt-0.5 truncate">
                  {{ user.actor_id }}
                </div>
              </div>
              <button
                type="button"
                class="w-full text-left px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
                @click="signOut()"
              >
                Sign out
              </button>
            </div>
          </div>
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
