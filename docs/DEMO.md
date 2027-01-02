# Uputstvo za demonstraciju

## 1. Početno stanje
1. Pokreni aplikaciju po README uputstvu.
2. U web aplikaciji klikni **Učitaj demo model** ili redom kroz Swagger:
   - `POST /profiles`: `fixtures/FTN_6.rdf`
   - `POST /data`: `fixtures/FTN_6-model.xml`
   - `POST /validation/shapes`: `fixtures/FTN_6-shapes.ttl`
3. Očekuj 28 resursa, 391 trojku i verziju FTN6_v1.
4. Na `GET /profiles/snippets?use_types=true` preuzmi CIMXML šablone.
5. Na `GET /data/{format}` izaberi xml, ttl, nt, trig ili nq.

## 2. GDA i SPARQL
- GET /resources/PT_1 → jedan PowerTransformer.
- GET /resources/PT_1/extent → četiri transformatora.
- GET /resources/PT_1/related → dva namotaja i dva terminala.
- GET /resources/descendent-values?sources=PT_1&path=ConductingEquipment.Terminals&path=Terminal.ConnectivityNode&properties=IdentifiedObject.name → CN_1 i CN_2.
- POST /sparql sa JSON telom iz README. Upiti iz `fixtures/queries/` sadrže dodatne primere. Za stabilnu paginaciju koristi ORDER BY. Eksterni SERVICE/FROM i SPARQL UPDATE nisu podržani.
- GET /reports/type-counts → 5 redova sa ukupno 28 instanci.
- GET /reports/children-counts → četiri transformatora sa po dva terminala.
- GET /reports/duplicate-names → prazna lista; učitaj `FTN_6-model-duplicate-names.xml` za demonstraciju dva resursa sa istim imenom, pa vrati osnovni model.

## 3. SHACL
Na ispravnom modelu POST /validation uz `FTN_6-shapes.ttl` daje conforms=true. Učitaj `FTN_6-model-invalid-shacl.xml` i ponovi validaciju: PT_1 nema ime, a PTE_1_1 ima ratedU=-110000.0. Vrati ispravan model.

POST /data proverava RDFS kompatibilnost, ali SHACL za puni model pokreće se eksplicitno. POST /validation ne menja sačuvana pravila; POST /validation/shapes ih čuva i vraća izveštaj. Dobro formirani oblici mogu biti sačuvani čak i kad trenutni podaci ne prolaze validaciju.

## 4. Difference Model
Sa učitanim SHACL pravilima i verzijom v1:
1. Pošalji `invalid-shacl.xml` na POST /differences. Očekuj valid=false i SHACL izveštaj. POST /differences/forward odbija promenu sa 409 i čuva postojeći graf i istoriju.
2. Probaj i invalid-version, invalid-precondition i invalid-profile fajlove.
3. Pošalji `01-valid-rename.xml` na POST /differences; valid=true, ali stanje i dalje v1.
4. Pošalji isti fajl na POST /differences/forward. HTTP 201, verzija v2, PT_1 dobija ime Transformator 1 - obnovljen.
5. Pošalji `02-valid-rated-u.xml` na POST /differences/forward. HTTP 201, verzija v3, PTE_1_1.ratedU=115000.
6. GET /history?limit=1&offset=1 → drugi zapis; X-Total-Count=2.
7. Ponovo pokreni aplikaciju. Model ostaje u v3 jer se primenjene razlike ponovo učitavaju iz istorije.
8. Dvaput pozovi POST /differences/reverse. Prvi poziv vraća v2, drugi v1. Treći vraća 409 jer nema više primenjenih razlika.

Fajlovi razlika koriste RDF/XML opise i podržane su i eksplicitne rdf:Statement strukture. Forward sadrži trojke za dodavanje, reverse prethodne trojke za uklanjanje, a preconditions trojke koje prethodno moraju postojati. Dodavanje identične postojeće trojke ili uklanjanje nepostojeće trojke odbija se radi tačnog poništavanja. Verzije mogu biti apsolutne URI adrese ili relativni fragmenti identifikatora.

## 5. Testiranje
`python -m unittest discover -s tests -v`

Testovi koriste privremene direktorijume; ne brišu stvarne podatke u storage.

## 6. Lokalne datoteke
Osnovni graf je u storage/model.nt, profil u storage/profile.rdf, oblici u storage/shapes.ttl, a aktivni lanac u storage/history.json. Originalni CIMXML fajlovi promena čuvaju se u storage/differences/. Za čist početak zaustavi aplikaciju i arhiviraj lokalni storage pre uklanjanja.
