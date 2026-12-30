# MPPM – FTN_6 (faza 2)

Predmet: Modeli podataka u pametnim mrežama, 2026/27.

Ovo je druga faza (približno 50% planiranog obima rada, **ne zvaničan obračun bodova**). Nastavlja se direktno na prethodnu verziju od 30%. Zadržana je originalna struktura: API rute, servisni sloj, RDF graf i perzistencija. U fazi 2 implementirane su četiri GDA metode i SPARQL servis.

## Tema i profil

Iz dostavljenog `MPPM_projekti.eap` identifikovan je dijagram `MPPM_Projects → FTN_6` (Diagram_ID 11082). Profil predstavlja energetske transformatore sa terminalima, priključnim čvorovima, namotajima i regulatorima odnosa.

Model ima 12 domenskih klasa. Kao konkretne klase u ovom profilu odabrane su pet završnih klasa u hijerarhiji:

| Klasa | Broj instanci u testnom modelu |
| --- | ---: |
| ConnectivityNode | 4 |
| Terminal | 8 |
| PowerTransformer | 4 |
| PowerTransformerEnd | 8 |
| RatioTapChanger | 4 |

Bazne klase u profilu su IdentifiedObject, PowerSystemResource, Equipment, ConductingEquipment, ACDCTerminal, TransformerEnd i TapChanger. Uključeno je 42 prikazana atributa, pet parova asocijacija, odgovarajući primitivni i numerički CIM tipovi, i enumeracije PhaseCode, WindingConnection i TransformerControlMode. Sedam atributa TransformerEnd skriveno je u prikazu FTN_6 (AttPub=0), pa nisu uključeni u ovaj profil. Nasleđivanje i asocijacije te klase jesu uključeni.

### Asocijacije iz dijagrama

| Prva klasa | Druga klasa | Kardinalitet prve | Kardinalitet druge |
| --- | --- | --- | --- |
| PowerTransformer | PowerTransformerEnd | 0..1 | 0..* |
| TransformerEnd | RatioTapChanger | 1 | 0..1 |
| TransformerEnd | Terminal | 0..* | 0..1 |
| Terminal | ConnectivityNode | 0..* | 0..1 |
| Terminal | ConductingEquipment | 0..* | 1 |

Primer: svaki Terminal referiše svoj ConductingEquipment (ovde PowerTransformer); svaki RatioTapChanger referiše TransformerEnd (ovde PowerTransformerEnd). Veze se zapisuju kao RDF URI reference. Krajevi transformatora su upareni sa terminalima i čvorovima; svaka od četiri jedinice ima po dva namotaja i jedan regulator.

**Napomena o Schema Composer-u:** `fixtures/FTN_6.rdf` je radni RDFS profil napravljen direktno prema stvarnom dijagramu iz EAP baze, a nije zvaničan eksport iz Enterprise Architect Schema Composer-a. Za finalnu predaju treba ponoviti izbor tih klasa, atributa i asocijacija u Schema Composer-u i proveriti/izvesti zvaničan profil. Izbor konkretnih klasa je odluka za ovu fazu; proveriti ga u svom EA profilu. Sintetičke inženjerske vrednosti u modelu služe demonstraciji strukture, ne projektovanju realne električne mreže.

## Šta je urađeno

- Učitavanje i izvoz RDFS profila.
- Generisanje CIMXML šablona po konkretnoj klasi (sa ili bez tipiziranih literala).
- Učitavanje CIMXML (`.xml`, `.rdf`, `.cimxml`), Turtle (`.ttl`) i N-Triples (`.nt`).
- Provera usklađenosti učitanog modela sa profilom; neispravan model ne menja prethodni graf.
- Izvoz svih pet formata: CIMXML, Turtle, N-Triples, TriG i N-Quads.
- Čuvanje grafa i profila na disku, reset verzija/istorije pri učitavanju novog punog modela i invalidacija keša.
- Testni podaci: ukupno 28 mrežnih resursa (391 RDF trojka, uključujući metapodatke FullModel).
- Četiri GDA metode: GetValues, GetExtentValues, GetRelatedValues i GetDescendentValues.
- SPARQL SELECT/ASK nad lokalnim RDF grafom i paginacija rezultata.
- Ukupno 14 automatizovanih testova (5 iz faze 1 i 9 iz faze 2).

