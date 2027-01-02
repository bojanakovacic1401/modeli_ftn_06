# Modeli podataka u pametnim mrežama · FTN 06

**CIM/RDF servis za modelovanje, upite, validaciju i verzionisanje elektroenergetske mreže.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![APIFlask](https://img.shields.io/badge/APIFlask-REST-176D70?style=flat-square)
![RDFLib](https://img.shields.io/badge/RDFLib-RDF%20%2F%20SPARQL-6D578B?style=flat-square)
![SHACL](https://img.shields.io/badge/SHACL-validacija-087C78?style=flat-square)
![Testovi](https://img.shields.io/badge/testovi-37%20prolazi-2E8540?style=flat-square)

Fakultet tehničkih nauka, Univerzitet u Novom Sadu · Primenjeno softversko inženjerstvo · Tema **FTN_6** · 2026/27.

## O projektu

Aplikacija učitava CIM profil i konkretan model mreže, predstavlja podatke RDF grafom, omogućava pristup resursima i SPARQL upite, proverava usklađenost sa SHACL pravilima i primenjuje verzionisane promene kroz CIMXML Difference Model. Podaci, pravila i istorija ostaju sačuvani između pokretanja.

![Topologija transformatora PT_1, generisana iz demonstracionog CIMXML modela](docs/images/topology.png)

*Prikaz stvarnih asocijacija prvog transformatora iz priloženog testnog modela. Strelice su RDF reference, a ne smer toka energije.*

| Model | Vrednost |
| :--- | ---: |
| Konkretne CIM klase | 5 |
| Mrežni resursi | 28 |
| RDF trojke (sa metapodacima) | 391 |
| Transformatori | 4 |
| Automatizovani testovi | 37 |

## Funkcionalnosti

- **CIM/RDFS:** učitavanje i izvoz profila, generisanje CIMXML šablona i provera usklađenosti modela.
- **RDF graf:** učitavanje CIMXML, Turtle i N-Triples formata; izvoz i u TriG i N-Quads.
- **GDA:** GetValues, GetExtentValues, GetRelatedValues i GetDescendentValues, sa direktnim i inverznim asocijacijama.
- **SPARQL:** SELECT/ASK i paginacija; tri predefinisana izveštaja sa keširanjem po verziji.
- **SHACL:** validacija podataka, kardinaliteta, tipova, enumeracija i domenskih pravila.
- **Difference Model:** pregled bez izmena, preduslovi, kontrola verzije, primena i poništavanje poslednje promene.
- **Istorija:** perzistencija osnovnog modela, originalnih fajlova promena i istorije aktivnog lanca verzija.
- **Web interfejs:** prikaz topologije, izbor resursa, izveštaji, promene, istorija, SPARQL i izvoz.
- **Distribucija:** PyInstaller build skripta i GitHub Actions workflow za Windows izvršni fajl.

## Pokretanje

Zahtev: Python 3.12. Sačuvaj projekat lokalno i u VS Code terminalu otvori direktorijum koji sadrži `app.py`.

**Windows / PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**Linux / macOS**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

| Prikaz | Adresa |
| :--- | :--- |
| Web aplikacija | [127.0.0.1:5000](http://127.0.0.1:5000/) |
| Swagger UI | [127.0.0.1:5000/docs](http://127.0.0.1:5000/docs) |
| Health check | [127.0.0.1:5000/health](http://127.0.0.1:5000/health) |

Klikni **Učitaj demo model** u web aplikaciji. Automatski će se učitati priloženi RDFS profil, CIMXML model i SHACL pravila. Aplikacija radi lokalno; podaci se ne šalju eksternim servisima. Swagger UI može zahtevati pristup CDN-u za svoje statičke resurse.

## Tema FTN_6

Model predstavlja četiri dvonamotajna energetska transformatora povezana sa priključnim čvorovima.

| Konkretna CIM klasa | Uloga | Instanci |
| :--- | :--- | ---: |
| ConnectivityNode | Priključni čvor / sabirnica | 4 |
| Terminal | Priključak opreme | 8 |
| PowerTransformer | Energetski transformator | 4 |
| PowerTransformerEnd | Kraj / namotaj transformatora | 8 |
| RatioTapChanger | Regulator odnosa transformacije | 4 |

Radni profil obuhvata i sedam baznih domenskih klasa, nasleđivanje, 42 prikazana atributa, pet parova asocijacija i enumeracije PhaseCode, WindingConnection i TransformerControlMode. Model je zasnovan na dijagramu FTN_6 (Diagram_ID 11082) iz priloženog EAP projekta. Dodatni detalji o profilu i finalnom izvozu nalaze se u [uputstvu za profil](docs/SCHEMA_COMPOSER.md).

## Arhitektura

```mermaid
flowchart LR
    A[Web UI / Swagger] --> B[APIFlask REST API]
    B --> C[Servisni sloj]
    C --> D[RDFLib graf]
    C --> E[SHACL validacija]
    C --> F[Difference Model]
    F --> H[Istorija i verzije]
    D --> G[(Lokalno skladište)]
    H --> G
    E --> D
```

Podaci se obrađuju u servisnom sloju, a rute ne menjaju graf neposredno. Promena se najpre primenjuje na privremenu kopiju grafa; tek nakon uspešne provere postaje aktivna verzija. Istorija se upisuje atomskom zamenom JSON datoteke, dok neizmenjeni osnovni model i originalni CIMXML fajlovi promena omogućavaju rekonstrukciju stanja.

## REST API

| Metoda | Ruta | Opis |
| :--- | :--- | :--- |
| GET | `/health` | Status aplikacije |
| POST / GET | `/profiles` | Učitavanje / izvoz RDFS profila |
| GET | `/profiles/snippets` | CIMXML šabloni po klasi |
| POST | `/data` | Učitaj puni model |
| GET | `/data/{format}` | Izvoz xml, ttl, nt, trig, nq |
| GET | `/resources/{uid}` | GetValues |
| GET | `/resources/{uid}/extent` | GetExtentValues |
| GET | `/resources/{uid}/related` | GetRelatedValues |
| GET | `/resources/descendent-values` | GetDescendentValues |
| POST | `/sparql` | SELECT ili ASK upit |
| GET | `/reports` | Lista izveštaja |
| GET | `/reports/{name}` | Izveštaj sa paginacijom |
| POST | `/validation` | Privremena SHACL validacija |
| POST | `/validation/shapes` | Sačuvaj i primeni SHACL pravila |
| POST | `/differences` | Proveri Difference Model bez izmene |
| POST | `/differences/forward` | Primenjuje ispravnu promenu |
| POST | `/differences/reverse` | Poništava poslednju promenu |
| GET | `/history` | Paginirana istorija aktivnih promena |

Svi upload zahtevi koriste multipart/form-data sa poljem `file`. Izveštaji i istorija koriste `limit`, `offset` i zaglavlje `X-Total-Count`. Podržani su izveštaji `type-counts`, `duplicate-names` i `children-counts`.

Primer SPARQL zahteva za `POST /sparql`:

```json
{
  "query": "SELECT ?id ?name WHERE { ?id a cim:PowerTransformer ; cim:IdentifiedObject.name ?name . } ORDER BY ?id"
}
```

## Demonstracija promene modela

Učitaj demo profil, model i SHACL pravila (početna verzija `FTN6_v1`). Fajlovi iz `fixtures/differences/` služe za proverljivu demonstraciju:

| Fajl | Očekivani ishod |
| :--- | :--- |
| `01-valid-rename.xml` | Menja naziv PT_1; verzija v2 |
| `02-valid-rated-u.xml` | Menja ratedU prvog namotaja; verzija v3, nakon v2 |
| `invalid-shacl.xml` | Negativan nazivni napon se odbija; v1 ostaje |
| `invalid-version.xml` | Neispravna prethodna verzija se odbija |
| `invalid-precondition.xml` | Neispunjen preduslov se odbija |
| `invalid-profile.xml` | Nepoznato svojstvo se odbija |

```mermaid
flowchart LR
    V1["FTN6_v1 · početni model"] -->|Forward 01| V2["FTN6_v2 · novo ime"]
    V2 -->|Forward 02| V3["FTN6_v3 · novi napon"]
    V3 -->|Reverse| V2
    V2 -->|Reverse| V1
    V1 -.->|Neispravan model razlika| X["409 · bez promene"]
```

U Swagger-u možeš najpre poslati fajl na `POST /differences` i proveriti `valid`, a zatim na `POST /differences/forward`. Nakon izmene proveri resurs i `GET /history`. Za poništavanje koristi `POST /differences/reverse`. Pogledaj [detaljno uputstvo za demonstraciju](docs/DEMO.md).

### SHACL i integritet

Sačuvani SHACL oblici koriste se automatski pri Difference Model validaciji. Kada je prethodno stanje validirano i pravila koriste podržane jednokoračne putanje, validacija se ograničava na izmenjene resurse i njihovo direktno/inverzno susedstvo pre i posle promene. Za nepoznato početno stanje, složene putanje, promene hijerarhije ili globalne SPARQL uslove automatski se validira ceo kandidat grafa.

Dodatna pravila, kao što su pozitivan nazivni napon ili `lowStep ≤ neutralStep ≤ highStep`, predstavljaju demonstracione domenske pretpostavke. Bez učitanih SHACL oblika Difference Model prolazi provere verzije, trojki, preduslova i RDFS profila, ali ne i SHACL proveru. Za punu demonstraciju uvek učitaj priložene oblike.

## Struktura projekta

```text
MPPM_FTN_6/
├── app.py
├── api/
│   ├── contracts.py
│   └── routes/
├── application/
│   ├── cim_profile/           # RDFS profil i konformnost
│   ├── services/              # GDA, SPARQL, izveštaji, promene
│   ├── shacl_validator/
│   ├── difference_model.py
│   ├── reports_cache.py
│   └── store.py
├── fixtures/
│   ├── differences/          # pozitivni i negativni primeri
│   ├── queries/
│   ├── FTN_6.rdf
│   ├── FTN_6-model.xml
│   └── FTN_6-shapes.ttl
├── templates/                 # Web interfejs
├── static/
├── tests/
├── docs/
├── build.ps1
├── build_exe.py
├── requirements.txt
└── .github/workflows/ci.yml
```

Direktorijum `storage/` kreira se automatski i nije deo Git repozitorijuma. Novo učitavanje punog modela zamenjuje stari model i resetuje aktivnu istoriju. Originalni fajlovi ranijih razlika mogu ostati lokalno radi analize.

## Testiranje i Windows distribucija

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

37 automatizovanih testova pokrivaju učitavanje i izvoz, GDA, SPARQL, keširanje, SHACL, Difference Model, oporavak istorije, poništavanje i web rute.

Za lokalnu Windows izgradnju u PowerShell-u:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Nakon uspešne izgradnje pokreni `dist\mppm.exe` i otvori web adresu iz odeljka za pokretanje. Alternativno, workflow **Test and build** na GitHub Actions pokreće testove i gradi Windows artefakt **mppm-windows**. Windows binarna datoteka se generiše na Windows-u; ovaj repozitorijum sadrži izvorni kod i build skriptu, a ne unapred izgrađeni Windows EXE. PyInstaller paket je izgrađen i funkcionalno proveren na Linux-u (demo, SHACL, web rute, izveštaji, forward, istorija i reverse). Windows build nije pokrenut u ovom okruženju.

## Napomene

- Priloženi RDFS profil je radna rekonstrukcija prema stvarnom FTN_6 dijagramu, **ne zvaničan Schema Composer eksport**. Za predaju ga proveriti i izvesti u Enterprise Architect-u. 
- Primeri su sintetički podaci za akademsku demonstraciju, ne projektovanje stvarne elektroenergetske mreže.
- Aplikacija je namenjena lokalnom radu i odbrani projekta; nije konfigurisan produkcioni server niti višekorisnička autentifikacija.

**Tehnologije:** Python · Flask / APIFlask · RDFLib · SPARQL · pySHACL · HTML/CSS/JavaScript · PyInstaller.
