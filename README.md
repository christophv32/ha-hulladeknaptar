# Hulladéknaptár – Home Assistant integráció

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/christophv32/ha-hulladeknaptar/actions/workflows/validate.yml/badge.svg)](https://github.com/christophv32/ha-hulladeknaptar/actions/workflows/validate.yml)

**Melyik kukát kell ma este kitenni?** Előző nap szól a telefonodra, és a kártyán mindig látod a következő szállításokat. A kártya vele együtt települ.

<img src="images/kartya.png" alt="A kártya: holnap vegyes és szelektív, alatta a következő napok és a havi naptár" width="420">

*(A képeken a település, az utca és a napok kitaláltak.)*

## Mit tud?

- **Emlékeztető előző este**, YAML nélkül. A telefonos értesítésen van egy **Kitettem** gomb.
- **Vegyes, szelektív, zöldhulladék, fenyőfa, lomtalanítás**, és ha nálatok külön viszik, papír, műanyag, üveg és konyhai hulladék is.
- **Ünnepi áthelyezés**: egy napot máshová tehetsz, vagy törölhetsz.
- **Naptár**: a szállítási napok a Home Assistant naptárában is megjelennek.
- **Több cím**: a nyaralót vagy a szüleidet is felveheted.

## Hol működik?

**1. Kiválasztod a települést a listából.** 1234 település van benne, kezdd el beírni a nevét:

| Szolgáltató | Települések | Mit kérdez még? |
| --- | --- | --- |
| MOHU Budapest | Budapest | kerület, utca, házszám |
| GYHG (Győr és környéke) | 115 | utca, házszám |
| Depónia (Székesfehérvár és környéke) | 119 | ahol kell, utca |
| VERTIKAL Group (Vác, Gödöllő, Veresegyház és környékük) | 20 | ahol kell, utca |
| DTkH, STKH, Zöld Völgy, Szelektív Kft., Kisalföldi KHK, GEO Tapolca, MOHU Miskolc, Siókom | a többi | semmit, a település PDF-naptárát olvassa be |

**2. Nincs a listán? Add meg a PDF-et.** Olyan naptárat tud beolvasni, amelyik egy táblázat: oszloponként a hónapok, soronként a szelektív és a zöldhulladék.

**3. Nincs jó PDF sem? Vedd fel kézzel.** Megadsz egy napot, és hogy milyen gyakran viszik. Ez bárhol működik.

⚠️ A listán lévő települések közül sem mindegyik naptára olvasható be: ahol a PDF utcánként sorolja fel a napokat, ott ezt jelzi, és felajánlja a PDF-et vagy a kézi felvételt. A PDF-ből kiolvasott napokat mentés előtt megmutatja, hasonlítsd össze az eredetivel.

## Telepítés

1. HACS → jobb felső ⋮ → **Egyéni tárolók** (Custom repositories) → `https://github.com/christophv32/ha-hulladeknaptar`, típus: **Integration**.
2. Keresd meg a **Hulladéknaptár** integrációt, telepítsd, és indítsd újra a Home Assistantot.
3. **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → Hulladéknaptár**

HACS nélkül: másold a `custom_components` mappában lévő mappát a `config/custom_components/` alá, majd indítsd újra.

<img src="images/forras.png" alt="Honnan jöjjön a naptár? Alatta a kereshető településlista" width="640">

### PDF-ből

Töltsd le a szolgáltatód vagy az önkormányzat oldaláról a naptárat, és húzd be az ablakba. Mielőtt elmenti, megmutatja, mit olvasott ki. **Hasonlítsd össze a PDF-fel**, mert a táblázatok szolgáltatónként kicsit eltérhetnek.

<img src="images/ellenorzes.png" alt="A PDF-ből kiolvasott napok ellenőrzése" width="520">

Ha nálad nem sikerül, küldd el a PDF linkjét egy [hibajegyben](https://github.com/christophv32/ha-hulladeknaptar/issues). December végén a Home Assistant szól, hogy kell az új évi naptár.

### Kézzel

Add meg az egyik szállítási napot, és hogy milyen gyakran viszik. Ha hetente kétszer jönnek, vedd fel kétszer. A zöldhulladéknál záró napot is megadhatsz.

### Utólag

**Beállítások → Eszközök és szolgáltatások → Hulladéknaptár → fogaskerék**: emlékeztető, új nap (például lomtalanítás), áthelyezés ünnep miatt, új évi PDF.

## Emlékeztető

A beállításnál válaszd ki, **mikor** és **kinek** szóljon. Telefonnál a `mobile_app_` kezdetűt keresd, ehhez a Home Assistant alkalmazás kell a telefonra. Ha megnyomod a **Kitettem** gombot az értesítésen vagy a kártyán, arra a napra már nem szól többet.

Saját automatizmushoz ugyanekkor `hulladeknaptar_emlekezteto` esemény is jön:

```yaml
alias: Hulladék a hangszórón
triggers:
  - trigger: event
    event_type: hulladeknaptar_emlekezteto
actions:
  - action: tts.speak
    target:
      entity_id: tts.google_translate_hu_com
    data:
      media_player_entity_id: media_player.konyha
      message: "Holnap viszik: {{ trigger.event.data.szoveg }}. Tedd ki a kukát!"
```

## Kártya

Irányítópult → szerkesztés → **Kártya hozzáadása → Hulladéknaptár**.

> **Nem látod a kártyát?** Előbb az integrációt kell hozzáadni a **Beállítások → Eszközök és szolgáltatások** alatt, a HACS csak letölti. Utána frissítsd az oldalt, telefonon zárd be és nyisd meg az alkalmazást. A kártya magától bekerül a **Beállítások → Irányítópultok → ⋮ → Erőforrások** közé. Ha az erőforrásaidat YAML-ban vezeted, neked kell felvenned: `/hulladeknaptar/hulladeknaptar-card.js`, típusa `module`.

Van egy visszafogott, **minimalista** kinézete is: a kártya szerkesztőjében a **Megjelenés** alatt választhatod ki.

<img src="images/minimal.png" alt="A minimalista kártya: egy sorban a holnapi szállítás, alatta a többi típus" width="380">

```yaml
type: custom:hulladeknaptar-card
entity: sensor.mintavaros_alma_utca_kovetkezo_szallitas   # csak ha több címed van
title: ""              # üresen a település és az utca
design: szines         # szines | minimal | tema (a felületed színei)
list: true             # a következő napok típusonként
calendar: false        # havi naptár
button: true           # „Kitettem” gomb
```

## Entitások

| Entitás | Tartalom |
| --- | --- |
| `sensor…kovetkezo_szallitas` | a következő nap; attribútumban: `tipusok`, `szoveg`, `hany_nap`, `kint`, `naptar` |
| `sensor…vegyes`, `…szelektiv`, `…zoldhulladek` stb. | típusonként a következő nap |
| `binary_sensor…ki_kell_tenni` | be van kapcsolva, ha holnap visznek valamit, és még nincs kint |
| `calendar…naptar` | a szállítási napok naptárként |

Művelet: `hulladeknaptar.kitettem` (`kint: false` visszavonja).

## Tudnivalók

- Nem hivatalos projekt, egyik szolgáltatóhoz sem kötődik. A napok változhatnak, vita esetén a szolgáltató naptára az irányadó.
- A napokat naponta egyszer kéri le a szolgáltató oldaláról, a PDF-eket háromnaponta. Ha nincs internet, a letöltött napokkal dolgozik tovább.
- Budapesten, a GYHG és a Depónia területén a lekérdezéshez a megadott utcát (és ahol kell, a házszámot) elküldi a szolgáltató oldalának, ugyanúgy, mint amikor te keresel rá. Máshol a címed nem megy el.
- Budapesten a szolgáltató csak nagyjából öt hétre előre adja meg a napokat.
- Ha egy szolgáltató átalakítja az oldalát, a letöltés elakadhat. Ezt a Home Assistant jelzi, kérlek írd meg egy hibajegyben.
- A PDF-et a saját Home Assistantod olvassa be, és csak a napokat jegyzi meg.

## Licenc

[MIT](LICENSE)

A PDF-sablon első szabályai és néhány forrás a [hacs_waste_collection_schedule](https://github.com/mampfes/hacs_waste_collection_schedule) magyar forrásaira épülnek (MIT, © 2020 Steffen Zimmermann).
