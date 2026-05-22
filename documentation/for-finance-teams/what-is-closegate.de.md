---
title: Was ist closegate? — Open-Source-Policy-Gate für KI im Abschluss
description: closegate ist Open-Source-Software, die es Finanzteams ermöglicht, KI-Agenten in Abstimmung und Abschluss zu schalten — ohne HGB-/J-SOX-Kontrollen aufzugeben.
---

# Was ist closegate?

<div class="answer-box" markdown>
**closegate ist das Open-Source-Policy-Gate für KI im Finanzabschluss.** Es ermöglicht
es Ihrem Finanzteam, einen KI-Agenten vor Abstimmung, Abschluss und AP-3-Way-Match-
Workflows zu schalten — ohne die Kontrollen aufzugeben, die J-SOX, HGB, Ihr externer
Prüfer und Ihr eigenes Gewissen erfordern. Jeder zustandsändernde Tool-Aufruf läuft
durch das Gate; das Audit-Log zeichnet die wortgetreue Policy-Regel auf.
</div>

Es ist das **Policy-Gate**: der einzige Engpass, durch den jeder
zustandsändernde Tool-Aufruf läuft. Alles andere — der Matcher,
das Audit-Log, der Genehmigungs-Posteingang, die KI-Agenten —
gruppiert sich darum.

## Der 60-Sekunden-Pitch

Ihr Team verbringt die Abschlusswoche damit, dem langen Schwanz
von HB/NB-Differenzen nachzujagen: 0,18 € Bankgebühren,
Batch-Abrechnungen, die drei Nebenbuch-Zeilen mit einer
Hauptbuch-Zeile abgleichen, der gelegentliche Lieferant, der
unter der falschen Referenz gebucht hat. Software war 30 Jahre
schlecht darin, weil die Regeln teils deterministisch, teils
Ermessen sind.

LLMs sind gut im Ermessens-Teil. Aber Sie können kein generisches
LLM in die Nähe Ihres Hauptbuchs lassen — es wird selbstbewusst
Matches halluzinieren, Wesentlichkeit ignorieren und keine
Audit-Spur hinterlassen.

closegate ist das Gate, Open-Source. Sie bekommen den Burggraben.
Ihr Team baut darauf seine eigenen KI-Workflows. Ihr Prüfer
bekommt ein System, das die wortgetreue Policy-Regel bei jeder
blockierten Entscheidung aufzeichnet.

## Was ändert sich für Ihr Team

| Heute | Mit closegate |
|---|---|
| Analyst öffnet fünf Browser-Tabs, exportiert nach Excel | Agent zeigt den langen Schwanz im Posteingang mit Side-by-Side-Diff |
| "Ich glaube, das sind 0,18 € Bankgebühren" in einer Buchungs-Notiz | "Ich glaube, das sind 0,18 € Bankgebühren — siehe NB-2026-04-0042 6 Stunden später beglichen", an die Audit-Zeile angehängt |
| Wesentlichkeitsüberschreitende Matches erfordern den Controller — der Analyst muss daran denken | Wesentlichkeitsüberschreitende Matches **können nicht bestätigt werden** ohne einen anderen menschlichen Akteur — das System verweigert |
| Externe Prüfer fragen "Wie haben Sie entschieden, das zu bestätigen?" zwei Wochen nach Abschluss | Wortgetreue Policy-Regel + Akteur + Begründung sind eine Abfrage entfernt |

## Was closegate nicht ist

Es ist **kein ERP.** Es besitzt nicht Ihr Hauptbuch der Wahrheit.
Es nimmt keine Daten selbständig auf — Sie verbinden es mit Ihren
bestehenden Systemen über den
[Aufnahme-Adapter-Vertrag](../concepts/where-data-comes-from.md).

Es ist **kein SaaS-Produkt.** Sie installieren es in Ihrer eigenen
Infrastruktur.

Es ist **kein Ersatz für Ihre Prüfung.** Es ist das Substrat,
das die Prüfungs-Konversation einfacher macht.

## Wo geht es weiter

- [Tag im Leben](../case-studies/german-gmbh-controller-day.md) —
  Erzählung am typischen GmbH-Beispiel
- [Glossar](../glossary.md)
- [Das Policy-Gate](../concepts/the-policy-gate.md)
- [30/60/90 Pilot-Plan](../adoption/30-60-90-pilot-plan.md)
- [EU SaaS Starter-Policy](../policy-library/starter-policies/eu-saas.md)
