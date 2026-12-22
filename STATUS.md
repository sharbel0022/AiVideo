# Filmverkstan 1.1.0 · 22 december 2026

**Delvis godkänd.** [AI-regi](docs/ASTRA_INTEGRATION.md), [bildkedja](docs/VIDEO_PIPELINE.md), [kvalitetskontroll](docs/QUALITY_CONTROL.md), [integritet](docs/PRIVACY.md), [metodval](docs/RESEARCH.md) och [felsökning](docs/TROUBLESHOOTING.md).

| Prov | Resultat |
| --- | --- |
| Python på Windows | 85 godkända i den lokala miljön med extra posemodeller och syntetisk VACE-fixtur. Första körningen visade två fel vid långa cachefilnamn. De tillfälliga namnen kortades. |
| React | 8 godkända Node-prov, typkontroll och Vite-bygge. 14 befintliga och 7 nya Playwright-kontroller. De externa valdialogerna använder simulerad tillgång i webbläsarproven. |
| Regi | Verkligt CLI-prov med syntetisk bild, strukturerat svar och bildgenerering. Inga betalda API-anrop provade. |
| Masker och renderingskö | Syntetiska prov för bland annat slutlig pixelåterställning, lager, kamerarörelse, avbrott, återstart och simulerad minnesbrist. Maskernas täckning behöver fortfarande granskas manuellt. |
| Begränsningar | Fullständig nyinstallation på ren dator, fysisk 3D-rekonstruktion, automatisk granskning av fingeranatomi och jämförelse med extern filmstudio är ej verifierade. Privata filmer och analyser distribueras inte. |

## Tidigare version 1.0.0 · 22 december 2026

Tester från en lokal installation. [Demofilm](sample/movie.mp4) · [Resultat](sample/results.json) · [Funktionsmatris](docs/FEATURES.md)

## Verifierat på måldatorn

- NVIDIA GeForce RTX 5070, 12 227 MiB, drivrutin 621.47, CUDA 13.0, PyTorch 2.9.1+cu130, CC 12.0, 31,8 GiB RAM. I hårdvaruprovet fanns 12,94 GiB ledigt RAM och cirka 448 GiB ledigt på volymen. Strikt FP32 mot CPU gav högst 0,000031 i matrisprovet och 0,000006 i konvolutionen. FP16 och BF16 provade.
- Modellerna A–F hade 20 verifierade filer om 41 704 787 997 byte. Nytt material om cirka 18,85 GB hämtades. Resten och den kompatibla GPU-tolken återanvändes från LocalStudio. Modellkontrollen vid sista start visade noll återstående byte. SAM, VACE, FLUX, Qwen, Whisper, Piper och Wan TI2V har körts lokalt.
- Liten generering på kortet. VACE 448 × 256 i 17 rutor tog 83,406 s. FLUX.2 klein redigerade nyckelbilden på 71,594 s. Wan TI2V från bild i 640 × 352 och 33 rutor tog 92,266 s. Systemtoppar avser hela datorn och kortet. Se mätningarna i rapporten.
- 12,000 s film med 288 bildrutor, 1280 × 720, 24 fps, H.264 NVENC, yuv420p, AAC och faststart. Exporten av förberedda scener tog 12,576 s. Musik och två röstklipp matchade med 0,000 s uppmätt skillnad. Separat markörprov hade 0,00104 bildrutas förskjutning. Skyddade pixlar oförändrade i kompositionen före komprimering. Båda knapparna kunde följas i 66 av 66 rutor efter övergången.
- Tom resultatcache och installerade vikter. Alla åtta demosteg slutfördes på 337,344 s. Elva registrerade Python-starter, inga blockerade externa anrop. Fullständig nätisolering för all maskinkod återstår att bevisa.
- 44 av 44 Python-tester i levererad mapp på 123,62 s. Där ingår nio installationsprov och sexton serverprov. 5 av 5 frontendtester, typkontroll och Vite-bygge godkända. 14 Playwright-kontroller på tre skärmstorlekar, inga konsol- eller anropsfel. FFmpeg avkodade hela filmen. I Chrome nådde alla tre fristående filmer slutet. Under samtidig belastning hoppade spelaren över 9 respektive 10 av filmens 288 rutor i två prov. Ingen manuell realtidsbedömning av varje bildruta.
- Appen startades i normalt läge via projektkopian. Rapportens länkar och filmens kontrollsumma verifierades.

## Fel, rättningar och kvarstående prov

1. Resultaten från TF32 höll inte FP32-toleransen. Första VACE-profilen stoppades när det lediga minnet blev för lågt. Strikt FP32, små bildytor, korta överlappande segment och avlastning fungerade. Första offlineprovet saknade slottsteckningen. Provkoden skapar nu den bilden från källan.
2. En lång sökväg i Windows orsakade ett exportfel. Cachefilens namn använder nu hela kontrollsumman i Base32. Ett senare test i leveranskopian saknade FFmpeg i testets tillfälliga datamapp. Testmiljön länkar eller kopierar verifierade FFmpeg och ffprobe. Tidigare testutfall och senaste omkörningen är åtskilda i sample/results.json.
3. VACE ensam gav en blå tröja. Det krävdes en redigerad FLUX-referens och optiskt flöde för rockslagen och knapparna. Ett separat prov via appen gav brun färgdrift. Två nygenererade fönster med 30 rutor tog 68,625 s. Samma fönster fick sedan färgpassning och starkare styrning från referensen på 3,672 s. Jämför reports/gpu-first med reports/gpu-edit. Kantfel och en mörk fläck nära underarmen kan kvarstå. Den slutliga filmens andra tagning har en egen komposition.
4. Text-till-video gav ett förvrängt slott. I filmen används bild-till-video med korrigerad förgrund och dämpad himmel. Vissa blänk återstår. Qwens svenska och Whispers ordval behöver korrektur. Talprovet hade tre ordfel av tretton.
5. Ingen privat film användes. Minsta nästa kvalitetsprov är två sekunder av en användarvald mobilfilm med handpassage, röst, tydligt plagg och kontrollerbar bakgrund. Granska mask, ansikte och rörelse före hel scen.
6. Paket G är spärrat. Enbart INT8-vikten är 18,41 GB. Hela kedjan behöver även textkodare, VAE, CLIP Vision och förbehandling för ansikte och pose. Innan installation behöver den kombinationen verifieras med tillräcklig minnesmarginal. Det går inte att dra en allmän slutsats om varje kvantiserad variant från dessa prov.
7. Ett helt rent Windows-system utan tidigare CUDA-miljö är inte testat. Kör i en ny, skrivbar installation utan home.txt och befintlig LocalStudio för den verifieringen. Enskilda bootstrap- och avbrottsprov ersätter inte en sådan körning. Versionsåtergång görs med sparad mapp. Full delad GPU-minnesmätning, långvarig maskstabilitet och automatiskt modellbyte är inte slutverifierade.
