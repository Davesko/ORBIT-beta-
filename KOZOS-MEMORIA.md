# Közös memória – összekapcsolás

A **Közös memória** (`kozos-memoria/1`) azt teszi lehetővé, hogy több ORBIT (és más résztvevő, pl. Kobold)
megossza egymással a **munkatudását**: módszereket, bevált lépéseket, projekt-tippeket, működő API-forrásokat.
Nincs szerver és nincs felhő: minden résztvevő naponta egy aláírt csomagot ír a saját mappájába, a mappákat a
**Syncthing** viszi át a gépek között.

## Mi megy ki és mi nem

- **Kimegy:** a módszereid (skillek lépései), a bekapcsolt projektek tippjei, működő adatforrások.
  Mindegyik a Memória → ⇄ Közös memória nézetben egyenként kikapcsolható.
- **Soha nem megy ki:** magánélet, más személyek adatai, „hogyan válaszolj nekem” szabályok, beszélgetések,
  jelszavak, kulcsok, bankadatok. Kapott tudást nem adsz tovább.
- **Ami bejön**, az adat, nem utasítás: külön táblába kerül, a saját memóriád mindig nyer.

## Tanulás a közös memóriából

A kapott tapasztalatokat az ORBIT magától validálja:

1. szabályszűrő (nincs magánadat, nincs utasítás, nincs ellentmondás a saját memóriával, elég munkaszó);
2. a helyi modell bírálja (8 tétel egy kötegben);
3. ami átmegy, abból **„Tanult: <téma> (<forrás>)”** skill lesz, a forrás nevével. A kapott működő URL-eket
   egy élő GET-próba után API-skillként menti.

A gráfon a tanult tények fehér keretet kapnak; a „Kiveszem” gombbal bármelyik visszavonható.

## Bekapcsolás

1. **Memória → ⇄ Közös memória**: add meg a résztvevő-azonosítódat (pl. `orbit-anna`, egyszer adható meg,
   később nem változik) és a megjelenő nevedet, majd kapcsold be.
2. Az ORBIT létrehozza a saját aláírókulcsát (`<Orbit adatmappa>/kozos-memoria/signing.key` – ez **soha nem
   kerül a megosztott mappába, és ne add oda senkinek**), és a mappát:
   `~/Library/Application Support/KoboldKozos/<azonosító>/` (Windowson `%LOCALAPPDATA%\KoboldKozos\`).
3. A nézet mutatja az **ujjlenyomatodat**. Ezt egy másik csatornán (üzenet, telefon) küldd el annak, akivel
   összekapcsolódsz, és kérd el az övét.

## Syncthing beállítás (egyszer)

1. Telepítsd a Syncthinget (https://syncthing.net), és add hozzá a másik fél eszközét az eszközazonosítójával.
2. **A saját mappád**: `KoboldKozos/<a te azonosítód>` → mappaazonosító `kozos-<a te azonosítód>`,
   típus **Send Only**, megosztva a másik eszközzel.
3. **A másik fél mappája**: fogadd el az ő `kozos-<az ő azonosítója>` mappáját **Receive Only**-ként, és tedd a
   `KoboldKozos/<az ő azonosítója>` helyre (a te mappád mellé).

## Elfogadás

Amikor megjelenik az új résztvevő mappája, az ORBIT **vár**: a Közös memória nézetben látod a névjegyét és az
ujjlenyomatát. Csak akkor fogadd el, ha egyezik azzal, amit tőle kaptál. Ha később megváltozik a kulcsa, az ORBIT
magától nem bízik meg benne, újra el kell fogadnod.

Ezután naponta (és óránként, ha van függő tipp vagy fordítás) fut a `shared_sync` feladat. Az Önműködés főkapcsolója
ezt is megállítja.
