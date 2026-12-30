# HA Notification Manager

Integrare personalizată pentru Home Assistant și aplicația Companion. Fiecare telefon primește o destinație stabilă și un număr de locuri pentru notificări obișnuite. Dacă schimbi telefonul, poți păstra aceeași entitate în automatizări.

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
