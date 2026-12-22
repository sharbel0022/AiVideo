# Val av metoder för lokal videoredigering

Genomgång 22 december 2026. **Körd** avser den aktuella Windows-installationen. **Läst** avser kod, artiklar, modellkort eller dokumentation. Projektets [modellmanifest](../models.lock.json) och [licensöversikt](LICENSES.md) gäller de installerade modellversionerna. En kodlicens gäller inte automatiskt en vikt, träningsdata eller en extern tjänst. Villkor för framtida distribution behöver kontrolleras per komponent.

## Beslut för RTX 5070

Måldatorn har 12 227 MiB VRAM, 31,8 GiB RAM och Windows 11. Lokal verifiering med drivrutin 621.47, CUDA 13.0 och PyTorch 2.9.1+cu130 omfattade FP32, FP16 och BF16. En modell åt gången. I ett kort test med avlastning låg hela kortet nära 12 GB för både FLUX och Wan. Det är uppmätt användning inklusive annan grafik, ingen garanti om minsta möjliga minne. De tre nya CPU-modellerna från [OpenCV Zoo](QUALITY_CONTROL.md) upptar tillsammans cirka 17,8 MB på disk. De kräver ingen separat Pythoninstallation.

**Vald kedja** är tidsstyrd avkodning, adaptiv kontaktkarta, valfri extern regi, egna masker eller SAM, rörelsepassade plaggreferenser, miljölager och sist återställning av skyddade pixlar. Den fungerar också med förberedda bilder och manuella markeringar. En liten färgavvikelse i ett ansiktsområde säger inget säkert om en korrekt krage, antal fingrar eller trovärdig fysik.

## Segmentering och matting

