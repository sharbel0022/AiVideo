# Bildkedjan i Filmverkstan

## Börja med två sekunder

1. Kontrollera rotation, tid och bildutsnitt efter import. Använd spelaren för att välja inpunkt. Projektet har en egen bildfrekvens på 24, 25 eller 30 bilder/s. Maskernas rutor räknas från noll i tagningen.
2. Välj **Masker**. Markera personen och plagget var för sig. Lägg separata skydd över ansikte, hår, händer, hud och föremål som ligger framför kroppen. Måla in fingrar, öron och skägg där det behövs. **IDENTITY LOCK** skyddar det markerade området. Kontrollera täckningen när motivet vänder sig eller går ur bild.
3. Använd SAM 2.1 för konturer eller optiskt flöde för lokala rörelser. Kontrollera riskrutor och sätt nya nyckelrutor vid snabba förändringar. Spara versionen innan du ersätter en spårning.
4. Välj miljöbild eller film. För en rörlig kamera kan du prova **Följ kamerarörelse**. För en färdigrenderad Blender-scen med egen matchad kamera bör funktionen vara avstängd.
5. Koppla granskade plaggbilder till samma pose, utsnitt och bildruta under klädverktygen. Lägg en ny referens strax före eller efter en svår vändning. Välj vid behov genererad plaggvideo eller snabbfärg som reserv där rörelsepassningen blir osäker.
6. Rendera provet. Kontrollera konturen mot bakgrunden, kragen, knappar och handpassager både stegvis och vid normal hastighet. Flytta texten i tid om skyddet skymmer den. Granska sedan hela klippet.

## Masker och nyckelbilder

| Lager i projekt-JSON | Användning |
| --- | --- |
| `person` | Förgrund som hålls kvar vid miljöbyte. |
| `background` | Valfri avgränsning av ytan för miljöbyte. Personmasken har företräde. |
| `garment` | Tillåten plaggyta, med marginal och mjukhet. |
| `face`, `hair`, `hands`, `skin` | Individuellt redigerbara delar av identitetsskyddet. |
| `foreground_objects` | Exempelvis glasögon, en stolskant eller ett föremål framför plagget. |
| `protect` | Fritt extra skydd och kompatibilitet med äldre projekt. |

Koordinater ligger i intervallet 0–1 i den roterade källbilden före kamerarörelse och beskärning. Likadana ritkommandon interpoleras punktvis. Olika konturer interpoleras via signerade avståndsfält med förflyttning mellan tyngdpunkterna. Utanför nyckelintervallet hålls närmaste markering kvar. Ny positiv markering på en ruta ersätter det lagrets tidigare form. En ensam suddning utgår från föregående positiva markering.

OpenCV följer punkter med pyramidbaserat Lucas–Kanade-flöde, kontroll i motsatt riktning och robust skattad rotation, skala och förflyttning. Välj spårning mot en tidigare eller senare ruta. Befintliga positiva nycklar återstartar spårningen på sitt lager och negativa korrigeringar klipper den aktuella formen. En tidigare sparad spårningspolygon räknas också som en nyckel. Rensa oönskade nycklar före en ny spårning.

SAM arbetar i båda riktningarna inom ett fönster på upp till 33 rutor och överför konturen till nästa fönster. Vid särskilt rapporterad minnesbrist startar en ny process med högst 17 och därefter 9 rutor. En ännu kortare misslyckad körning stoppas. Kontrollera särskilt tunna hårstrån och små hål när en segmentering förenklats till polygoner.

## Komposition och IDENTITY LOCK

`edit.identityLock` är ett frivilligt booleskt fält i projektformat 1. Skyddsytan är unionen av de sex skyddslagren. I strikt läge måste minst en skyddad pixel synas i varje utgående ruta. Annars stoppas exporten med en anvisning om kontroll. Dela tagningen där personen lämnar bild.

Renderaren avkodar originalet i presentationsordning. Bildstorlek, rotering, eventuell HDR-tonmappning, hastighetskurva, digital kamera och valt utsnitt bestämmer den källbild som går att jämföra. Miljö och kläder kombineras med maskerna. Därefter följer extra bildlager, effekter, digital kamera, toning, övergång och eventuell undertext. I strikt läge ritar libass texten på en separat yta. Renderaren kopierar till sist originalets motsvarande BGR-pixlar tillbaka över alla ändringar. En kontroll av största absoluta kanalskillnad avbryter vid varje avvikelse innan bilden skickas till FFmpeg.

