## 1.3.1

- Notificările Android cu `priority: high` și `ttl: 0` își păstrează prioritatea și folosesc canalul, grupul și limita categoriei. Mesajele iOS sensibile la timp, cele persistente și cele cu cronometru participă și ele la rotație.
- Alarmele critice Android și iOS rămân separate, fără să schimbe poziția următoarei notificări. Categoria Generale are propriul grup pe telefon. Categoriile cu limita 0 grupează fără să înlocuiască mesaje.
- Se păstrează comenzile Companion, TTS și opțiunile explicite `bypass`, `tag` și `group`. Setările, automatizările și notificările deja afișate rămân intacte.

## 1.3.0

- Meniul telefonului rămâne deschis după salvare, asociere sau ștergere. Ultima operație apare prima și poți închide sesiunea cu **Finalizare**.
- Un canal Android personalizat nou primește o notificare de creare. Eliminarea ultimei asocieri din manager trimite comanda de ștergere doar telefonului respectiv. Canalele interne, cele partajate și cele pentru alarme sunt protejate.
- Dacă serviciul Companion este indisponibil, poți reîncerca sincronizarea din același meniu. Instalarea și repornirea nu generează notificări de configurare.

## 1.2.2

- Toate formularele folosesc acum butoane potrivite acțiunii, în română și engleză. Pentru o categorie existentă, **Modifică** deschide detaliile, iar **Salvează** aplică schimbările.
- **Șterge** deschide ecranul de confirmare. Categoria se șterge numai dacă bifezi confirmarea și apeși **Confirmă ștergerea**.
- **Salvează** apare și la adăugarea unei categorii sau destinații și la configurarea telefonului și a limitelor.

## 1.2.1

- În **Automatizări și categorii**, butonul **Schimbă** deschide alegerea categoriei. **Salvează** aplică modificarea după bifarea confirmării. Niciunul dintre butoane nu trimite notificări.
- Etichetele sunt disponibile în română și engleză. Actualizarea păstrează automatizările, destinațiile, categoriile, limitele și contoarele.

## 1.2.0

- Meniul **Automatizări și categorii** identifică notificările fiecărui telefon din automations.yaml, inclusiv în automatizările oprite. Mesajele din Generale sunt evidențiate.
- Alegerea confirmată modifică direct categoria în automatizare. Sunt separate canalele de zi și de noapte și se poate configura un singur destinatar al unei notificări comune.
- Validare înainte de salvare, verificare la reîncărcarea automatizării și restaurare la eșec dacă fișierul nu s-a modificat între timp.
- Corecție pentru titlurile din setări în română și engleză. Instalarea păstrează destinațiile, categoriile, limitele și automatizările existente.

## 1.1.0

- Categorii și limite independente pentru fiecare telefon. Totalul implicit este de 45 de locuri.
- Meniu pentru adăugare, editare, activare, dezactivare și ștergere cu confirmare. Numele afișat se poate schimba fără modificarea codului din automatizări.
- Câmpul opțional `category` în acțiunea `notification_manager.send`, grupuri de notificări distincte și canale Android configurabile.
- Limita 0 permite mesaje fără înlocuire. Un cod necunoscut sau dezactivat returnează o eroare explicită.
- Actualizarea de la 1.0.0 păstrează entitățile, limita și poziția mesajelor generale. Nu rescrie automatizările.

## 1.0.0

- Configurarea din interfața Home Assistant a câte unei destinații pentru fiecare telefon Companion.
- Rotație independentă de la 1 la 100 de locuri, cu 3 implicit. Poziția se păstrează după reîncărcare.
- Acțiuni pentru mesaje simple și opțiuni Companion, inclusiv imagini și butoane.
- Protejarea identificatorilor existenți și a alertelor marcate explicit. Automatizările existente rămân neschimbate.
- Interfață în română și engleză.
