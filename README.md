# HA Notification Manager

Integrare personalizată pentru Home Assistant și aplicația Companion. Fiecare telefon primește o destinație stabilă și un număr de locuri pentru notificări obișnuite. Dacă schimbi telefonul, poți păstra aceeași entitate în automatizări.

## Categorii în versiunea 1.1.0

Deschide **Setări → Dispozitive și servicii → HA Notification Manager**. Apasă rotița din dreptul telefonului. Setările sunt independente pentru fiecare destinație.

- **Telefon, limită totală și Generale** permite schimbarea telefonului, a limitei totale (1–100) și a numărului de locuri pentru mesajele fără categorie.
- **Vezi sau modifică o categorie** afișează numele, codul pentru YAML și limita. Poți modifica limita, canalul Android, numele și starea activă. Codul rămâne același.
- **Adaugă o categorie** creează un cod din numele inițial. După salvare, verifică în listă codul exact și introdu-l în câmpul `category`.
- **Șterge o categorie** cere confirmare. Ștergerea, dezactivarea sau reducerea limitei nu retrag mesaje deja trimise. Trimiterile către un cod inexistent sau o categorie dezactivată eșuează explicit.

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

- Instalarea nu modifică automatizările. Apelurile directe `notify.mobile_app_…` rămân independente. Pentru alertele de siguranță păstrează traseul direct deja testat.
- Pentru a evita rotația explicit adaugă `bypass: true` la nivelul lui `message`. Conținutul textului nu determină dacă o alertă este critică.
- Notificările cu `tag` sau `group` propriu, comenzile Companion recunoscute, TTS, mesajele persistente, Android cu `priority: high` și `ttl: 0`, fluxurile de alarmă și mesajele iOS marcate critice sau sensibile la timp se transmit în afara rotației. Astfel, totalul vizibil poate depăși limita.
- În Instrumente pentru dezvoltatori → Stări, verifică atributele entității. `destination` indică telefonul, `limit` arată câte locuri sunt alocate și `next_slot` arată următoarea poziție. Dacă acțiunea telefonului ridică o eroare, următorul mesaj refolosește poziția.
- Vezi [cum înlocuiește Companion notificările](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing).

## Teste locale

```sh
python -m unittest discover -s tests -v
```

Testele folosesc destinații simulate.
