---
title: closegate ROI calculator — close-cycle savings vs vendor cost
description: Defensible back-of-envelope ROI for closegate vs commercial close vendors — client-side calculator with conservative assumptions from published benchmarks.
---

# ROI calculator

<div class="answer-box" markdown>
**A defensible back-of-envelope ROI for putting closegate in front of your close cycle.**
Numbers are conservative — drawn from published vendor benchmarks rather than promotional
material. The calculator is **client-side JavaScript** — no data leaves your browser. The
defaults below match a typical Series A B2B SaaS team; edit them to match yours, then run
the sensitivity analysis at the bottom before sharing the output with your board.
</div>

!!! tip "Prefer the live calculator?"

    Running closegate locally? The Advanced tab in the workspace ships a
    [ROI widget](../about/soc2-self-attestation.md) that calls
    `closegate-engine impact-calc` against your actual seed pack — every
    figure is reproducible from the CLI. The static calculator on this
    page is for readers without a local install; the live widget is the
    one to cite to your audit committee.

    Reproduce any figure from the live widget on the command line:
    `closegate-engine impact-calc --seed-pack <pack> --fte-count N
    --hourly-rate-usd X --close-days N`. Returns deterministic JSON.

<form id="roi-calc" style="background: var(--md-default-bg-color); padding: 1rem; border-radius: 0.5rem; border: 1px solid var(--md-default-fg-color--lightest); margin: 1rem 0;">
  <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;">
    <label style="grid-column: 1 / -1;">
      <strong>Inputs</strong>
    </label>
    <label>
      Finance team size (FTEs)
      <input type="number" id="fte" min="1" max="100" value="5" step="1">
    </label>
    <label>
      Close days per month (1=fast, 10=slow)
      <input type="number" id="close-days" min="1" max="20" value="6" step="1">
    </label>
    <label>
      Exceptions per close (estimate)
      <input type="number" id="exceptions" min="0" max="500" value="40" step="5">
    </label>
    <label>
      Controller blended hourly cost (USD)
      <input type="number" id="hourly" min="50" max="500" value="125" step="5">
    </label>
    <label>
      % of exceptions that are repetitive
      <input type="number" id="repetitive-pct" min="0" max="100" value="55" step="5">
    </label>
    <label>
      External-audit cost per year (USD)
      <input type="number" id="audit-cost" min="0" max="2000000" value="60000" step="5000">
    </label>
  </div>
  <hr>
  <div id="roi-output" style="font-family: monospace; line-height: 1.6;"></div>
</form>

<script>
(function() {
  function $(id) { return document.getElementById(id); }
  function f(n) { return n.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }); }
  function h(n) { return n.toLocaleString('en-US', { maximumFractionDigits: 0 }); }
  function compute() {
    const fte = +$('fte').value || 0;
    const closeDays = +$('close-days').value || 0;
    const exceptions = +$('exceptions').value || 0;
    const hourly = +$('hourly').value || 0;
    const repetitivePct = (+$('repetitive-pct').value || 0) / 100;
    const auditCost = +$('audit-cost').value || 0;

    // Conservative model — assumptions documented below the form.
    const closeHoursToday = closeDays * 8;   // FTE-day approximation
    const teamCloseHours = closeHoursToday * Math.min(fte, 4);  // diminishing returns
    const automatableHours = teamCloseHours * 0.30;  // 30% reduction band per vendor benchmarks
    const repetitiveExceptionHours = exceptions * repetitivePct * 0.20;  // 12 min/exception
    const monthlyHoursSaved = automatableHours + repetitiveExceptionHours;
    const monthlySavings = monthlyHoursSaved * hourly;
    const annualSavings = monthlySavings * 12;

    // Audit-prep effort reduction — conservative 25%.
    const auditSavings = auditCost * 0.25;

    // Total annual benefit
    const totalAnnualBenefit = annualSavings + auditSavings;

    // Implementation cost (one-time):
    //   80 engineering hours @ $200/hr = $16k
    //   Anthropic API: $500-$2000/month depending on volume
    const implOneTime = 16000;
    const apiAnnual = 12000; // midpoint
    const totalAnnualCost = apiAnnual;
    const yearOneCost = implOneTime + apiAnnual;

    const yearOneROI = ((totalAnnualBenefit - yearOneCost) / yearOneCost) * 100;
    const ongoingROI = ((totalAnnualBenefit - totalAnnualCost) / totalAnnualCost) * 100;
    const paybackMonths = (implOneTime + apiAnnual) / monthlySavings;

    $('roi-output').innerHTML = `
<strong>Hours saved per month:</strong>  ${h(monthlyHoursSaved)} hrs
<strong>Dollar value (close):</strong>   ${f(monthlySavings)}/mo  ·  ${f(annualSavings)}/yr
<strong>Audit-prep savings:</strong>     ${f(auditSavings)}/yr (25% of ${f(auditCost)})
<strong>Total annual benefit:</strong>   ${f(totalAnnualBenefit)}

<strong>One-time implementation:</strong> ${f(implOneTime)} (80 eng-hours @ $200/hr)
<strong>Anthropic API (annual):</strong>  ${f(apiAnnual)}/yr (midpoint; varies with volume)

<strong>Year-one ROI:</strong>            ${h(yearOneROI)}%
<strong>Ongoing ROI:</strong>             ${h(ongoingROI)}%
<strong>Payback period:</strong>          ${paybackMonths.toFixed(1)} months
`;
  }
  ['fte','close-days','exceptions','hourly','repetitive-pct','audit-cost']
    .forEach(id => $(id).addEventListener('input', compute));
  compute();
})();
</script>

## How the model works

The calculator uses these assumptions, drawn from published vendor
benchmarks and a conservative interpretation:

| Assumption | Value | Source |
|---|---|---|
| Close hours per close-day per FTE | 8 | Industry norm (1 close-day = 1 FTE-day of close work) |
| Diminishing returns above 4 FTEs | yes | Closeweek is bottlenecked by the senior controller, not the team |
| Hours automatable by the agent | 30% of team close-hours | Conservative midpoint of Numeric (40%), Ramp (28%), Vic.ai (35%) published benchmarks |
| Time per repetitive exception | 12 minutes | Brex AP-automation benchmark; aligns with FloQast 2024 close survey |
| Audit-prep reduction | 25% of external-audit cost | Conservative; full reduction unlocks at year 2-3 |
| Implementation cost | $16k one-time | 80 engineering hours @ $200/hr (pilot wiring + policy review) |
| Anthropic API annual | $12k | Midpoint of $500–$2000/month depending on close volume + token usage |

**This is a back-of-envelope.** Real ROI depends on your team's
specific bottlenecks, the quality of your existing process, and your
willingness to actually act on the agent's proposals. Treat the
output as a directional indicator, not a forecast.

## Sensitivity analysis you should run

Before sharing the output with your board:

- **Halve the % automatable to 15%.** Conservative scenario. ROI
  should still be ≥80% in year 2.
- **Set audit-prep savings to 0.** Some auditors don't change their
  fees for the first year regardless of how much your evidence
  improves; budget that case.
- **Double the implementation cost.** If your team is new to MCP /
  agent-SDK work, the first 90 days will take longer than 80 hours.

## Where to go next

- [Pitch deck](pitch-deck.md) — the narrative your finance lead should paste into an internal memo
- [Total cost of ownership](total-cost-of-ownership.md) — three-year TCO vs commercial vendors
- [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md) — how the pilot pays for itself
