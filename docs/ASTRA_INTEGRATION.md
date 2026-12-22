# AI-regi med Filmverkstan

Öppna **AI-regi**. Skriv filmidén och välj en video för en plan som bygger på en inspelning. Lämna videovalet tomt för en ren manusidé. Börja gärna med **Testa 2 s** vid en vald inpunkt. Välj analysen innan du skickar något. I **Kvalitet** ger en jämförelse mellan original och resultat i stället bildpar för granskning.

| Läge | Bearbetning | Krav |
| --- | --- | --- |
| Codex · ChatGPT | `gpt-6.3-astra` i en ny, kortlivad lokal CLI-process som använder OpenAI | Inloggad Codex CLI, tillgänglig kvot och godkänd överföring |
| OpenAI API | `gpt-6.3-astra` via Responses API, en begäran per nytt jobb | Avstängt från början. Kräver backendinställningar, budget och godkännande |
| Offline · Lokal mall | Regelstyrd klippmall och kontrollista | Ingen nyckel. Ingen visuell modellbedömning. Lokala motorer kan fortfarande väljas i studion |

**Öppna som nytt projekt** skapar en redigerbar kopia. Kontrollera varje klipp före export. Originalscener återanvänder källans medie-id, absoluta inpunkt och normalt uppspelningstempo. Kameraförslag finns kvar i planen. Kameran låses på originaltagningar så att ett förslag inte flyttar personen vid import. Nya miljöbilder är manusposter som behöver eget material. Dialog och berättarröst i manus skapar inga talfiler.

## Vad som provats

På Windows med Codex CLI 0.177.3 den 22 december 2026 rapporterade `codex login status` ChatGPT. En lokal App Server listade `gpt-6.3-astra` med text, bild och ljud. En riktig körning med en syntetisk blå provbild gav en schemavaliderad regiplan. Ett separat syntetiskt bildprov gav en röd sfär. Versionen gav ingen särskild händelse för bildverktyget i JSONL. Den första tolkningen av händelserna misslyckades därför. Den korrigerade läsaren verifierade den färdiga bilden från samma körning.

Status i studion kontrollerar CLI, nödvändiga flaggor och inloggningssätt. Den säger inget om kvarvarande kvot, aktuell modellbehörighet eller bildkvalitet på privat material. Betalt API och åtkomst till bildmodeller på användarens API-konto har enbart prövats med simulerade svar.

## Så körs Codex

`astra_intro/director.py` använder modellnamnet och projektmallen i `astra_intro/intro.py`. Den befintliga fristående [kommandokedjan](../astra_intro/README.md) finns kvar. Webbjobbet får ett strikt schema för storyboard, scenkällor, kostym, ljus, kamera, ljud, övergångar, titlar, risker och förbättringsförslag. Programmet väljer själv filnamn och medie-id.

`astra_intro/providers.py` startar en argumentlista med fast kommandostruktur och matar instruktionen via standardindata. Följande visar huvudflaggorna för en bildanalys. Koden stänger dessutom av verktyg och laddar endast nödvändiga miljövariabler.

```powershell
codex exec --model gpt-6.3-astra --sandbox read-only --ephemeral --ignore-user-config `
  --skip-git-repo-check --image sheet.jpg --output-schema schema.json `
  --output-last-message result.json -
```

Varje körning arbetar i en ny temporär mapp. Utan video utelämnas `--image`. Efteråt valideras svaret och klipptiderna. En tom plan, ogiltig JSON, okänd struktur och en originalscen utanför intervallet avvisas. Den lokala kön avbryter jobb. Vid osäkert utfall behöver man kontrollera förbrukningen innan man godkänner ett nytt jobb.

| Fil i jobbets exportmapp | Innehåll |
| --- | --- |
| `analysis.json` | Tekniskt underlag, kontinuitet, risker och källa för bedömningen |
| `scene_plan.json` | Hela planen med manus och scenlista |
| `wardrobe_plan.json` | Plagg och tider per scen |
| `lighting_plan.json` | Ljusförslag per scen |
| `camera_plan.json` | Kameraförslag per scen |
| `quality_plan.json` | Kontrollista eller visuell granskning samt förbättringsförslag |

## Bildreferenser

Öppna **Referensbild med Codex**. Godkänn först det syntetiska funktionsprovet, som använder Codex-kvot. Studion kräver en slutförd körning, en ny avkodningsbar PNG i just den trådens bildmapp, en röd mitt och ljus bakgrund. Efter godkänt prov kan en textinstruktion skapa en referens. Versionsbyte kräver nytt prov. En utebliven bild ger inget automatiskt återförsök. För manuell import sparar du en egen bild lokalt och väljer **Importera media**. Kontrollera geometri och pose innan du använder den.