## Pokretanje na Windows-u

Raspakuj ZIP, otvori PowerShell u direktorijumu koji sadrži `app.py` i pokreni:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Ako komanda `py` nije dostupna, koristi `python` umesto `py`.

Za Linux/macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Otvoriti Swagger UI: http://127.0.0.1:5000/docs

## Demonstracija faze 1 kroz Swagger

1. `GET /health` — proveri da li API radi.
2. `POST /profiles` — priloži `fixtures/FTN_6.rdf`. Očekuje se 5 konkretnih klasa; polje `classes` uključuje i tipove.
3. `GET /profiles` — vrati učitani RDFS.
4. `GET /profiles/snippets?use_types=true` — preuzmi CIMXML šablon. Uporedi rezultat sa `fixtures/FTN_6-snippets.xml`. Kada se koristi šablon, prazne opcione vrednosti treba popuniti ili izostaviti; šablon sam nije kompletan model.
5. `POST /data` — priloži `fixtures/FTN_6-model.xml`; očekuje se uspešno učitavanje, 391 trojka i prazna lista upozorenja.
6. Proveri izvoz na `GET /data/xml`, `GET /data/ttl`, `GET /data/nt`, `GET /data/trig`, `GET /data/nq`. Za TriG i N-Quads koristi se imenovani graf `http://example.org/model`.
7. Preuzeti Turtle ili N-Triples ponovo učitaj kroz `POST /data`.

Učitani profil i model čuvaju se u lokalnom direktorijumu `storage/`, koji se pravi automatski. Novo učitavanje celog modela zamenjuje prethodni model. Aplikacija pri ponovnom pokretanju čita sačuvano stanje.

## Demonstracija faze 2 kroz Swagger

Najpre učitaj RDFS profil i CIMXML model kao u fazi 1.

| GDA metoda | HTTP zahtev | Očekivani rezultat |
| --- | --- | --- |
| GetValues | GET /resources/PT_1 | jedan PowerTransformer sa atributima i vezama |
| GetExtentValues | GET /resources/PT_1/extent | sva 4 transformatora istog konkretnog tipa |
| GetExtentValues po klasi | GET /resources/Terminal/extent | svih 8 terminala |
| GetRelatedValues | GET /resources/PT_1/related | dva namotaja i dva terminala |
| GetDescendentValues | GET /resources/descendent-values | resursi do kojih vodi zadati put |

Svaki opis resursa ima ključeve `uid`, `type`, `attributes`, `associations` i `enumerations`. Za asocijacije višestrukog kardinaliteta rezultat je lista, a za obične jednostruke veze jedna vrednost. Prazna svojstva se ne dodaju u mapu. Ako je veza u CIMXML-u zapisana samo sa jedne strane, inverzna se dobija iz CIM profila bez menjanja RDF grafa. Nepostojeći UID vraća 404 kod prve tri metode. U GetExtentValues može se navesti i naziv CIM klase; tada se uključuju njene izvedene klase.

### GetDescendentValues

U Swagger-u popuni:

- sources: `PT_1`
- path: `ConductingEquipment.Terminals`, zatim `Terminal.ConnectivityNode`
- tail: prazno
- properties: `IdentifiedObject.name`

Rezultat: dva čvora, CN_1 i CN_2, samo sa izabranim atributom (UID i tip su uvek prisutni). Za višestruke parametre koristi ponovljene vrednosti:

```text
GET /resources/descendent-values?sources=PT_1&path=ConductingEquipment.Terminals&path=Terminal.ConnectivityNode&properties=IdentifiedObject.name
```

`path` je uređen niz koraka; poštuju se oba smera asocijacije. `tail` je skup veza koje se prate rekurzivno od kraja putanje. Skup posećenih resursa sprečava beskonačnu petlju. Sa praznim `properties` vraćaju se sva pronađena svojstva. Nepostojeći izvori se preskaču.

