// Small formatters used across the UI.

export function fmtUsd(n: number, opts: { compact?: boolean } = {}): string {
  if (opts.compact && Math.abs(n) >= 1_000_000) {
    return `$${(n / 1_000_000).toFixed(1)}M`;
  }
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  }).format(n);
}

export function fmtAmount(n: number, currency: string): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    maximumFractionDigits: 2,
  }).format(n);
}

export function fmtTs(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export function daysSince(iso: string): number {
  const ts = new Date(iso).getTime();
  if (isNaN(ts)) return 0;
  const ms = Date.now() - ts;
  return Math.floor(ms / (24 * 60 * 60 * 1000));
}

/**
 * Render a Decimal-string amount + currency for display.
 *
 * Decimal discipline: the wire/store value is a string ("1250.00"); we
 * convert to a `Number` only for `Intl.NumberFormat` rendering, never
 * for arithmetic. For arithmetic, use Dinero.js / big.js.
 *
 * Falls back to the raw string when parsing fails — the UI never blanks
 * an amount due to a formatting glitch.
 */
export function fmtDecimalAmount(
  value: string | null | undefined,
  currency: string,
): string {
  if (value == null) return '—';
  const parsed = Number(value);
  if (!isFinite(parsed)) return `${currency} ${value}`;
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency,
      maximumFractionDigits: 2,
    }).format(parsed);
  } catch {
    return `${currency} ${value}`;
  }
}