`maxProtectedDifference` avser denna kontroll för låsta scener och den äldre kontrollen under kompositionen för olåsta scener. `protectedPixels` räknar pixelpositioner över samtliga rutor. Noll skillnad säger inget om masken ligger rätt. En beskärning, omskalning eller avkodning kan redan ha ändrat storlek och färger jämfört med telefonens originalfil. Färgomvandling till YUV 4:2:0 och H.264 ändrar normalt pixelvärden.

Vid strikt miljöbyte styr lokal luminans hur den mjuka övergången följer ljusa och mörka kanter. Områden med låg kontrast behåller större delen av den valda mjukheten. Kantspill kan dämpas genom lokal avmättning. Skuggan är en förskjuten mjuk silhuett. Justera kontakt med stol, golv och bänk manuellt vid behov.

## Rörelse, plagg och flera lager

- `edit.followCamera` är avstängd från början. Vid aktivering följs bakgrundspunkter relativt den första rutan. En robust tvådimensionell passning styr en bild eller film med en försiktig extra horisontell förskjutning mot golvet. Vid svaga punkter, stora hopp eller osäker passning visas miljön i sitt vanliga läge. Stora rörelser kan visa speglade kantpixlar eller ge hopp. Golvet är en uppskattning. För fysisk parallax, speglingar och linsförvrängning behövs en matchad tredimensionell rendering.
- `edit.garmentGuides` innehåller högst åtta objekt med `assetId` och `frame`. Granskade stillbilder ska visa motsvarande pose. Två omgivande referenser kan vara aktiva samtidigt. Optiskt flöde och kontroll av återprojektion styr lokala veck och underkänner skymda områden. Tidsvikter dämpar övergångar. Utanför första och sista nyckeln används närmaste referens. Omatchade områden använder underliggande plaggvideo, snabbfärg eller original. En lös produktbild behöver först passas in i en redigerad källruta.
- VACE använder mindre överlappande fönster och valfri första referens. Fyra överlappande bilder blandas vid skarven. Modellens faktiska bildyta syns i genereringsjobbets mätvärden. Exportens mått kan vara större. Lägg tillbaka resultatet som plagg på originalet och använd IDENTITY LOCK vid slutexport.
- `edit.overlays` innehåller högst fyra bild- eller videolager i ritordning. Varje post använder `assetId`, `x`, `y`, `width`, `height` och `opacity` i intervallet 0–1, med positiva mått. Lagret täcker sin rektangel, spelas från start och håller sista bilden. Ljud hanteras separat. Alla lagerbilder och plaggreferenser måste ingå i tagningens `referenceIds`.

## Kodning, kvalitetskontroll och återhämtning

Studion använder lokala tvåsekunderssegment. Kontrollsummor för medier, inställningar, ritkommandon, text och renderarkod ingår i cachens nyckel. Efter avbrott kan färdiga, verifierade segment återanvändas. Misslyckad NVENC-kodning kan leda till en ny sammanhängande kodning med libx264.

Efter kodning av en låst scen mäts upp till 65 536 skyddade positioner per bildruta. Förväntad luminans beräknas i Rec.709 med begränsat omfång och jämförs med den avkodade Y-kanalen. Om någon rutas medelabsolutfel överstiger 3 nivåer provas finare kodning för just det segmentet. Högst tre lokala kvalitetsförsök görs med CQ eller CRF 17, 13 och 9. Versionen med lägst fel i den sämsta rutan behålls. Detta omprov anropar ingen modell eller extern tjänst.

`lockedSegments`, `qualityRetries` och `worstProtectedFrameLumaMAE` beskriver omfattning och uppmätt fel. `qualityFindings` visar de första 200 berörda segmenten med försök, vald kvalitetsinställning och kvarstående bildrutor från noll i filmens tidslinje. `qualityFindingsTotal` räknar samtliga berörda segment. Kontrollera andra visuella problem enligt [kvalitetskontrollen](QUALITY_CONTROL.md). Ett lågt kodningsfel bedömer varken realism eller korrekt handanatomi.

## Reproducerbara prov

Använd den installerade apptolken och en separat datamapp med FFmpeg och ffprobe. Kör följande från projektmappen.

```powershell
& "$env:FILMSTUDIO_HOME\runtime\app\Scripts\python.exe" -m pytest -q tests/test_identity.py tests/test_render.py tests/test_render_evidence.py tests/test_reference.py tests/test_install.py
```

De nya proven använder syntetiska motiv och kontrollerar bland annat utgående BGR-data, text, kamera, maskkorrigeringar, lager, referenser, segmentval och återanvändning. Ett prov sänker enbart i testprocessen toleransen till noll för att driva samtliga kodningsförsök. Minnesfel simuleras. Faktisk GPU-belastning, verklig hårfriläggning och långa rörliga tagningar behöver egna mätningar. Det äldre jämförelseprovet för VACE kräver de lokala, tecknade demofilerna.
