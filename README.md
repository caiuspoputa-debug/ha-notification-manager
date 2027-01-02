# HA Notification Manager

Integrare personalizată pentru Home Assistant și aplicația Companion. Fiecare telefon primește o destinație stabilă și un număr de locuri pentru notificări obișnuite. Dacă schimbi telefonul, poți păstra aceeași entitate în automatizări.

## Prioritate și grupare · 1.3.1

Mesajele cu `priority: high` și `ttl: 0` păstrează aceste valori și folosesc același grup și aceleași locuri ca mesajele obișnuite din categoria respectivă, pe fiecare telefon. De exemplu, pornirile și opririle din categoria Încălzire apar în același grup chiar dacă au titluri diferite. La o limită de 3, al patrulea mesaj înlocuiește primul. Limita 0 permite gruparea fără înlocuire. Telefonul decide cum afișează grupul pliat sau extins.

Alarmele cu `critical: true`, `alarm_stream`, `alarm_stream_max` sau marcajele critice iOS rămân separate și nu consumă locuri. Mesajele iOS `time-sensitive` urmează regulile normale ale categoriei. Actualizarea se aplică mesajelor noi și păstrează setările existente.

## Mai multe modificări în aceeași fereastră · 1.3.0

Apasă rotița telefonului. După o salvare sau o ștergere confirmată, revii în meniul aceluiași telefon. Operația pe care tocmai ai folosit-o apare prima, când mai este disponibilă. Poți continua cu altă categorie, cu limitele sau cu asocierile din automatizări. **Finalizare** închide meniul. Fiecare salvare se aplică imediat și rămâne valabilă chiar dacă închizi fereastra cu ×.

### Canale Android

1. Alege **Adaugă o categorie** și scrie, de exemplu, **Irigatii**. Dacă lași câmpul **Canal Android** liber, pe Android se folosește numele categoriei. Poți alege și un alt nume de canal. Scrie `General` pentru canalul implicit.
2. Când apare un canal personalizat nou în configurația telefonului, managerul îi trimite direct o notificare vizibilă, de exemplu „Categoria «Irigatii» a fost creată.” Aplicația Companion creează canalul la primire. Acest mesaj nu modifică pozițiile de rotație.
3. La redenumirea categoriei, codul YAML și canalul existent se păstrează. Pentru a schimba și canalul, modifică explicit câmpul **Canal Android**. La editare, golirea câmpului revine la canalul implicit.
4. La ștergerea confirmată a categoriei, managerul trimite `remove_channel` numai pentru ultimul utilizator al acelui canal personalizat de pe telefonul ales. Inclusiv categoriile dezactivate și canalul configurat pentru Generale contează ca utilizatori. La înlocuirea unui canal, solicitarea de creare a celui nou se trimite prima.

Canalele interne Companion, `General`, `default`, `alarm_stream` și `alarm_stream_max` sunt protejate. Actualizarea integrării, repornirea, asocierea inițială, schimbarea telefonului și modificările de limite nu trimit comenzi de canal. Detectarea Android folosește înregistrarea Companion. Un dispozitiv iOS sau cu sistem neidentificat nu primește aceste comenzi.

