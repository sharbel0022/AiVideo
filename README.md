# Filmverkstan

Lokal videostudio för Windows 11 x64. Starta från den här mappen i PowerShell eller dubbelklicka på start.cmd.

```powershell
.\start.cmd
```

Vid vanlig start används den installerade miljön och alla färdiga medier direkt. Standardadressen är http://127.0.0.1:8765. Om porten är upptagen väljer studion en annan ledig port och visar adressen i terminalen. En andra start pekar på samma instans. Stäng via Ctrl+C i startfönstret eller använd ` .\start.cmd --stop`.

[Demofilm](sample/movie.mp4) · [Före och efter](sample/comparison.mp4) · [Testresultat](STATUS.md)

Första installationen behöver internet för verktyg och cirka 41,7 GB modellfiler. Nya installationer använder `%LOCALAPPDATA%\Filmverkstan`. Befintlig data i programkatalogen och lokala `home.txt` respekteras. `FILMSTUDIO_HOME` har högst prioritet. Använd en privat mapp utanför Git. Starta en installerad studio med `.\start.cmd --offline` för att spärra externa regijobb.

## Filmverkstan 1.1

1. Importera ett klipp. Studion köar en lokal analys med tidskodade referenser. Öppna **AI-regi** och granska materialet. Välj en ren lokal mall, Codex med ChatGPT eller ett separat, normalt avstängt API. Varje extern överföring behöver godkännas.
2. Granska skyddsförslagen och korrigera maskerna. Aktivera **IDENTITY LOCK**. Koppla miljö och vid behov flera redigerade plaggbilder med samma utsnitt och pose som respektive originalruta. Förhandsvisa två sekunder.
3. I **Kvalitet** väljer du original, rätt inpunkt och motsvarande redigerat klipp. Kontrollera markerade rutor och jämförelsefilmen. Exportera efter granskning. Preview, Balanced och Cinema väljer provlängd eller exportstorlek. En större export ger inte fler ursprungliga bilddetaljer.

[Regi och kostnader](docs/ASTRA_INTEGRATION.md) · [Bildkedja](docs/VIDEO_PIPELINE.md) · [Kvalitet](docs/QUALITY_CONTROL.md) · [Integritet](docs/PRIVACY.md) · [Metodval](docs/RESEARCH.md) · [Felsökning](docs/TROUBLESHOOTING.md)

![Nyckeln till slottet](sample/contact.jpg)

## Börja med demon

Välj **Spela film** för hela *Nyckeln till slottet* eller **Öppna i studion** för de tre tagningarna. Den färdiga MP4-filen, originalet, jämförelseklippen, projektfilen och undertexterna ligger under datamappens `exports/demo/`. Öppna **Testrapport** på startsidan. [Metod och visuella begränsningar](docs/DEMO.md) förklarar hur de olika modellerna kombinerades.

## Din första mobilfilm

1. Välj **Redigera min video**. Importera MP4, MOV eller WebM. Studion kopierar källan och skapar vid behov en proxy. Kontrollera rotation och varning om HDR. Börja med två sekunder.
2. Sätt in- och utpunkt. Välj **Masker** och markera personen med ruta eller positiva och negativa klick. Markera plagget separat. Lägg ett skydd över ansikte, hår, händer och objekt framför kroppen. Spåra med SAM eller optiskt flöde. Korrigera felaktiga rutor med penseln. En ny markering på en annan bildruta är en nyckelbild.
3. Välj en importerad bild eller film till miljö. En egen miljö kan skapas i **Skapa** med bild från text. Välj färg för en snabb tonändring. Gör ett bildprov och granska kanterna innan längre körning.
4. För ett annat snitt, spara första bildrutan med spelarens kamera. Använd bilden i **Skapa** som referens för FLUX och beskriv rocken. Granska den redigerade bilden. Välj en version med samma utsnitt och pose som källans första bildruta. Välj sedan **Generativt plaggbyte** med den godkända referensen och justera marginalen. Med enbart VACE kan resultatet stanna vid en färgändring. Skyddsmasken har företräde. Titta extra på handpassager.
5. Jämför före och efter och granska flera bildrutor. Spela upp en renderad förhandsvisning för att se effekter, masker och ljud tillsammans. Råspelaren visar källan och dina markeringar.
6. Under **Ljud** och **Text** kan du använda originalets ljud, importera musik och röst, läsa in berättarröst och transkribera. Läs korrektur innan export. Välj MP4, bildformat, storlek och fps. Du kan hämta filen eller öppna mappen. 1080p är uppskalning när modellens bildyta är mindre.

