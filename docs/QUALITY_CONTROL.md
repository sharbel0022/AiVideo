# Lokal videoanalys och kvalitetskontroll

Börja med två sekunder där personen rör sig eller handen passerar ansiktet. Välj ett intervall i regiläget och granska kontaktkartan. I kvalitetskontrollen väljer du originalet först, anger inpunkten i originalet och väljer sedan det redigerade klippet. Det senare ska börja vid den första bild du vill jämföra. För en hel film med vinjetter behöver du därför exportera ut själva tagningen separat.

## Granska och korrigera

1. Kontrollera rotation, bildförhållande, klipplängd och tidskoder. Vid omklippning, hastighetsändring, annan kamerarörelse eller beskärning kan samma ögonblick eller ansikte ligga på olika platser i bildparet.
2. Öppna **Förslag till skyddsmasker** när förslag finns för en olåst tagning i originalhastighet. Lägg till förslagen, stega genom klippet och justera rutorna. Kontrollera särskilt första och sista bildrutan, snabba passager, ansiktsprofil, hår och fingrar. Konturer måste ofta ritas om manuellt.
3. Aktivera **IDENTITY LOCK** med granskade masker och rendera. Kontrollera både markeringar och den kodade filmen. Låsningen skyddar bara de pixlar masken faktiskt täcker.
4. Spela jämförelsen i normal hastighet med original till vänster och bearbetning till höger. Stega runt varje markerad tid. Lyssna även på den redigerade filmen separat. Jämförelsevideon saknar ljud.
5. Ändra mask, referens eller redigering där bilden brister. Behåll föregående jobb för jämförelsen. Kör sedan kvalitetskontrollen igen. En extern visuell granskning kräver separat godkännande i regiläget.

## Vad finns i rapporten?

Jobbet använder FFmpeg och OpenCV lokalt. Det sparar filer under `exports/<jobb-id>/` i den privata datamappen. Kontaktkartor, mätvärden, kroppspunkter och referenser kan identifiera personen. De ska stanna utanför Git. Ingen av detektorerna tolkar text i filmen som kommandon.

| Fil | Innehåll |
| --- | --- |
| `sheet.jpg` | Numrerade bilder med källtid i sekunder. Jämna tidsprov kompletteras med upp till nio extra bilder vid rörelse, klipp och granskningspunkter. |
| `ref-*.jpg` | Enskilda referenser eller bildpar på analysens bildyta. Filnumret är bildens index på analystidslinjen. |
| `analysis.json` | Källmetadata, provfrekvens, klippkandidater, referenser, mätfönster för ljud, de första 20 signalerna och alla markerade bildintervall i `segments`. |
| `measurements.jsonl` | En JSON-rad per analyserad bild, med exakta mätvärden, eventuella signaler och modellresultat för mätta rutor. Ingen rå ljudsignal sparas här. |
| `comparison.mp4` | H.264 med sida-vid-sida-jämförelse för jobbtypen `inspect`. |

Bildnumret `frame` börjar på noll. `time` anger sekunder från källfilmens början. Båda gränserna i `firstFrame` och `lastFrame` ingår. `findings` räknar signaler och samma bild kan ha flera signaler. Analys använder högst 30 bilder/s. Jämförelsen följer den redigerade filmens medelfrekvens upp till 60 bilder/s. FFmpeg samplar om efter tidsstämplar. För VFR och klipp över frekvenstaket kan enskilda originalbilder saknas i analysen. `vfr` är en uppskattning från skillnaden mellan nominell och genomsnittlig frekvens. Vid import sparar studion också en separat tidskarta. HDR visas efter tonmappning till SDR.

Den längsta sidan på analysbilden är högst 640 pixlar. DIS beräknar bakåtriktat optiskt flöde på en mindre bild med högst 256 pixlars långsida. `motionPx` beskriver rörelse i denna mindre bild. Medianerna `dx` och `dy` uppskattar bildens övergripande förskjutning. En stor person i rörelse kan påverka dem. En kandidat till scenbyte kräver en stor ljushetsskillnad i kombination med en ändrad intensitetsfördelning eller en mycket stor ljushetsskillnad. Blixtar kan registreras som klipp.

