# Agentinstruktioner för PSUB

Atlas är samordnande huvudkontakt i projektchatten, inte en ny lokal agentroll. Återanvänd de globala specialistrollerna när de finns:

- Hermes (GPT-6 Luna High): skrivskyddad kartläggning och källkontroll.
- Hefaistos (GPT-6 Sol Medium): tydligt avgränsad implementation och test.
- Themis (GPT-6 Sol Medium): oberoende, skrivskyddad granskning av risk, versioner och acceptanskriterier.

Delegera bara tydligt avgränsat specialistarbete. Ange en ägare per skrivyta; specialister startar inte andra agenter och gör inga externa ändringar eller skrivande Git-åtgärder. Atlas sammanväger resultaten och verifierar slutläget. Skapa inga lokala kopior av rollerna. Om en roll saknas, rapportera det och påstå inte att rollen har körts.

PSUB:s PowerShell-byggverktyg (`Script/`) och landningssidan (`app/`, `package.json`) är olika arbetsytor. Landningssidan kan utvecklas och testas lokalt; CPython-releasebyggen kräver Windows-byggmiljön enligt [README](README.md). Blanda inte ihop landningssidans webb-UI med byggverktygets lokala PowerShell-UI.

## Bindande arkitekturbeslut

- PSUB är öppen källkod och GitHub-repot är publikt.
- Interna operatörer och kollegor bygger Python-installatörer i GitHub Actions. Bygg, godkännanden, hämtning och verifiering ska fungera utan AWS.
- Bevara bygg- och releasegrindarna, de oföränderliga godkännandeunderlagen och den krypterade artefakthämtningen. Behåll dekrypteringsnycklar och okrypterade installerare, loggar och bevis i godkänd privat hantering.
- AWS S3 i Stockholm (`eu-north-1`) är avsett enbart för framtida kommersiell distribution. PSUB4-D:s syntetiska S3-pilot är vilande och utgör referensmaterial.
- Kommersiella kunder köper färdigbyggda, verifierade och signerade installerare genom distributionskanalen. Kundens köp och hämtning kräver ingen tillgång till GitHub Actions.

Implementationen är pausad tills användaren ger ett nytt uttryckligt uppdrag. Läs [överlämningen](HANDOVER.md) och [PSUB4-planen](documentation/PSUB4-IMPLEMENTATION-PLAN.md) för aktuellt läge.

## Arbetsregler

Vid releasearbete: använd den befintliga [PSUB release-ops-skillen](skills/psub-release-ops/SKILL.md), [release-runbooken](documentation/release_runbook.md) och [checklistan för säkra byggen](documentation/secure_build_checklist.md). Faktiska release- eller byggkörningar, anslutning till annan dator, installation, publicering och andra externa ändringar kräver ett uttryckligt uppdrag. Lägg aldrig hemligheter eller maskinspecifik konfiguration i repot.

Arbeta på avsedd Git-gren, verifiera ändringar proportionerligt och redovisa resultat och kvarvarande risk. Atlas hanterar eventuell gren- och PR-samordning; ingen push eller merge utan godkännande.
