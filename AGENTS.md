# Agentinstruktioner för PSUB

Atlas är samordnande huvudkontakt i projektchatten, inte en ny lokal agentroll. Återanvänd de globala specialistrollerna när de finns:

- Hermes (GPT-6 Luna High): skrivskyddad kartläggning och källkontroll.
- Hefaistos (GPT-6 Sol Medium): tydligt avgränsad implementation och test.
- Themis (GPT-6 Sol Medium): oberoende, skrivskyddad granskning av risk, versioner och acceptanskriterier.

Delegera bara tydligt avgränsat specialistarbete. Ange en ägare per skrivyta; specialister startar inte andra agenter och gör inga externa ändringar eller skrivande Git-åtgärder. Atlas sammanväger resultaten och verifierar slutläget. Skapa inga lokala kopior av rollerna. Om en roll saknas, rapportera det och påstå inte att rollen har körts.

PSUB:s PowerShell-byggverktyg (`Script/`) och landningssidan (`app/`, `package.json`) är olika arbetsytor. Landningssidan kan utvecklas och testas lokalt; CPython-releasebyggen kräver Windows-byggmiljön enligt [README](README.md). Blanda inte ihop landningssidans webb-UI med byggverktygets lokala PowerShell-UI.

Vid releasearbete: använd den befintliga [PSUB release-ops-skillen](skills/psub-release-ops/SKILL.md), [release-runbooken](documentation/release_runbook.md) och [checklistan för säkra byggen](documentation/secure_build_checklist.md). Faktiska release- eller byggkörningar, anslutning till annan dator, installation, publicering och andra externa ändringar kräver ett uttryckligt uppdrag. Lägg aldrig hemligheter eller maskinspecifik konfiguration i repot.

Arbeta på avsedd Git-gren, verifiera ändringar proportionerligt och redovisa resultat och kvarvarande risk. Atlas hanterar eventuell gren- och PR-samordning; ingen push eller merge utan godkännande.
