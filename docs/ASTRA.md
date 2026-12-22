# Från en berättelse till ett redigerbart projekt

Du kan klistra in berättelsen som fritext i manusläget eller importera ett färdigt projekt i JSON-format. I [AI-regi](ASTRA_INTEGRATION.md) finns också valfri överföring till Codex eller ett separat API. Om du redan skriver i Astra kan du själv använda följande prompt där. Utelämna privata namn, filmfiler och sökvägar.

## Prompt på svenska

> Gör ett manus av min berättelse. Behåll berättelsens språk i handling, dialog och berättarröst. Skriv varje bildprompt på engelska. Lämna endast ett JSON-objekt enligt det bifogade exemplet i Filmverkstans projektformat version 1. Skriv tre tagningar på sammanlagt tolv sekunder. Ge varje tagning ett unikt id, en konkret handling, miljö, ljussättning och kamerabeskrivning. Behåll alla nycklar även när ett textfält är tomt. Använd sourceType "text", sourceAssetId null, sourceIn 0, referenceIds [] och olika heltal som seed. Hitta inte på filnamn eller lokala medie-id. Alla tider anges i sekunder. Lägg repliker eller berättarröst i captions med start och slut inom filmen. Lämna audio tomt. Skicka inga kommentarer, kodblock eller förklaringar. Här är berättelsen …
>
> [Klistra in din berättelse och exemplet nedan.]

Spara svaret i UTF-8 med ändelsen `.json`. Importen skapar ett nytt projekt med ett nytt id. Originalprojektet finns kvar. Relativa tider i en tagning räknas från tagningens början. Text och fristående ljud har tider från filmens början.

## Giltigt exempel

```json
{
  "version": 1,
  "projectId": "astra-vinter",
  "title": "Spår i snön",
  "summary": "Mina följer små spår från bryggan till en sovande räv.",
  "language": "sv",
  "aspectRatio": "16:9",
  "fps": 25,
  "characters": ["Mina", "En rödräv"],
  "locations": ["Bryggan", "Granskogen"],
  "style": "Filmisk realism",
  "shots": [
    {
      "id": "bryggan",
      "duration": 4,
      "sourceType": "text",
      "sourceAssetId": null,
      "sourceIn": 0,
      "action": "Mina upptäcker spår i nysnön på bryggan.",
      "dialogue": "",
      "narration": "Någon hade gått här före mig.",
      "wardrobe": "Grön vinterjacka och röd mössa",
      "background": "Snöig brygga över en frusen sjö",
      "camera": "tilt",
      "lighting": "Gryningsljus",
      "prompt": "Woman in a green coat and red hat follows animal tracks on a snowy pier at dawn",
      "referenceIds": [],
      "seed": 120
    },
    {
      "id": "skogen",
      "duration": 3,
      "sourceType": "text",
      "sourceAssetId": null,
      "sourceIn": 0,
      "action": "Mina böjer sig under en snötyngd gren.",
      "dialogue": "",
      "narration": "",
      "wardrobe": "Grön vinterjacka och röd mössa",
      "background": "Täta granar",
      "camera": "pan",
      "lighting": "Långa skuggor",
      "prompt": "Woman in a green coat and red hat ducks under a snow laden spruce branch",
      "referenceIds": [],
      "seed": 121
    },
    {
      "id": "raven",
      "duration": 5,
      "sourceType": "text",
      "sourceAssetId": null,
      "sourceIn": 0,
      "action": "En sovande rödräv rör på ena örat.",
      "dialogue": "",
      "narration": "Jag lät den sova.",
      "wardrobe": "",
      "background": "En bädd av barr under granen",
      "camera": "zoom",
      "lighting": "Första solstrålen",
      "prompt": "Close up of a sleeping red fox under a spruce tree at sunrise, ear twitching softly",
      "referenceIds": [],
      "seed": 122
    }
  ],
  "audio": [],
  "captions": [
    {"start": 0.4, "end": 3.2, "text": "Någon hade gått här före mig."},
    {"start": 8.5, "end": 11.5, "text": "Jag lät den sova."}
  ]
}
```

## Koppla media och kontrollera exporten

1. Kontrollera ordning, klipplängder och text i manusläget. Lås scener du vill behålla vid lokal omgenerering.
2. Generera bild eller film i studion eller välj egna importerade medier till tagningarna. Platser som saknar media måste få en källa innan de kan exporteras.
3. Lägg till röst och justera tider. Ett textfält för berättarröst skapar ingen ljudfil av sig självt.
4. Spara projektets JSON och behåll tillhörande medier i studion. JSON innehåller referenser via id. Vid flytt behövs också mediefilerna och resursregistret.

Schemat finns i [project.schema.json](../project.schema.json). Tillåtna språk är `sv`, `en` och `ar`. Bildformaten är 16:9, 9:16 och 1:1 med 24, 25 eller 30 bilder per sekund. Ett id består av 1–80 bokstäver A–Z eller a–z, siffror, bindestreck eller understreck. Använd högst 500 tagningar, högst 4 timmars film och högst 20 MiB projektdata. Tidskoder får inte vara negativa. Varje tagning ska ha positiv längd och unik identitet. Studion avvisar okända projektfält och arbetsflöden. Håll beskrivningen av exempelvis en kameraåkning i prompten om den ska styra modellen. Kameravärdena `pan`, `tilt`, `zoom` och `shake` tillämpar digital rörelse vid rendering.
