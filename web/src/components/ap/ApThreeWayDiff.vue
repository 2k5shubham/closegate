<script setup lang="ts">
import { computed } from 'vue';
import type { ApInvoiceDetail, MatchOutcome } from '../../types';
import { fmtDecimalAmount, fmtTs } from '../../lib/format';

const props = defineProps<{ detail: ApInvoiceDetail | null }>();

const inv = computed(() => props.detail?.invoice ?? null);
const po = computed(() => props.detail?.purchase_order ?? null);
const grs = computed(() => props.detail?.goods_receipts ?? []);
const vm = computed(() => props.detail?.vendor_master ?? null);
const match = computed(() => props.detail?.latest_match ?? null);

// Sum received quantities per PO line — the matcher's GR aggregation rule.
const receivedByPoLine = computed<Record<number, string>>(() => {
  const out: Record<number, number> = {};
  for (const gr of grs.value) {
    for (const line of gr.lines) {
      out[line.po_line_no] = (out[line.po_line_no] ?? 0) + Number(line.quantity_received);
    }
  }
  // Convert numeric sums back to strings for display only.
  const ret: Record<number, string> = {};
  for (const [k, v] of Object.entries(out)) {
    ret[Number(k)] = String(v);
  }
  return ret;
});

function outcomeBanner(o: MatchOutcome): { label: string; class: string; explanation: string } {
  switch (o) {
    case 'OK':
      return {
        label: 'OK — all three legs match',
        class: 'bg-emerald-50 border-emerald-300 text-emerald-900',
        explanation: 'Auto-route eligible. Subject to materiality + sensitive-account checks.',
      };
    case 'PRICE_VARIANCE':
      return {
        label: 'PRICE VARIANCE',
        class: 'bg-amber-50 border-amber-300 text-amber-900',
        explanation: 'Invoice unit price differs from PO beyond tolerance — T2 HITL required.',
      };
    case 'QUANTITY_VARIANCE':
      return {
        label: 'QUANTITY VARIANCE',
        class: 'bg-amber-50 border-amber-300 text-amber-900',
        explanation: 'Invoiced quantity exceeds received quantity — T2 HITL required.',
      };
    case 'PO_NOT_FOUND':
      return {
        label: 'PO NOT FOUND',
        class: 'bg-amber-50 border-amber-300 text-amber-900',
        explanation: 'Invoice references a PO that does not exist in our system — T2 HITL.',
      };
    case 'GR_NOT_FOUND':
      return {
        label: 'GR NOT FOUND',
        class: 'bg-amber-50 border-amber-300 text-amber-900',
        explanation: 'No goods receipt recorded for this PO — confirm with receiving.',
      };
    case 'VENDOR_MISMATCH':
      return {
        label: 'VENDOR MISMATCH',
        class: 'bg-amber-50 border-amber-300 text-amber-900',
        explanation: 'Invoice vendor differs from PO vendor — verify out-of-band.',
      };
    case 'VENDOR_BANK_CHANGE':
      return {
        label: 'VENDOR BANK CHANGE — security-sensitive',
        class: 'bg-rose-50 border-rose-300 text-rose-900 ring-1 ring-rose-300',
        explanation:
          'Invoice bank IBAN differs from vendor master. Treat as account-takeover until proven otherwise — verify out-of-band (phone, in-person; never via the email that carried the invoice).',
      };
  }
}
</script>

