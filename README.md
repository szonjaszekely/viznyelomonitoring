# Víznyelő-monitoring

Az `index.html` közvetlenül megnyitható böngészőben. A nézet mintaadatokkal indul. A **Walise CSV megnyitása** gomb egyszerre több exportot fogad, időrendbe rendezi a méréseket és összevonja az azonos időpontokat. A kiválasztott állományok helyben maradnak.

A Walise CSV időbélyegeit UTC-ként olvassa, a felület Budapest időzónájában jeleníti meg. A sematikus metszet szemléltető. Az érzékelő mért távolságát centiméterben mutatja.

## GitHub Pages

A tároló gyökerébe az `index.html` és a `.nojekyll` kerül. A GitHub **Settings → Pages → Deploy from a branch** beállításában a `main` ág és a `/(root)` mappa szolgálhat forrásként. A weboldal forrása önálló, és külső könyvtár nélkül fut. A Walise-exportok és a hitelesítési adatok a helyi exportáló mappájában vannak.
