# FTN_6 — profil i Enterprise Architect

Radni profil `fixtures/FTN_6.rdf` rekonstruisan je prema stvarnom dijagramu MPPM_Projects → FTN_6 (Diagram_ID 11082) iz prethodno dostavljenog EAP-a. Nije generisan pokretanjem Enterprise Architect Schema Composer-a.

## Izbor klasa
Konkretne: ConnectivityNode, Terminal, PowerTransformer, PowerTransformerEnd, RatioTapChanger.
Bazne: IdentifiedObject, PowerSystemResource, Equipment, ConductingEquipment, ACDCTerminal, TransformerEnd i TapChanger.

Radna rekonstrukcija uključuje 42 prikazana atributa, pet parova asocijacija i enumeracije PhaseCode, WindingConnection i TransformerControlMode. Sedam atributa TransformerEnd koji su skriveni na prikazu FTN_6 (AttPub=0) nije uključeno. Nasleđivanje i asocijacije TransformerEnd jesu uključeni. Odabrane konkretne klase proveriti prema zahtevima nastavnika.

| Prva klasa | Druga klasa | Kardinalitet prve | Kardinalitet druge |
| --- | --- | --- | --- |
| PowerTransformer | PowerTransformerEnd | 0..1 | 0..* |
| TransformerEnd | RatioTapChanger | 1 | 0..1 |
| TransformerEnd | Terminal | 0..* | 0..1 |
| Terminal | ConnectivityNode | 0..* | 0..1 |
| Terminal | ConductingEquipment | 0..* | 1 |

## Šta proveriti za finalni eksport
U originalnom Enterprise Architect projektu otvori FTN_6 dijagram, napravi/otvori profil u Schema Composer-u i izaberi navedene konkretne i bazne klase, prikazane atribute i asocijacije sa kardinalitetima. Uključi potrebne enumeracije i tipove, proveri stereotype konkretnih klasa i CIM namespace, pa generiši RDFS u zasebnu datoteku. Nazivi opcija zavise od instalirane EA verzije i dostupnih MDG dodataka.

Pre zamene radnog profila:
1. Sačuvaj originalni `FTN_6.rdf`.
2. Učitaj dobijeni zvaničan RDFS u aplikaciju i proveri broj konkretnih klasa i CIMXML šablone.
3. Uporedi URI-je, kardinalitete, nasleđivanje i inverzne uloge; ako se razlikuju, prilagodi testne modele i SHACL oblike.
4. Ponovo izvrši testove i demonstraciju.

## Dodatna SHACL pravila
Uz kardinalitete radnog profila, demonstraciona pravila zahtevaju mRID i ime, podatke o povezanosti i fazama terminala, ratedS/ratedU i connectionKind kraja transformatora, kao i lowStep/highStep/neutralStep i stepVoltageIncrement regulatora. Snaga, napon i korak napona moraju biti pozitivni, a lowStep ≤ neutralStep ≤ highStep. Ona nisu tvrdnja da su sva ta polja obavezna u zvaničnom CIM standardu.