### SPARQL

U Swagger-u otvori `POST /sparql`, postavi limit i offset, pa u JSON telo unesi:

```json
{
  "query": "SELECT ?id ?name WHERE { ?id a cim:PowerTransformer ; cim:IdentifiedObject.name ?name . } ORDER BY ?id"
}
```

API automatski poznaje prefikse cim, m, rdf, rdfs, owl, xsd, md i dm; moguće je koristiti i eksplicitne PREFIX deklaracije.

- `limit=2&offset=0`: prva dva transformatora.
- `limit=2&offset=2`: sledeća dva transformatora.
- ASK: `ASK { m:PT_1 a cim:PowerTransformer }` vraća true.
- Dodatni primeri su u `fixtures/queries/`.

Rezultat se vraća u standardnom SPARQL Results JSON formatu; URI reference, datatipovi i odsutne OPTIONAL vrednosti ostaju očuvani. Paginacija se primenjuje na rezultat upita (posle njegovog LIMIT/OFFSET, ako postoje). Za stabilan redosled između stranica koristiti ORDER BY. API je namenjen SELECT i ASK upitima nad učitanim grafom: UPDATE, CONSTRUCT, DESCRIBE, SERVICE i FROM nisu podržani na ovoj ruti. SPARQL ne menja mrežu; izvedene/inverzne veze GDA servisa nisu dodatne RDF trojke u grafu.

### Fajlovi dodati/izmenjeni u fazi 2

- `application/services/resource_service.py` – GDA implementacija.
- `application/services/sparql_service.py` – lokalni SPARQL i paginacija.
- `tests/test_phase2.py` – novi testovi ruta i graničnih slučajeva.
- `fixtures/queries/` – primeri SPARQL upita.

## Kako prolazi zahtev kroz kod

`POST /data` → `api/routes/data_routes.py` → `application/services/data_service.py` → parsiranje u privremeni RDF graf → tipizacija i provera profila → `application/store.py` → JSON odgovor.

- `application/cim_profile/cim_profile.py`: čita RDFS, pronalazi klase/atribute, nasleđivanje i tipove.
- `application/snippet_generator.py`: generiše CIMXML isečke.
- `application/cim_profile/conformance.py`: proverava klase, atribute, tipove, reference i kardinalitete; kod veze zapisane na oba kraja ista referenca ne broji se dvaput.
- `application/services/profile_service.py`: upravlja učitavanjem, izvozom profila i isečcima.
- `application/services/data_service.py`: učitava i serijalizuje RDF podatke.
- `application/store.py`: trenutno stanje mreže, disk i keš (postojeća osnova).

## Testovi

Iz istog direktorijuma:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Testiraju se sve funkcionalnosti prethodne faze, četiri GDA metode, filtriranje svojstava, ciklusi pri obilasku grafa, SPARQL SELECT/ASK, paginacija, i odbijanje nevalidnih i eksternih upita. Testovi koriste privremene direktorijume pa ne brišu stvarne podatke korisnika.

Testirano na Python 3.12 uz Flask 3.1.3, APIFlask 3.1.3, RDFLib 7.6.0 i pySHACL 0.40.2. Postoje upozorenja o zastarelim internim RDFLib metodama u bibliotekama za TriG/N-Quads; ne blokiraju izvoz niti testove.

## Ostaje za narednu fazu

- zvaničan Schema Composer eksport i verifikacija konačnog profila;
- tri predefinisana izveštaja, finalizacija keširanja i paginacije;
- SHACL oblici i validacija;
- primeri ispravnog i neispravnog modela razlika, primena, istorija i reverse;
- Windows mppm.exe preko PyInstaller-a;
- opciono: GUI sa prikazom grafa i API akcijama za viši broj bodova.

Rute i servisni moduli iz početnog projekta koji još nisu implementirani ostavljeni su kao TODO; zato Swagger prikazuje i operacije koje u ovoj fazi još ne rade.
