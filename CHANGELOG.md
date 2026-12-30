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