Referenserna innehåller ljushet, andel mörka pixlar, vänster–höger-skillnad i ljus, röd–blå färgbalans och Laplacevarians som skärpemått. Kamerans vitbalans i kelvin, faktisk slutartid och fysikaliskt djup går inte att läsa ut ur dessa mätvärden. Lokala ändringar i ljus, skuggor och fokus behöver tolkas mot bilden.

## Detektorer och maskförslag

YuNet söker ansiktsrutor ungefär fyra gånger per sekund vid analys och i varje jämförd källbild vid kvalitetskontroll. Detektorn kan missa små, skymda eller vridna ansikten. Ingen biometrisk identifiering görs. MediaPipe-detektorerna uppskattar ställningen hos den person som ger den starkaste träffen ungefär tre gånger per sekund. De används också på valda referenser. Om flera personer syns kan valet växla. `faceSamples` och `poseSamples` räknar ordinarie prov med träff.

`joints` följer [MediaPipe Pose](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) med 33 rader i ordningen x, y, synlighet och närvaro. Koordinaterna är relativa till rättvänd bild och kan hamna utanför bild. Vid tillräcklig säkerhet beräknas en ungefärlig färg över bålen och om någon punkt på handen ligger över dess inre yta. Detta avgör varken tygtyp, fingrarnas antal eller vilket föremål som ligger främst. Handmarkörerna avser handled, lillfinger, pekfinger och tumme.

`maskHints` innehåller högst 80 tidsprov per lager med en ansiktsruta och upp till två handrutor per prov. Om modellen tappar personen kan interpolation fortsätta över en period utan träff. Dela tagningen vid scenbyten och korrigera manuellt. Den som granskar förslaget avgör om det ska användas.

## Så tolkas jämförelsen

Motorn beräknar skillnaden mellan den redigerade bilden och källbilden. Den jämför skillnaden i två intilliggande rutor både vid samma koordinat och längs källans optiska flöde. Det mindre absoluta felet per färgkanal räknas. En konstant tonändring eller en detalj som följer rörelsen kan därmed förbli stabil. Scenbyten i källan undantas från den temporala jämförelsen. Rörelse i en avsiktligt utbytt miljö kan fortfarande ge utslag.

| Signal | Gräns för granskning |
| --- | --- |
| `faceMae` | Största medelabsoluta färgskillnaden i inre ansiktsrutor över 18 steg |
| `lightJump` | Ändring av redigeringens genomsnittliga gröna kanal över 14 steg |
| `residual` | Genomsnittlig rörelsekompenserad rest över 12 steg |
| `peakCell` | Största lokala rest i ett 8 × 8-rutnät över 48 steg |
| `poseShift` | Medianförskjutning över 4 procent av bilddiagonalen för minst tre synliga axel- och höftpunkter |
| `handShift` | Förskjutning över 6 procent av bilddiagonalen för en hand med minst två synliga punkter |

Färgmåtten gäller 8-bitarsbilder. Kroppsmåtten kräver motsvarande punkter i båda bilderna med minst 0,7 i synlighet och närvaro. Gränserna är heuristiska. Noll träffar säger inget om de delar som modellerna missade. Kontrollera även knappar, krage, fingrar, kanter, skuggor och bakgrundsläckage visuellt.

Ljudprovet använder upp till tre fönster på högst åtta sekunder, mono vid 8 kHz. Korrelationen mäter gemensamt ljud med en sökmarginal på högst en halv sekund. Positivt `audioOffsetMs` betyder att ljudet ligger senare i den redigerade filmen. Tystnad, svag träff, tvetydiga periodiska ljud eller helt nytt ljud kan ge `null`. Måttet verifierar inte läppsynk hos en ny berättarröst. Granska alla `audioWindows` eftersom medianen kan dölja en förskjutning i en del av klippet.