**Dacă apare ⚠ Android**, verifică disponibilitatea telefonului și alege **Reîncearcă sincronizarea Android** înainte de a închide meniul. Reîncercarea este disponibilă în sesiunea curentă. HA poate confirma trimiterea, iar pe telefon poți verifica rezultatul în categoriile de notificări ale aplicației. Android poate elimina și mesajele afișate pe un canal șters. Apelurile directe din alte aplicații sau automatizări pot recrea canalul dacă îl folosesc din nou. [Cum gestionează Companion canalele Android](https://companion.home-assistant.io/docs/notifications/notifications-basic/#notification-channels).

## Automatizări și categorii

1. În **Setări → Dispozitive și servicii → HA Notification Manager**, apasă rotița telefonului. Dacă ai nevoie de o categorie nouă, creeaz-o mai întâi cu **Adaugă o categorie**.
2. Deschide **Automatizări și categorii**. Lista se reconstruiește când o deschizi și include automatizările dezactivate. Cele din Generale apar primele, marcate cu ⚪. Un mesaj fără o categorie explicită se află tot aici.
3. Alege automatizarea. Dacă folosește canale ori categorii diferite, de exemplu zi și noapte, alege rândul dorit. Numărul de lângă × arată câte acțiuni similare vor fi modificate împreună. Apasă **Schimbă** pentru a deschide alegerea categoriei.
4. Verifică telefonul și canalul, alege categoria activă, bifează confirmarea și apasă **Salvează**. Acești pași nu trimit notificări. La următoarea rulare se aplică noua categorie. Dacă editorul YAML era deja deschis, reîncarcă pagina înainte de alte editări.

**Ce se schimbă în YAML?** Pentru un singur destinatar se actualizează câmpul `data.category` al acțiunii `notification_manager.send`. Pentru o acțiune comună sau o categorie calculată, `data.category_by_target` păstrează alegerea pentru fiecare telefon separat. Opțiunea **↩ YAML** revine la regula comună. De exemplu, această acțiune trimite în categoria Sistem doar pentru Alex, iar pentru Sam folosește Generale.

```yaml
action: notification_manager.send
target:
  entity_id: [notify.alex, notify.sam]
data:
  category: generale
  category_by_target:
    notify.alex: sistem
  message: "Verificare încheiată."
```

Un canal Android indicat explicit în mesaj rămâne prioritar. Rămân intacte și imaginile, butoanele, identificatorii și regulile speciale de mai jos. Schimbarea limitei sau a numelui unei categorii se aplică prin codul ei stabil, fără rescrierea automatizărilor. **Instalarea nu face modificări în fișier.**

Editorul identifică acțiunile din `automations.yaml` cu un ID de automatizare unic, destinație explicită, listă de entități sau `{{ repeat.item }}` dintr-o listă fixă. Include ramuri condiționale, bucle și secvențe paralele. Scripturile externe, pachetele, apelurile directe către Companion și destinațiile construite din șabloane arbitrare nu apar automat. Pentru o automatizare nouă alege acțiunea **HA Notification Manager → Trimite notificare** și telefonul dorit.

Nu edita simultan fișierul în altă fereastră. La confirmare, integrarea verifică versiunea și starea automatizării, validează în HA, scrie atomic și cere reîncărcarea acelui ID. În cazul unei erori de reîncărcare încearcă restaurarea dacă fișierul nu a fost modificat între timp. Automatizările în curs, cele cu `initial_state` și fișierele cu aliasuri YAML, directive speciale ori structură ambiguă nu sunt editate. Păstrează un backup înainte de modificări.

## Categorii și limite

Deschide **Setări → Dispozitive și servicii → HA Notification Manager**. Apasă rotița din dreptul telefonului. Setările sunt independente pentru fiecare destinație.

- **Telefon, limită totală și Generale** permite schimbarea telefonului, a limitei totale (1–100) și a numărului de locuri pentru mesajele fără categorie.
- **Vezi sau modifică o categorie** afișează numele, codul pentru YAML și limita. Poți modifica limita, canalul Android, numele și starea activă. Codul rămâne același.
- **Adaugă o categorie** creează un cod din numele inițial. După salvare, verifică în listă codul exact și introdu-l în câmpul `category`.
- **Șterge o categorie** cere confirmare. Verifică asocierile din automatizări înainte de ștergere. Trimiterile către un cod inexistent sau o categorie dezactivată eșuează explicit.

| Categoria inițială | Cod | Locuri |
|---|---|---:|
| Generale | `generale` sau câmp omis | 3 implicit, ori limita anterioară |
| Poartă | `poarta` | 10 |
| Frigate | `frigate` | 15 |
| Sonerie | `sonerie` | 5 |
| Sistem | `sistem` | 5 |
| Inundație | `inundatie` | 0 |
| Incendiu | `incendiu` | 0 |

În configurația inițială sunt alocate 38 din 45 de locuri. La actualizare se păstrează locurile generale și poziția din 1.0.0. Dacă nu mai este loc pentru un profil implicit, acesta pornește dezactivat. Suma limitelor active trebuie să încapă în limita telefonului. **Limita 0** trimite fără înlocuire și nu ocupă locuri. Această opțiune nu activează automat alerte critice, sunet special sau prioritate.

### Exemplu cu o categorie

```yaml
action: notification_manager.send
target:
  entity_id: notify.alex
data:
  category: poarta
  title: "Poartă"
  message: "Poarta s-a deschis."
```

Dacă alegi 3 locuri pentru Poartă, al patrulea mesaj de la Poartă îl înlocuiește doar pe primul din Poartă. Fiecare telefon și categorie are propriul identificator de grup și propriile etichete de înlocuire pentru mesajele obișnuite. Mesajele generale păstrează identificatorii versiunii 1.0.0.

**Canalul Android** stabilește în ce categorie a telefonului ajunge mesajul. Copiază numele exact al canalului existent pentru a reutiliza setările acestuia. Un canal nou se creează când telefonul primește prima notificare care îl folosește. Alege sunetul și vibrațiile pe telefon, conform [documentației Companion](https://companion.home-assistant.io/docs/notifications/notifications-basic/#notification-channels). Un canal indicat explicit în opțiunile mesajului are prioritate. Mesajele protejate cu date proprii sunt transmise nemodificate.

**Pozițiile** sunt vizibile în atributele entității. `limit` și `next_slot` se referă la Generale. `categories` prezintă categoriile cu limita, canalul, starea și următoarea poziție. `allocated_slots` și `total_limit` arată câte locuri au fost alocate și câte sunt permise.

## Cum funcționează

La o limită de **3**, managerul trimite toate mesajele. Pentru mesajul 4 refolosește identificatorul (`tag`) mesajului 1, iar pentru 5 pe cel al mesajului 2. Dacă notificările anterioare sunt încă afișate și telefonul acceptă înlocuirea, după primele patru trimiteri rămân mesajele 2, 3 și 4. Dacă ai șters deja mesajul 1, mesajul 4 apare ca notificare nouă.

Fiecare destinație are propriul contor. Integrarea salvează în Home Assistant poziția următoare după ce acțiunea Companion se încheie fără eroare. Nu stochează un istoric al conținutului mesajelor. Home Assistant poate înregistra separat apelurile în urmele de execuție. Contorul nu măsoară mesajele necitite, iar trimiterea nu confirmă afișarea pe ecran.

## Instalare prin HACS

1. Înregistrează telefonul în aplicația Home Assistant Companion. Verifică dacă acțiunea sa `notify.mobile_app_…` există în Instrumente pentru dezvoltatori → Acțiuni.
2. În HACS deschide meniul ⋮ → Depozite personalizate. Adaugă `https://github.com/caiuspoputa-debug/ha-notification-manager` ca **Integrare**.
3. Caută **HA Notification Manager** în HACS și descarcă versiunea dorită. Dacă HACS cere o repornire, verifică întâi configurația și repornește Home Assistant Core.
4. În Setări → Dispozitive și servicii → Adaugă integrare, caută **HA Notification Manager**.
5. Scrie un nume, de exemplu **Alex**, selectează telefonul și alege între 1 și 100 de locuri. Repetă pentru fiecare telefon. Un telefon poate avea o singură destinație.
6. Verifică ID-ul entității create. În exemplul de mai jos este `notify.alex`. Din rotița de configurare poți schimba destinația fizică sau limita. Reducerea limitei nu elimină notificările deja afișate.

## Exemplu de acțiune

În Instrumente pentru dezvoltatori → Acțiuni, folosește modul YAML și înlocuiește entitatea din exemplu cu cea creată în instalația ta.

```yaml
action: notification_manager.send
target:
  entity_id: notify.alex
data:
  title: "Test"
  message: "Acesta este primul mesaj."
```

Pentru notificări simple poți folosi și `notify.send_message` cu aceeași entitate. Pentru opțiunile Companion, folosește acțiunea integrării și un al doilea câmp `data`.

```yaml
action: notification_manager.send
target:
  entity_id: notify.alex
data:
  title: "Imagine"
  message: "Imagine de test"
  data:
    image: "/local/example.jpg"
```

## Excepții și diagnostic

- Apelurile directe `notify.mobile_app_…` rămân independente. Testează separat livrarea alertelor de siguranță.
- Pentru a evita rotația explicit adaugă `bypass: true` la nivelul lui `message`. Conținutul textului nu determină dacă o alertă este critică.
- Dacă automatizarea stabilește deja un `tag` sau `group` propriu, ea controlează înlocuirea sau gruparea. Managerul respectă aceste valori, inclusiv pentru actualizările unui eveniment de cameră. Comenzile Companion și TTS sunt transmise direct. Opțiunile `sticky`, `persistent` și `chronometer` se păstrează și, singure, nu scot mesajul din rotație.
- În Instrumente pentru dezvoltatori → Stări, verifică atributele entității. `destination` indică telefonul, `limit` arată câte locuri sunt alocate și `next_slot` arată următoarea poziție. Dacă acțiunea telefonului ridică o eroare, următorul mesaj refolosește poziția.
- Vezi [cum înlocuiește Companion notificările](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing).

## Teste locale

```sh
python -m unittest discover -s tests -v
python tests/ha_flow.py
```

Testele folosesc destinații simulate. Prima comandă necesită PyYAML. A doua necesită Home Assistant Core și rulează cu o configurație temporară.
