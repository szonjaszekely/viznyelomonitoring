# Víznyelő-monitoring

Az `index.html` közvetlenül megnyitható böngészőben. A nézet mintaadatokkal indul. A **Walise CSV megnyitása** gomb egyszerre több exportot fogad, időrendbe rendezi a méréseket és összevonja az azonos időpontokat. A kiválasztott állományok helyben maradnak.

A Walise CSV időbélyegeit UTC-ként olvassa, a felület Budapest időzónájában jeleníti meg. A sematikus metszet szemléltető. Az érzékelő mért távolságát centiméterben mutatja.

## GitHub Pages

A tároló gyökerébe az `index.html` és a `.nojekyll` kerül. A GitHub **Settings → Pages → Deploy from a branch** beállításában a `main` ág és a `/(root)` mappa szolgálhat forrásként. A weboldal forrása önálló, és külső könyvtár nélkül fut. A Walise-exportok és a hitelesítési adatok a helyi exportáló mappájában vannak.

## Automatikus közzététel

A Pages forrását **GitHub Actions** értékre kell állítani. A GitHub-tároló **Settings → Secrets and variables → Actions** felületén három titok szükséges: `WALISE_USERNAME`, `WALISE_PASSWORD`, `WALISE_ORGANISATION`. A munkafolyamat a **Walise measurements and Pages** néven kézzel is indítható. Az első futás ellenőrzi, hogy a GitHub futtatógépe eléri-e a Walise belépési és exportoldalát.

Az ütemezés óránként a 11. percre van beállítva. Az adatok határa az előző vagy aktuális óra 01. perce. A nyilvános oldal gördülő hét napot kap időbélyeggel, mért távolsággal és levegő-hőmérséklettel. A nyers CSV átmeneti fájl a futtatógépen, a közzétett adatok Pages-csomagba kerülnek és nem növelik a Git előzményeit. A gördülő nézet nem teljes történeti archívum.
