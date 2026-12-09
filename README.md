# Molly&Cody Smart Feeder per Home Assistant

Integrazione custom per il **M&C Smart Feeder 6L Camera** (Molly&Cody), un feeder Tuya con telecamera.

L'integrazione Tuya ufficiale di Home Assistant vede solo la **telecamera** del feeder, ma non le funzioni da feeder (erogazione, porzioni, livello cibo). Questa integrazione si appoggia a quella ufficiale, senza account o chiavi in più, e aggiunge quello che manca.

> **Versione 0.1 = versione "esploratrice".** Non ha ancora il pulsante *Eroga*. Serve a scoprire quali datapoint usa il feeder per l'erogazione. La versione 1.0 aggiungerà il pulsante *Eroga*, il numero di porzioni e un'azione `mollycody_feeder.feed` da usare **nelle automazioni**.

## Requisiti

- Il feeder deve essere associato all'app **Tuya Smart** (o Smart Life).
- In Home Assistant deve essere già configurata l'integrazione **Tuya** ufficiale con lo stesso account, e il feeder deve comparire lì.
- Home Assistant **2026.11 o successivo**, con il **Marketplace** (l'ex HACS integrato). Sulle versioni precedenti si usa HACS: *⋮ → Repository personalizzati*, tipo *Integrazione*.

## Installazione (passo passo)

1. In Home Assistant vai su **Impostazioni → Marketplace**.
2. Nel campo per il link GitHub incolla `https://github.com/marcopiccinni/ha-mollycody-feeder` (oppure `marcopiccinni/ha-mollycody-feeder`) → **Aggiungi**. Se chiede di collegare GitHub, segui la procedura e riprova.
3. Apri **Molly&Cody Smart Feeder** → **Scarica / Installa** e conferma.
4. Vai in **Impostazioni → Sistema** → in alto a destra **⋮ → Riavvia Home Assistant** → **Riavvia**.
5. Dopo il riavvio: **Impostazioni → Dispositivi e servizi → + Aggiungi integrazione** → cerca **Molly&Cody Smart Feeder**.
6. Scegli il feeder dalla lista. Lascia **vuoto** il campo IP → **Invia**.

## Test da fare (versione 0.1)

L'app Tuya Smart mostra solo la telecamera: le funzioni del feeder sono nel pannello dell'app Molly&Cody. Il feeder però comunica comunque i suoi datapoint, quindi per il test si usa il **tasto fisico** del feeder.

1. Aspetta **2 minuti** dopo l'installazione.
2. Premi **una volta** il tasto di erogazione manuale sul feeder (vedi manuale; di solito una pressione breve eroga 1 porzione). Aspetta 1 minuto.
3. Premilo di nuovo **una volta**. Aspetta 1 minuto.
4. In Home Assistant: **Impostazioni → Dispositivi e servizi → Molly&Cody Smart Feeder** → **⋮** accanto al feeder → **Scarica diagnostica**.
5. Manda il file scaricato.

L'integrazione crea un dispositivo con lo stesso nome del feeder, collegato a quello Tuya, con questi sensori diagnostici:

| Entità | Cosa indica |
|---|---|
| Connessione locale | `Connesso` se il feeder risponde in rete locale (senza cloud) |
| Datapoint locali | quanti datapoint si leggono in rete locale (i valori sono negli attributi) |
| Datapoint cloud | datapoint grezzi ricevuti dal cloud Tuya |
| Ultima variazione datapoint | ultimo datapoint cambiato, per esempio `cloud dp 3: 0 -> 1` |

## Azioni (anche per automazioni)

- `mollycody_feeder.set_local_dp`: scrive un datapoint in rete locale (`dp`, `value`).
- `mollycody_feeder.send_cloud_command`: invia un comando tramite il cloud Tuya (`code`, `value`) e restituisce la risposta.

In 0.1 servono solo per i test. Dalla 1.0 ci sarà `mollycody_feeder.feed` con `portions`.

## Privacy

La diagnostica oscura la *local key* e gli identificativi dell'account. Il codice non contiene chiavi né dati personali.

## Note

Il progetto non è affiliato né a Molly&Cody né a Tuya. Licenza MIT.