<template>
  <div v-if="!props.detail" class="text-sm text-slate-500 italic px-4 py-12 text-center">
    Select an invoice from the queue.
  </div>
  <div v-else-if="props.detail.error" class="text-sm text-rose-700 px-4 py-6">
    {{ props.detail.error }}
  </div>
  <div v-else class="space-y-4">
    <!-- Outcome banner -->
    <div
      v-if="match"
      class="rounded-md border px-3 py-2"
      :class="outcomeBanner(match.outcome).class"
    >
      <div class="font-semibold text-sm">{{ outcomeBanner(match.outcome).label }}</div>
      <div class="text-xs mt-0.5">{{ outcomeBanner(match.outcome).explanation }}</div>
      <div v-if="match.rationale" class="text-xs mt-1 italic">"{{ match.rationale }}"</div>
      <div
        v-if="Object.keys(match.variances ?? {}).length > 0"
        class="mt-2 grid grid-cols-1 md:grid-cols-2 gap-1 text-xs font-mono"
      >
        <div v-for="(v, k) in match.variances" :key="k">
          <span class="text-slate-500">{{ k }}:</span> {{ v }}
        </div>
      </div>
    </div>
    <div v-else class="rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-sm text-slate-700">
      No match run yet — invoice in state <code class="font-mono">{{ inv?.state }}</code>.
    </div>

    <!-- Three-pane header -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <!-- Invoice -->
      <div class="rounded-lg border border-slate-200 bg-white">
        <div class="px-3 py-2 border-b border-slate-200 bg-slate-50">
          <div class="text-xs uppercase tracking-wide text-slate-500">Invoice</div>
          <div class="font-mono text-sm font-medium">{{ inv?.invoice_number }}</div>
        </div>
        <dl class="px-3 py-2 text-xs space-y-1">
          <div class="flex justify-between">
            <dt class="text-slate-500">Vendor</dt>
            <dd class="font-mono">{{ inv?.vendor_id }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">PO ref</dt>
            <dd class="font-mono">{{ inv?.po_id ?? '—' }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">Date</dt>
            <dd>{{ inv ? fmtTs(inv.invoice_date) : '—' }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">Total</dt>
            <dd class="font-medium">{{ inv ? fmtDecimalAmount(inv.total, inv.currency) : '—' }}</dd>
          </div>
          <div
            v-if="inv?.bank_iban"
            class="flex justify-between"
            :class="vm?.bank_iban && vm.bank_iban !== inv.bank_iban ? 'text-rose-700 font-semibold' : ''"
          >
            <dt class="text-slate-500">IBAN</dt>
            <dd class="font-mono text-[10px]">{{ inv.bank_iban }}</dd>
          </div>
        </dl>
      </div>

      <!-- Purchase order -->
      <div class="rounded-lg border border-slate-200 bg-white">
        <div class="px-3 py-2 border-b border-slate-200 bg-slate-50">
          <div class="text-xs uppercase tracking-wide text-slate-500">Purchase order</div>
          <div class="font-mono text-sm font-medium">{{ po?.po_id ?? '— missing —' }}</div>
        </div>
        <dl v-if="po" class="px-3 py-2 text-xs space-y-1">
          <div class="flex justify-between">
            <dt class="text-slate-500">Vendor</dt>
            <dd
              class="font-mono"
              :class="po.vendor_id !== inv?.vendor_id ? 'text-rose-700 font-semibold' : ''"
            >
              {{ po.vendor_id }}
            </dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">State</dt>
            <dd>{{ po.state }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">Issued</dt>
            <dd>{{ fmtTs(po.issued_at) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">Total</dt>
            <dd class="font-medium">{{ fmtDecimalAmount(po.total, po.currency) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-slate-500">Requested by</dt>
            <dd class="font-mono">{{ po.requested_by }}</dd>
          </div>
        </dl>
        <div v-else class="px-3 py-4 text-xs text-rose-700 italic">
          PO {{ inv?.po_id }} not in our system.
        </div>
      </div>

      <!-- Goods receipts -->
      <div class="rounded-lg border border-slate-200 bg-white">
        <div class="px-3 py-2 border-b border-slate-200 bg-slate-50">
          <div class="text-xs uppercase tracking-wide text-slate-500">Goods receipts</div>
          <div class="font-mono text-sm font-medium">
            {{ grs.length }} receipt{{ grs.length === 1 ? '' : 's' }}
          </div>
        </div>
        <div v-if="grs.length > 0" class="px-3 py-2 text-xs space-y-2">
          <div v-for="gr in grs" :key="gr.gr_id" class="border-l-2 border-slate-200 pl-2">
            <div class="font-mono">{{ gr.gr_id }}</div>
            <div class="text-slate-500">{{ fmtTs(gr.received_at) }} · {{ gr.received_by }}</div>
            <div class="text-slate-500">
              {{ gr.lines.length }} line{{ gr.lines.length === 1 ? '' : 's' }}
            </div>
          </div>
        </div>
        <div v-else class="px-3 py-4 text-xs text-amber-700 italic">
          No goods receipts for this PO yet.
        </div>
      </div>
    </div>

    <!-- Per-line table -->
    <div v-if="po" class="rounded-lg border border-slate-200 bg-white overflow-x-auto">
      <table class="w-full min-w-[560px] text-xs">
        <thead class="bg-slate-50 text-slate-500 uppercase tracking-wide">
          <tr>
            <th class="text-left px-3 py-2">Line</th>
            <th class="text-left px-3 py-2">SKU / description</th>
            <th class="text-right px-3 py-2">Qty (Inv / PO / Recv)</th>
            <th class="text-right px-3 py-2">Unit price (Inv / PO)</th>
            <th class="text-right px-3 py-2">Total</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="invLine in inv?.lines ?? []" :key="invLine.line_no">
            <td class="px-3 py-2 font-mono">{{ invLine.line_no }}</td>
            <td class="px-3 py-2">
              <div class="font-mono">{{ invLine.sku }}</div>
              <div class="text-slate-500">{{ invLine.description }}</div>
            </td>
            <td class="px-3 py-2 text-right tabular-nums font-mono">
              {{ invLine.quantity }} /
              {{ po.lines.find(l => l.line_no === invLine.po_line_no)?.quantity ?? '—' }} /
              {{ receivedByPoLine[invLine.po_line_no ?? -1] ?? '0' }}
            </td>
            <td class="px-3 py-2 text-right tabular-nums font-mono">
              {{ invLine.unit_price }} /
              {{ po.lines.find(l => l.line_no === invLine.po_line_no)?.unit_price ?? '—' }}
            </td>
            <td class="px-3 py-2 text-right tabular-nums font-medium">
              {{ fmtDecimalAmount(invLine.total, invLine.currency) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Vendor master + bank check -->
    <div v-if="vm" class="rounded-lg border border-slate-200 bg-white p-3">
      <div class="text-xs uppercase tracking-wide text-slate-500 mb-1">Vendor master</div>
      <div class="text-sm">{{ vm.name }} <span class="font-mono text-xs text-slate-500">({{ vm.vendor_id }})</span></div>
      <div v-if="vm.bank_iban" class="mt-1 text-xs">
        Bank IBAN: <code class="font-mono">{{ vm.bank_iban }}</code>
        <span
          v-if="inv?.bank_iban && inv.bank_iban !== vm.bank_iban"
          class="ml-2 text-rose-700 font-semibold"
        >
          ⚠ DIFFERS from invoice IBAN
        </span>
      </div>
    </div>
  </div>
</template>