[OpenAI beskriver bildverktyget i Codex](https://learn.chatgpt.com/docs/image-generation). Den interna bildmodellen väljs av tjänsten. [Bild-API:t](https://developers.openai.com/api/docs/guides/image-generation) dokumenterar `gpt-image-2.5-sunburst` för noggrann redigering och `gpt-image-2.5-flare` för snabbare bildprov. Det fristående betalda kommandot `concept --paid-api` väljer Sunburst och accepterar nu `--fast` för Flare. Kommandot ligger utanför webbappens budget. Använd det bara med ett separat uttryckligt beslut om ett betalt bildprov. Webbappens betalda regiläge använder inga bildgenereringsverktyg.

## Betalt regiläge

Allt i detta avsnitt är valfritt. Undvik att lägga nycklar eller belopp i källkod. En operatör behöver kontrollera den aktuella [prislistan](https://developers.openai.com/api/docs/pricing) och tillgången till [Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) innan läget aktiveras.

| Backendvariabel | Krav |
| --- | --- |
| `FILMSTUDIO_API` | `1` |
| `OPENAI_API_KEY` | Tillgänglig för backend, aldrig i klienten |
| `FILMSTUDIO_PRICE_ACCEPTED` | `2026-12-22` eller senare kontrolldatum (ÅÅÅÅ-MM-DD). Bekräfta först att priserna nedan fortfarande gäller. Efter 30 dagar krävs ny priskontroll |
| `FILMSTUDIO_PROJECT_USD` | Budget i USD för varje projekt-id, minst 1, högst två decimaler med punkt |
| `FILMSTUDIO_MAX_CALLS` | 1–9 999 anrop per projekt-id |

Välj ett separat tak per körning i studion. Reservationen är **1 USD per nytt anrop**. Den 22 december 2026 kostade standardnivån för kort kontext 8 USD per miljon indatatoken och 40 USD per miljon utdatatoken. För marginal räknar vi all indata till priset för 12 timmars cacheskrivning, 20 USD per miljon. Kalkylen använder 32 000 indatatoken och högst 8 000 utdatatoken. Det ger 0,96 USD avrundat uppåt. Vi begränsar instruktion och schema till 24 000 byte tillsammans samt högst en JPEG med `detail=high`. Antalet indatatoken är en försiktig uppskattning. Den lokala gränsen gäller reservationerna. Kontrollera faktisk fakturering hos OpenAI vid avvikande avtal eller ändrade priser.

Reservationer sparas under `data/api-budget` med fillås före nätverksanropet. Fel, avbrott och oklara svar ligger kvar i budgeten. Studion gör inga automatiska försök efter ett avbrott. Identiska validerade planer för samma projekt, källa, underlag, läge och instruktion kan återanvändas ur `cache/directions` utan nytt anrop. Undvik att kopiera projekt för att fortsätta ett arbete med gemensamt kostnadstak. En ny kopia får ett eget id och egen budget.

## Tekniska val och källor

- [Codex i icke-interaktivt läge](https://learn.chatgpt.com/docs/non-interactive-mode) och [CLI-flaggorna](https://learn.chatgpt.com/docs/developer-commands) passar den befintliga kön med separata processer. [Konfigurationsreferensen](https://learn.chatgpt.com/docs/config-file/config-reference) beskriver inloggningsläge och verktygsval.
- [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) ger programmatisk styrning av trådar. [App Server](https://learn.chatgpt.com/docs/app-server) passar en egen klient med händelser, modellinventering och godkännanden. Här behövs endast ett sammanhållet svar per jobb.
- [Strukturerade svar](https://developers.openai.com/api/docs/guides/structured-outputs) följs av lokal domänvalidering. [Bildindata](https://developers.openai.com/api/docs/guides/images-vision) räcker för provrutor. [Videoverktyget](https://developers.openai.com/api/docs/guides/tools-video-understanding) kan kräva videouppladdning eller leverans av ytterligare intervall. För att hålla delningen granskningsbar används bara den visade kontaktkartan i regijobbet.
- [CLI-koden för 0.177.3](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/exec/src/event_processor_with_jsonl_output.rs) beskriver JSONL-händelser i den provade versionen. Ingen sökväg i modellens svar används för att öppna bilder.

Enhetstesterna körs från projektroten med `python -m pytest -q tests/test_director.py astra_intro/test_intro.py`. De använder syntetiskt material och simulerade externa svar. Se även [integritet](PRIVACY.md).