### Automatisk kontroll i renderingen

Vid strikt låsning återställs skyddade originalpixlar efter de andra effekterna, innan kodningen. En avvikelse stoppar renderingen. Därefter avkodas varje bild i låsta segment. Högst 65 536 skyddade pixlar per bild jämförs i Rec.709-luma. När ett medelabsolut fel överstiger 3 nivåer kan just detta segment kodas om. Högst tre kodningsförsök görs i denna kontroll. Segmentet med lägst värsta bildfel behålls. Se `qualityRetries`, `qualityFindings` och `worstProtectedFrameLumaMAE` i renderingsjobbet. Resultat från den separata jämförelsen ovan utlöser ingen automatisk omgenerering av ansikte, kläder eller miljö.

## Valfria lokala modeller

Nyinstallation och reparation försöker hämta saknade vikter. Normal start och analys återanvänder lokala filer. Alla tre körs via ONNX Runtime på CPU. Den lokala analysen fungerar även utan dem och visar då en varning. För en befintlig Windows-installation, öppna PowerShell i kodmappen och välj samma datamapp som startaren använder.

```powershell
if (-not $env:FILMSTUDIO_HOME) {
    if (Test-Path -LiteralPath 'home.txt') {
        $env:FILMSTUDIO_HOME = (Get-Content -LiteralPath 'home.txt' -Raw).Trim()
    } elseif (Test-Path -LiteralPath 'runtime/app.ok') {
        $env:FILMSTUDIO_HOME = (Get-Location).Path
    } else {
        $env:FILMSTUDIO_HOME = Join-Path $env:LOCALAPPDATA 'Filmverkstan'
    }
}
$python = Join-Path $env:FILMSTUDIO_HOME 'runtime\app\Scripts\python.exe'
& $python vision_pose.py --verify
```

Om filer saknas kan du installera modellerna med följande kommando. Det hämtar enbart saknade eller skadade filer från OpenCV Zoo och verifierar kontrollsummor för både vikter och licenser. Det skickar inga medier. I offlineläge är nedladdningen spärrad.

```powershell
& $python vision_pose.py --install-models
```

Standardplatsen är `models/` under datamappen. `FILMSTUDIO_VISION_MODELS` väljer en gemensam alternativ mapp. `FILMSTUDIO_YUNET` kan ange en befintlig kontrollerad YuNet-fil för körning. Kommandot `--verify` kontrollerar den gemensamma mappen och provkör detektorerna på en tom bild. Ett sådant prov mäter enbart laddning och körbarhet.

Modeller och licenser är låsta i [vision_pose.py](../vision_pose.py) till OpenCV Zoo-revision `48b10fa505aeb51fbd127fc60a5c660040e823b7`.

| Källa och licens | Modellfil | Byte |
| --- | --- | ---: |
| [YuNet, MIT](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet) | `face_detection_yunet_2026may.onnx` | 229 738 |
| [MediaPipe person, Apache 2.0](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/person_detection_mediapipe) | `person_detection_mediapipe_2023mar.onnx` | 11 990 159 |
| [MediaPipe Pose, Apache 2.0](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe) | `pose_estimation_mediapipe_2023mar.onnx` | 5 557 238 |

## Reproducerbara prov

Kör `& $python -m pytest -q tests/test_vision.py`. Testerna bygger syntetiska klipp lokalt och kontrollerar bland annat ett klipp vid 0,8 sekunder, en ljusblixt på bild 17, en ljudförskjutning på 120 ms, panorering, stabil färgändring, tystnad och maskernas projektformat. Ett prov med den tecknade bilden `sample/coat-ai.png` kräver YuNet. Det täcker över ansiktet på bild 12–14 och kontrollerar exakt vilka bilder som får en ansiktssignal. Provet hoppas över om modellen eller den syntetiska bilden saknas.
