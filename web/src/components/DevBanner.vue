<script setup lang="ts">
/**
 * DevBanner — thin top bar that signals a non-production environment.
 *
 * Visible when:
 *   - The Vite build is in DEV mode (`import.meta.env.DEV === true`), OR
 *   - The agent service's `/healthz` reports an `environment` other than 'prod'.
 *
 * The agent's `environment` field is driven by `CLOSEGATE_ENV` env var
 * (`dev` | `staging` | `prod`). docker-compose and the Dockerfile set it
 * explicitly; `make demo` defaults to `dev`.
 *
 * Hidden entirely in production builds whose backend reports `prod`.
 */
import { computed, onMounted, ref } from 'vue';
import { getHealth } from '../api';
import type { Environment } from '../types';

const backendEnv = ref<Environment | null>(null);
const viteIsDev = import.meta.env.DEV;

async function loadEnvironment() {
  try {
    const health = await getHealth();
    backendEnv.value = health.environment;
  } catch {
    // Best-effort: if /healthz is unreachable we still show the banner
    // when Vite says DEV. In prod with a reachable backend we'll get
    // 'prod' back and hide.
    backendEnv.value = null;
  }
}

onMounted(loadEnvironment);

const visible = computed(() => {
  if (viteIsDev) return true;
  return backendEnv.value !== null && backendEnv.value !== 'prod';
});

const label = computed(() => {
  // Backend signal wins over Vite — a Vite DEV build pointed at a prod
  // backend should still render 'DEV' so the operator knows the FE is
  // local. If the backend is staging and Vite is prod-built, show STAGING.
  if (viteIsDev) return 'DEV MODE';
  if (backendEnv.value === 'staging') return 'STAGING';
  if (backendEnv.value === 'dev') return 'DEV MODE';
  return '';
});

const accent = computed(() => {
  if (backendEnv.value === 'staging') {
    return 'bg-violet-600';
  }
  return 'bg-amber-500';
});
</script>

<template>
  <div
    v-if="visible"
    role="status"
    aria-live="polite"
    :class="['cg-dev-banner', 'text-white', 'text-[11px]', 'font-semibold',
              'uppercase', 'tracking-wider', 'text-center', 'py-1', 'select-none', accent]"
  >
    <span aria-hidden="true">●</span>
    <span class="ml-1.5">{{ label }}</span>
    <span class="ml-1.5 opacity-70 font-normal normal-case tracking-normal">—
      not for production data</span>
  </div>
</template>

<style scoped>
.cg-dev-banner {
  /* Hairline shadow so the banner separates cleanly from the sticky header. */
  box-shadow: 0 1px 0 rgba(0, 0, 0, 0.08);
}
</style>