| Metod | Underlag och beslut |
| --- | --- |
| [SAM 2.1 Hiera Tiny](https://github.com/facebookresearch/sam2) | Körd på CUDA med BF16, positiva och negativa punkter och dubbelriktad videospårning. Kod och checkpoint Apache 2.0. Bra för separata korrigerbara objekt. Masken är inte en fullständig alfa för hår. |
| [SAM 3](https://github.com/facebookresearch/sam3) | Läst. Konceptbaserad detektion är relevant för en första markering. Egen SAM-licens och annan modellkedja. Ingen verifierad lokal vinst över befintlig SAM. |
| [Robust Video Matting](https://github.com/PeterL1n/RobustVideoMatting) | Läst. Rekurrent mänsklig matting med bland annat ONNX-stöd. GPL-3.0 för koden. Separat kontroll av vikten krävs. Möjlig kantförbättring, saknar i sig plaggindelning. |
| [VideoMatte240K och Background Matting V2](https://github.com/PeterL1n/BackgroundMattingV2) | Läst. VideoMatte är ett dataset. Bakgrundsmetoden passar när en ren bakgrundsplåt finns. Kontrollera datasetets separata villkor. |
| [MODNet](https://github.com/ZHKKKe/MODNet) och [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | Läst. Porträttmatting respektive högupplöst separation, kod Apache 2.0 respektive MIT. Fristående rutprediktioner behöver separat stabilisering. Kontrollera aktuell vikt före paketering. |
| [MatAnyone 2](https://github.com/pq-yang/MatAnyone2) | Läst. Nyare videoalfa med lärd kvalitetsbedömning. NTU S-Lab License 1.0 kräver separat granskning av kommersiell användning. |

## Rörelse och identitet

- **Körd** [OpenCV DIS](https://docs.opencv.org/4.x/de/d4f/classcv_1_1DISOpticalFlow.html), Lucas–Kanade och tätt Farnebäck-flöde. CPU och befintligt OpenCV. Framåt- och bakåtkontroll, flera nyckelbilder och maskstöd minskar glidning. Snabb rörelse, blanka ytor och återkomst efter skymning förblir svåra. Därför ska avvikande partier kunna korrigeras manuellt.
- **Körd** YuNet och MediaPipe person/pose genom ONNX Runtime. MIT respektive Apache 2.0 enligt de låsta katalogerna. Pose ger handled och ungefärliga handpunkter. [Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) och [Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) ger mer detaljerade punkter. De två senare har inte körts och maskförslagen bevisar ingen fingeranatomi.
- **Läst** [RAFT](https://arxiv.org/abs/2003.12039) med [BSD-kod](https://github.com/princeton-vl/RAFT) för tätt flöde, [CoTracker](https://github.com/facebookresearch/co-tracker) för gemensam punktspårning och [TAPIR/TAPNext](https://github.com/google-deepmind/tapnet) för långa punkthistoriker. CoTracker är till stor del CC BY-NC. Kontrollera TAP-modellens separata kontrollpunkter. [DensePose](https://github.com/facebookresearch/detectron2/tree/main/projects/DensePose) kan stödja kroppsytor men kräver egen modell, viktvillkor och en fungerande Windows-byggkedja. Ingen ytterligare CUDA-stack installerades.

## Garderob, miljö och stil

| Metod | Bedömning |
| --- | --- |
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | Körd i lokal ComfyUI. Den valda 4B-modellen anger Apache 2.0. Bra som granskad referens. Oskyddade partier kan få ändrad geometri. Klipp därför in bara det godkända området. |
| [Wan VACE](https://github.com/ali-vilab/VACE) | Körd. 1.3B med FP16, FP8-textkodare och överlappande fönster. Modellkort enligt [licensöversikten](LICENSES.md). En prompt räcker inte alltid för att bevara distinkta sömmar och fickor. |
| [Wan 2.2](https://github.com/Wan-Video/Wan2.2) och [Animate](https://huggingface.co/Wan-AI/Wan2.2-Animate-14B) | TI2V 5B körd med låg modellupplösning. Kontrollera färg och geometri över tid. Animate är läst, Apache 2.0 enligt kortet. Enbart vald INT8-vikt väger 18,41 GB. Detta är filstorlek. En körbar 12 GB-profil har inte fastställts. |
| [EbSynth](https://ebsynth.com/terms) och [EzSynth](https://github.com/Trentonom0r3/Ezsynth) | Läst. Nyckelbildsöverföring är en bra princip. Separata tjänstevillkor respektive AGPL-3.0 för implementationen. Egen flödespassning återanvänder befintliga verktyg och kräver ingen extern filmöverföring. |
| [AnyV2V](https://arxiv.org/abs/2403.14468) och [TokenFlow](https://github.com/omerbt/TokenFlow) | Läst. Diffusionsbaserad överföring av redigering respektive konsistenta särdrag. Kräver granskning av basmodeller, inversion och minnesprofil. Ingen garanti om exakt återställda originalpixlar. |
| [CatVTON](https://github.com/Zheng-Chong/CatVTON/blob/edited/LICENSE) och [IDM-VTON](https://github.com/yisol/IDM-VTON) | Läst. Bildbaserade provrum med begränsningar enligt CC BY-NC-SA 4.0. Ingen generell kommersiell rätt för en inbyggd produkt. Separat tidssamband behövs. |
| [ViViD](https://arxiv.org/abs/2405.11794) och [CatV2TON](https://arxiv.org/abs/2501.11325) | Läst. Video Virtual Try-On med tidsberoende modellering är relevant vid självskymning. Viktåtkomst, kommersiella villkor och faktisk kostnad på Windows med 12 GB är inte verifierade. |

## Färdigställande och 3D

[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) kan återge nya detaljer. [BasicVSR++](https://arxiv.org/abs/2104.13371) använder flera bildrutor. [RIFE](https://github.com/hzwer/ECCV2022-RIFE) interpolerar nya tidslägen. Alla tre är lästa. Inget sådant steg ingår automatiskt över ett skyddat ansikte. [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html) körs för bland annat tidsbas, uppspelning och export. Temporal brusreducering med exempelvis atadenoise behöver kontrolleras för spökbilder innan den eventuellt används före komposition.

[Blenders kameraspårning](https://docs.blender.org/manual/en/4.5/animation/constraints/motion_tracking/camera_solver.html), [objektspårning](https://docs.blender.org/manual/en/4.5/animation/constraints/motion_tracking/object_solver.html), Python-API och [OpenColorIO](https://opencolorio.org/) är relevanta för perspektiv, kontakt och scenlinjär färg. Här används en stabil bildplåt eller färdigrenderad video. Den valfria rörelsepassningen i OpenCV är en approximation. Ingen 3D-lösning eller körning av importerad Blender-kod i servern ingår.

För metoder märkta läst är Windows- och CUDA-kompatibilitet, renderingshastighet, VRAM och kvalitet på måldatorn **ej testade**. De har inte installerats för att fylla ut en jämförelsetabell. För Codex, Responses och aktuella bildmodeller, se [Astra-integrationen](ASTRA_INTEGRATION.md).
