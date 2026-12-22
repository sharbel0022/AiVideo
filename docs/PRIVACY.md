# Privat videomaterial

## Välj var arbetet sparas

Kör studion med en datamapp utanför Git. Använd den befintliga installationens `home.txt` eller sätt `FILMSTUDIO_HOME` till en privat, skrivbar lokal katalog. Kontrollera sökvägen före första import. Undvik en katalog som synkroniseras till en molntjänst. Studion kopierar importerade medier och kan skapa proxyfiler och miniatyrer. Originalet ligger kvar på ursprungsplatsen.

Följande material kan innehålla ansikten, röster, namn, platser eller andra uppgifter från en inspelning. Behandla det som privat även när ett jobb har avbrutits.

| Plats | Exempel |
| --- | --- |
| `data` i datamappen | Databas, projektversioner, jobbparametrar, mediekopior och lokala budgetreservationer |
| `exports` i datamappen | Referensbilder, kontaktkartor, regi- och analysfiler, jämförelsefilmer, ljud och exporter |
| `cache`, `logs` och `reports` | Arbetsmaterial, bearbetade segment, återanvändbara regiplaner och diagnostik |
| Codex och operativsystemets temporära mappar | Kortlivat arbetsmaterial, eventuella filer efter processavbrott samt bilder sparade av Codex i `generated_images` |

Att rensa renderingscache tar inte bort alla mediekopior. Stäng studion innan du flyttar eller säkerhetskopierar en datamapp. Behåll databasen och mediefilerna tillsammans. Skydda mappen med operativsystemets kontobehörigheter. Lokal lagring innebär ingen särskild kryptering i appen.

## När lämnar data datorn?

| Funktion | Extern överföring |
| --- | --- |
| Import, videoanalys, mätning, jämförelse och lokal mall | Ingen extern modellbegäran. På en installerad dator kan `.\start.cmd --offline` användas |
| Codex eller betalt API med bara en filmidé | Instruktionen, fast regiprompt och utdataformat |
| Regi eller kontroll med vald analys | Dessutom den granskade JPEG-kontaktkartan, bildmått, bildfrekvens, intervall och tidskoder. Jämförelsebilder kan visa både original och resultat |
| Bildprov med Codex | Fast beskrivning av en röd sfär. En senare referensgenerering använder den valda texten |
| Fristående `astra_intro` | `plan --send-sheet` skickar nio provrutor i en karta. `concept --paid-api` skickar en vald bild och text för separat debiterbar redigering |
| Installation och reparation | Verktyg och modeller kan behöva hämtas från leverantörernas servrar |

En kontaktkarta kan innehålla känslig information. Kontrollera varje ruta och läs instruktionen innan du väljer att dela. Avbryt om uppgifter behöver maskeras. För ett helt lokalt flöde väljer du den lokala mallen och lokala bildverktyg. En extern modell ersätts aldrig automatiskt efter ett fel.

Webbappens regijobb tar inte med ljud, originalvideofil, lokala sökvägar, projekt-id eller fullständig analysrapport i modellunderlaget. Den godkända kartans kontrollsumma jämförs med den lokala analysens innan jobbet skickas. Rutor och synlig text i inspelningen behandlas som material. Modellen får inga behörigheter att styra studions rendering eller tolka filnamn som kommandon. Granska trots det alla förslag. En genererad text kan vara felaktig.

## Konto och drift

- Codex använder sin befintliga ChatGPT-inloggning. Studion kontrollerar inloggningssätt via CLI, läser inga autentiseringsfiler och automatiserar ingen webbinloggning. Webbjobbet skickar inga API-nycklar vidare till Codex. `--ephemeral` begränsar lokalt sessionssparande. CLI och tjänsten kan ha ytterligare systeminstruktioner, diagnostik och egen databehandling.
- Betalt läge kräver explicita serverinställningar och godkännande för varje körning. Skriv aldrig en nyckel i filmidén, en projektfil, en URL, en skärmbild eller en felrapport. `store=false` är ingen garanti för noll lagring. Se [OpenAI om API-data](https://developers.openai.com/api/docs/guides/your-data) och [pris- och budgetvillkoren i studion](ASTRA_INTEGRATION.md).
- **Avbryt** stoppar det lokala jobbet. En begäran som redan nått leverantören kan fortfarande förbruka kvot eller pengar. Kontrollera användningen innan du skapar ett nytt jobb.
- Servern är avsedd för loopback på en egen dator. Håll den privat. Offlineläget blockerar extern regi och begränsar Python-processernas nätverk. Det är ingen verifierad nätisolering av varje DLL eller externt program.

## Publicera bara granskad kod

Lägg till filer med explicita sökvägar. Kontrollera `git status --short`, `git diff --cached --name-status` och `git diff --cached` före publicering. Granska också byggda webbpaket. En ignoreringsregel skyddar inte redan spårade filer. Inga privata rapporter, medier, nycklar, databaser, inställningar eller vikter hör hemma i Git. Använd syntetiska testbilder i regressionsprov.
