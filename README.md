# Molly&Cody Smart Feeder per Home Assistant

Integrazione custom per il **M&C Smart Feeder 6L Camera** (Molly&Cody), un feeder Tuya con telecamera.

L'integrazione Tuya ufficiale di Home Assistant vede solo la **telecamera** del feeder. Questa integrazione si appoggia a quella ufficiale, senza account o chiavi in più, e aggiunge le funzioni da feeder: **eroga**, **porzioni**, **ultimo pasto** e un **evento** per le automazioni. Comunica con il feeder **in rete locale**, quindi funziona anche senza internet.

La telecamera resta nel dispositivo dell'integrazione Tuya: le due integrazioni lavorano insieme.

> **Versione 0.2.1.** Alla prima prova reale (15/12/2026), dopo *Eroga* il feeder ha inviato il resoconto di un pasto da 1 porzione di origine remota: il comando (datapoint 201) viene accettato.

## Requisiti

- Il feeder deve essere associato all'app **Tuya Smart** (o Smart Life).
- In Home Assistant deve essere già configurata l'integrazione **Tuya** ufficiale con lo stesso account, e il feeder deve comparire lì.
- Feeder e Home Assistant sulla **stessa rete di casa**.

## Installazione

### Con il Marketplace (HA 2026.11+)

1. **Impostazioni → Marketplace**, poi incolla `https://github.com/marcopiccinni/ha-mollycody-feeder` e tocca **Aggiungi**.
2. Apri **Molly&Cody Smart Feeder** e tocca **Scarica / Installa**.
3. **Impostazioni → Sistema → ⋮ → Riavvia Home Assistant**.
4. **Impostazioni → Dispositivi e servizi → + Aggiungi integrazione**, cerca **Molly&Cody Smart Feeder**, scegli il feeder e lascia vuoto il campo IP.

### Senza Marketplace (Samba)

1. Scarica **Source code (zip)** dall'[ultima release](https://github.com/marcopiccinni/ha-mollycody-feeder/releases/latest) ed estrailo.
2. Copia la cartella `custom_components/mollycody_feeder` in `\\homeassistant.local\config\custom_components\` (crea `custom_components` se non c'è). Se c'è già una versione precedente, **sostituiscila**.
3. Riavvia Home Assistant. Se è la prima installazione, aggiungi l'integrazione come al punto 4 sopra.

### Senza Marketplace (Terminal)

Con l'add-on *Terminal & SSH*, sostituendo `0.2.1` con la versione voluta:

```bash
cd /config && mkdir -p custom_components && rm -rf custom_components/mollycody_feeder && wget -qO- https://github.com/marcopiccinni/ha-mollycody-feeder/archive/refs/tags/v0.2.1.tar.gz | tar xz && cp -r ha-mollycody-feeder-0.2.1/custom_components/mollycody_feeder custom_components/ && rm -rf ha-mollycody-feeder-0.2.1
```

Poi riavvia Home Assistant.

## Entità

| Entità | Cosa fa |
|---|---|
| **Eroga** (pulsante) | fa uscire il cibo, nella quantità impostata in *Porzioni* |
| **Porzioni** (numero) | porzioni usate dal pulsante *Eroga* (1–10) |
| **Pasto erogato** (evento) | scatta a ogni erogazione: programmata, dal tasto sul feeder o da HA. Attributi: `portions`, `source` |
| **Porzioni ultimo pasto** | porzioni dell'ultima erogazione |
| **Origine ultimo pasto** | *Programmato* / *Tasto sul feeder* / *Home Assistant* / *Comando remoto (app)* |
| **Ultima erogazione** | data e ora dell'ultima erogazione vista da HA |
| Diagnostica | connessione locale, datapoint grezzi, ultima variazione |

## Automazioni

Azione **`mollycody_feeder.feed`**, con il parametro facoltativo `portions` (senza, usa il valore di *Porzioni*). Restituisce le porzioni inviate.

- Se il feeder si sta riconnettendo, l'azione aspetta fino a **30 secondi** prima di dare errore.
- Un comando che non riesce a partire entro **60 secondi** viene scartato: il feeder non eroga mai ore dopo, a sorpresa.
- Funziona anche il pulsante: `button.press` sull'entità *Eroga*.

Pasto alle 8:00 con 2 porzioni:

```yaml
automation:
  - alias: "Colazione cane"
    triggers:
      - trigger: time
        at: "08:00:00"
    actions:
      - action: mollycody_feeder.feed
        data:
          portions: 2
```

Notifica quando il feeder eroga:

```yaml
automation:
  - alias: "Avviso pasto erogato"
    triggers:
      - trigger: state
        entity_id: event.m_c_smart_feeder_6l_camera_pasto_erogato
    actions:
      - action: notify.notify
        data:
          message: >
            Erogate {{ trigger.to_state.attributes.portions }} porzioni
            ({{ trigger.to_state.attributes.source }})
```

L'`entity_id` esatto dell'evento si vede nella pagina del dispositivo.

La programmazione dei pasti impostata con l'app Molly&Cody resta salvata nel feeder e continua a funzionare. Se usi le automazioni di HA per i pasti, evita di avere anche gli stessi orari nella programmazione del feeder, altrimenti il cibo esce due volte.

## Telecamera, audio e foto

- **Video:** usa l'entità camera dell'integrazione **Tuya** ufficiale (stream dal cloud, qualche secondo di ritardo). Il feeder non offre uno stream video locale standard.
- **Audio bidirezionale (parlare all'animale):** non è supportato dall'integrazione Tuya di HA; usa l'app Tuya Smart.
- **Foto all'erogazione:** il feeder scatta una foto e la carica cifrata sul cloud Tuya (riferimento nel datapoint 212). Non è scaricabile con l'integrazione Tuya di HA: foto e video si guardano nell'app Tuya Smart o nella camera dell'integrazione Tuya.

Questa integrazione si occupa solo delle funzioni da feeder; tutto ciò che riguarda la telecamera resta all'integrazione Tuya.

## Azioni di test

- `mollycody_feeder.set_local_dp`: scrive un datapoint in rete locale (`dp`, `value`).
- `mollycody_feeder.send_cloud_command`: invia un comando tramite il cloud Tuya (`code`, `value`) e restituisce la risposta.

## Datapoint noti

| DP | Significato |
|---|---|
| 101–134 | impostazioni della telecamera (gestite dall'integrazione Tuya) |
| 201 | porzioni dell'ultima erogazione / comando di erogazione |
| 202 | porzioni massime (10) |
| 206 | resoconto pasto `0xSSPPRR`: SS = origine (0 programmato, 3 tasto), PP = porzioni, RR = esito |
| 207 | programmazione pasti (codificata, solo lettura) |
| 212 | riferimento alla foto scattata all'erogazione (gestita da Tuya) |

## Privacy

La diagnostica oscura la *local key* e gli identificativi dell'account. Il codice non contiene chiavi né dati personali.

## Note

Il progetto non è affiliato né a Molly&Cody né a Tuya. Licenza MIT.
