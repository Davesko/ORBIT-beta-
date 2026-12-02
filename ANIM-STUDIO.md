# Animációs stúdió – működési elv

Az ORBIT-ban az **Animációs stúdió** egy kész projekt: megnyitod, a **Projekt → Új videó** oldalon megadod a
hosszt (Short 15–180 mp, vagy hosszú 2–30 perc), és elindítod. Minden lépés a gépeden fut; ha van ChatGPT- vagy
Claude-előfizetésed bejelentkezve, azzal ír és ellenőriz, ha nincs, a helyi modellel.

## A formátum

- **Egy főszereplő** (alapból Dex, piros sapkás pálcikaember) és egy mellékszereplő (Mara). Mindkettő a
  **Szereplők** oldalon szabható (szín, haj, ruha, jellem), és minden videóban ugyanúgy néz ki.
- **Második személyű, jelen idejű narráció**: „Hajnali 2:14 van. Konzerveket pakolsz a 7-es sorban.”
- Az első mondat a világ egy szabálya vagy furcsa ténye; 15 másodpercen belül jön a baj; a célnak száma van
  („90 napba telik…”).
- A történet **problémáról problémára** halad, mindegyiknek saját fejezetkártyája és ügyes, kéznél lévő
  megoldása van, aminek ára is van. A végén visszautal az elejére.
- Képben: festett, kézi hatású helyszínek, közelik, betétkép a fontos tárgyról, számláló a sarokban (NAP 2,
  óra), egyszavas feliratok, 2–3 másodpercenként vágás.

## A lánc (a projekt ügynökei)

| Ügynök | Mit csinál |
|---|---|
| **Hook** | ötlet és vázlat: helyszínek, problémák, kulcstárgy, csattanó |
| **Art** | a helyszínek: 77 beépített rajzolt díszletsablonból, hiányzó tárgyat a helyi képmodell rajzol |
| **Plot** | a narráció és a lövéslista fejezetenként; a végén a teljes jeleneterv átnézése |
| **Ink** | folytonosság: minden lövés ellenőrzése, tárgyak kézbe adása, tárgyközelik |
| **Sound** | narráció (Kokoro hangok), időzítés, zene, kódból rajzolt hanghatások |
| **Frame** | kép, végső MP4, feltöltési szöveg; ellenőrzés kódból (elrendezés, láthatóság) |

A pálcikabáb kódból rajzolódik, a mozdulatok CMU mozgásrögzítésből jönnek, így nem kell videómodell.
A kész videó az **Alkotások** közé kerül, és a Publikálás oldalon pontszámot kap.

## Beállítások

- `projects/<projekt>/story-studio/bible.json` → `stickman`: szereplők, narrátor hang, alap hossz, promó Shortok
  száma hosszú videónként. A Szereplők oldal ezt írja.
- `<Orbit adatmappa>/anim-ai.json` (nem kötelező):
  `{"provider": "chatgpt" | "claude" | "off", "daily_limit": 150}` – `off` = csak helyi modell.
  Előfizetéses modell csak akkor fut, ha a Codex CLI / Claude Code be van jelentkezve; bármilyen hiba esetén a
  helyi modell folytatja.
- Folyamatos gyártás (videósor) a stúdió oldaláról indítható, és az Autopilóta oldalon látszik és állítható le.
  Alapból **nincs bekapcsolva**: semmi nem indul és nem töltődik fel magától.

## Mi nem jön a projekttel

Fiókok, csatornák, kulcsok, korábbi videók és futások. YouTube-feltöltéshez a Publikálás oldalon a saját
fiókodat kötöd be.