## Berättelse och projekt

I **Skapa från berättelse** skriver du idén, väljer språk och längd och granskar Qwens svar. Lås scener du vill behålla. Det är viktigt att kontrollera namn, svenska formuleringar och kontinuitet. Du kan importera ett [Astra-manus](docs/ASTRA.md) som ett separat projekt. Projekt-JSON lagrar id:n och tidslinje, medan filerna ligger kvar lokalt. Kopiera alltid mediet tillsammans med projektet vid säkerhetskopiering.

## Installation på ytterligare en dator

Kopiera källmappen inklusive dist, låsfiler, workflows och start.cmd. Uteslut home.txt för att skapa en ny installation. Lägg den i en skrivbar lokal katalog med kort sökväg. Välj vid behov en annan datamapp med en enda rad i home.txt eller `$env:FILMSTUDIO_HOME='D:\Filmverkstan'` före start. Variabeln har företräde. Använd inte samma datamapp för samtidiga versioner.

Startaren använder Windows PowerShell 5.1, en verifierad portabel uv och CPython 3.12.12. React levereras byggt i dist. Ingen separat installation av Node, Git eller Python krävs för användning. Verktyg och vikter installeras med låsta adresser. Systemet använder kompatibla data under LocalStudio skrivskyddat när de finns. Den isolerade CUDA-tolken på den här datorn återanvänds därifrån. Behåll den tidigare installationen. Modellpaket A–F omfattar tillsammans 41,70 GB. Tillkommer verktyg, Python, CUDA-miljö, tillfälliga filer och minst 19 GiB reserverat. Ha god marginal för projekt och export. Automatisk installation från en helt tom dator återstår att prova.

## Underhåll och vanliga fel

| Kommando | Funktion |
| --- | --- |
| `.\start.cmd --doctor` | Rapportera aktiv miljö och kör verkliga CUDA-prov. |
| `.\start.cmd --offline` | Starta en installerad studio med offlineflaggor och lokal spärr i Python. |
| `.\start.cmd --repair` | Kontrollera verktyg och vikter, hämta trasiga filer och prova saknade funktioner. |
| `.\start.cmd --test` | Kör om genereringsproven och Python-testerna. Det kan ta lång tid och ersätter appens egna demofiler. Använd separat datarot för att bevara tidigare demoversion. |
| `.\start.cmd --stop` | Avsluta endast den här datamappens instans. |

- Vid avbrott i hämtning sparas .part och revisionsuppgift. Starta igen eller kör reparation. Hastigheten visas för pågående modellfil. Om en filserver nekar återupptagning hämtas den filen från början.
- Om en modell stannar på grund av lite RAM, spara annat arbete och frigör minne. Prova först ett kortare klipp med mindre bildyta. Om ett jobb avbrutits använder det färdiga, matchande segment när du återupptar det.
- Ingen nätanslutning behövs vid normal användning. Fullständig isolering av all inbyggd maskinkod har inte verifierats. Loggar ligger under logs. Dela inte loggar, lokala inställningar eller projekt offentligt utan granskning.
- För flytt, stäng studion. Kopiera data, modeller, exports och reports till ny rot. Ange den med home.txt. Låt startaren bygga om Python-miljön om sökvägen ändras. Kontrollera gamla projekt innan du tar bort någon tidigare kopia.
- Uppdatering görs uttryckligen genom en ny versionsmapp och separat kopia av data. Behåll fungerande katalog och home.txt som återgång. Automatisk versionsuppdatering saknas.
- Avinstallera genom att stänga och säkerhetskopiera data, exports, modeller och rapporter. Ta sedan bara bort studions egna programkataloger och regenererbar cache. Lämna återanvända installationer ifred.

## Utveckling och bevis

Projektformatet ligger i project.schema.json. Pythonberoenden ligger i requirements.lock och gpu.lock. Modellerna finns i models.lock.json. UI-källor och npm-lås finns i ui. Vid utveckling kan UI byggas om där med npm ci och npm run build. I den installerade miljön körs enhetstester med `runtime\app\Scripts\python.exe -m pytest tests`. Ytterligare prov finns i ui/browser_qa.py, offline_demo.py och server_verify.py.

Läs [funktionsmatrisen](docs/FEATURES.md), [licenserna](docs/LICENSES.md) och [senaste status](STATUS.md).
