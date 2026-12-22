# Felsökning i Windows

## Start och arbetsmapp

Kör `.\start.cmd` i kodmappen. Vid omstart används den aktiva instansen för den valda datamappen. Kontrollera adressen i terminalen. En annan instans kan redan ha port 8765. Spara alltid öppna projekt innan du kör `.\start.cmd --stop`. Kommandot gäller bara den valda datamappen.

- **Rätt projekt saknas**. Kontrollera först `FILMSTUDIO_HOME`, sedan `home.txt` och den befintliga installationen i kodmappen. En ny standardinstallation finns i `%LOCALAPPDATA%\Filmverkstan`. Använd samma datamapp som när medierna importerades. En JSON-fil ensam innehåller inga videofiler.
- **Skrivfel i Dokument eller för långa filnamn**. Välj en kort privat skrivbar datamapp utanför Git. Flytta stängda projekt med databas, medier och exportkatalog. Behåll fungerande kopia, modellfiler och eventuella återanvända Python-miljöer. Cache för regiplaner använder korta tillfälliga namn.
- **Installationen är ofullständig**. Kör `.\start.cmd --doctor` för diagnostik. Efter säkerhetskopia och stängning kan `.\start.cmd --repair` hämta saknade komponenter och köra modellprov. `--test` kan skriva om demo och rapporter. Använd separat datamapp för omprov.

## AI-regi

Kontrollera `codex --version`, `codex login status` och `codex exec --help` i samma miljö som startaren. Använd officiell ChatGPT-inloggning. Om Codex är upptaget eller versionskontrollen tar för lång tid, välj lokal mall eller öppna regiläget igen. Offline blockerar externa jobb. Ett godkänt bildprov gäller den provade CLI-versionen. Vid fel kan du importera referensen som vanlig bild.

API är avstängt från början. Vid ett avbrutet externt jobb kan leverantören redan ha tagit emot instruktionen. Kontrollera förbrukning och tidigare resultat före ett nytt godkännande. Läs [regi och kostnader](ASTRA_INTEGRATION.md). Klistra aldrig in nycklar eller terminalutskrifter med privata uppgifter i ett ärende.

## Bild, ljud och minne

- **Ansikte eller pose saknas**. Följ [modellkontrollen](QUALITY_CONTROL.md). Svagt ljus, skymning, sidoprofil och rörelse kan ge falska eller uteblivna boxar. Markera då manuellt och kontrollera resultatet med normal uppspelning.
- **IDENTITY LOCK stoppar exporten**. Se till att minst en skyddad region är synlig på varje bildruta, även efter inzoomning. Dela tomma tagningar från personsekvenser. Kontrollera felrutan, maskinterpolation och vilken tid i originalet som används.
- **Plagget glider**. Använd en referens med samma pose, utsnitt och bildnummer. Flytta en nyckelbild närmare handpassagen. Färgning används där texturen tappar stöd. Kontrollera även nästa tagning.
- **Kanten flimrar**. Korrigera personmask och föremål framför personen. Minska marginalen, justera mjukheten och kontrollera en hel rörelse. Stäng av kameraföljning när bakgrundsdriften beror på förgrundens rörelse.
- **Ljudmått saknas**. Ett tyst eller ersatt ljudspår ger ingen tillförlitlig korrelation. Välj samma originalsekvens utan tillagda musikspår. Kontrollera bild- och ljudlängd efter export.
- **CUDA-minnet räcker inte**. Stäng andra GPU-jobb. Använd ett kort prov och låt kön köra en tung modell i taget. Kontrollera ledigt systemminne och disk. Korta fönster eller mindre profil används vid vissa minnesfel. Kontrollera aktuell modellstorlek i mätvärdena. Höjd exportstorlek ökar inte modellens upplösning.

## Återställning

Behåll föregående programversion och en kopia av den stängda datamappen. Växla tillbaka genom att starta den versionen med motsvarande datamapp. Ändra aldrig SQLite-filer under körning. Spara en ny projektversion innan en korrigering som ersätter masker. Se [integritet](PRIVACY.md) innan du delar ett felunderlag.
