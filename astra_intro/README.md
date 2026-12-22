# Inryckning · Dag ett

För **AI-regi** i webbappen, se [Astra-integrationen](../docs/ASTRA_INTEGRATION.md) och [integritetsguiden](../docs/PRIVACY.md). Här beskrivs de fristående kommandona för Filmverkstan. Verktyget förbereder en privat tagning, låter Astra göra en klippplan och kan slutmontera redan framtagna videolager. Automatisk rotoskopering och generering av en rörlig uniform ingår inte i det här tillägget. En enda konceptbild är inte en videorendering.

För Windows används Filmverkstans befintliga Python och FFmpeg om de är installerade. Annars behövs Python 3.11 eller senare och FFmpeg med ffprobe och libx264 på PATH. Kör från projektroten. Använd en privat arbetsmapp utanför Git. Exemplet nedan förutsätter en egen film med konstant bildfrekvens, upp till 60 sekunder, helst med fast kamera och jämn belysning.

## Förbered lokalt

```powershell
$job = Join-Path $env:LOCALAPPDATA 'FilmverkstanPrivat\dag-01'
$src = Join-Path $env:USERPROFILE 'Videos\tagning.mp4'
.\astra_intro\start.cmd prepare "$job" "$src"
```

Välj ett nytt mappnamn för varje tagning. Kontrollera de nio tidsproven i sheet.jpg. Vid snabb rörelse kan de missa delar av tagningen. Endast prepare och compose fungerar helt lokalt.

## Regi med GPT-6.3 Astra

Kontrollera med `codex login status` att du använder din avsedda ChatGPT-inloggning och har tillgänglig kvot. Kontrollera även att installationen stöder modellen och att ingen alternativ leverantör är konfigurerad. Kommandot nedan skickar kontaktkartan med nio bilder till Codex. Ljud och originalfilm bifogas inte. Använd det bara om du vill dela de bilderna. Inga nycklar ska ligga i projektet.

```powershell
.\astra_intro\start.cmd plan "$job" --send-sheet
```

Granska plan.json. Index 0 är första bilden uppe till vänster och 8 sista nere till höger. I Filmverkstan väljer du Importera Astra-JSON, öppnar filmverkstan.json och återlänkar private-take till originalet. Projektet innehåller en tagning med kontinuitetsanteckningar. Välj kameravinkel och korrigera maskerna i studion.

## Valfritt bildprov via separat betalt API

Hoppa över detta för noll extra API-kostnad. Du kan i stället välja en befintlig lokalt sparad referensbild eller använda bildredigering i en redan tillgänglig chatt. Ett betalt prov kräver OPENAI_API_KEY i en separat processmiljö och åtkomst till båda modellerna. Kommandot skickar en vald bild och instruktioner till OpenAI Responses API och begär högst ett bildverktygsanrop. Text och bild kan båda kosta. store=false är inte en garanti om ingen datalagring. Kontrollera kostnaden efter avbrott innan du gör ett nytt försök.

```powershell
.\astra_intro\start.cmd concept "$job" --paid-api
```

Standardvalet för bildredigering är Sunburst. Lägg till `--fast` för Flare. Detta fristående kommando ligger utanför webbappens budget och kräver en egen bedömning av kostnaden.

Jämför concept.png med shotN.jpg och förkasta ändrade ansiktsdrag, felaktiga händer eller förskjutna axlar. Bilden kan ge stilvägledning även om geometrin inte är tillräckligt exakt för spårning.

## Slutmontering utan fler modellanrop

Ett alternativ till exporten i Filmverkstan är att förbereda fem synkrona MKV-lager i en egen privat undermapp layers. Källan och lagren ska ha samma bildstorlek, bildfrekvens och längd. Använd SDR och gråskaliga masker, vitt väljer det angivna området. Undvik att skapa dessa filer i repot.

| Fil | Innehåll |
|---|---|
| room.mkv | Tom, perspektivmatchad lokal |
| person.mkv | Personen inklusive det ursprungliga plagget i vitt |
| uniform.mkv | Färdig rörlig klädredigering i källans koordinater |
| cloth.mkv | Synlig del av det nya plagget i vitt |
| protect.mkv | Ansikte, hår, händer och andra områden att hämta från originalet i vitt |

```powershell
.\astra_intro\start.cmd compose "$job" "$src" "$job\layers" "$job\intro.mp4"
```

Ingen uppladdning. Programmet bevarar första ljudspåret med AAC-omkodning, kontrollerar källans identitet och avkodar hela MP4-filen. Kontrollera synk, kanter och ansikte i rörelse före användning.

## Tester

Kör `python -m unittest discover -s astra_intro -v` med jsonschema, ffmpeg och ffprobe tillgängliga. Testerna använder syntetiska färgfält och ljud, kontrollerar skyddslagrets prioritet samt validerar projektets JSON mot Filmverkstans schema. Codex och API använder simulerade svar i testet.
