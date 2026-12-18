![Logo di Sentia](logo.png)
# TradeLab

Sistema in Python per gestire una collezione di bot di trading su **MetaTrader 5**, pensato per girare 24 ore su 24 e riavviarsi il meno possibile.

I bot possono essere di due famiglie:

- **Bot Telegram**: ascoltano un gruppo Telegram, estraggono il segnale di trading dal messaggio con **Gemini** e lo eseguono su uno o più conti MT5.
- **Bot algoritmici / basati su AI**: ogni bot ha una propria funzione di strategia che riceve i dati di mercato (candele OHLC) e decide se operare.

> ⚠️ **Stato del progetto: in sviluppo.** Il codice non è ancora stato eseguito end-to-end né testato. Il modulo con le strategie dei bot algoritmici/AI (`BotsOperateFunctions.py`) è ancora vuoto.

---

## Indice

- [Funzionalità](#funzionalità)
- [Architettura](#architettura)
- [Struttura del repository](#struttura-del-repository)
- [Formato del segnale](#formato-del-segnale)
- [Database](#database)
- [Requisiti](#requisiti)
- [Installazione e configurazione](#installazione-e-configurazione)
- [Avvio](#avvio)
- [Sicurezza](#sicurezza)
- [Roadmap](#roadmap)
- [Disclaimer](#disclaimer)

---

## Funzionalità

- Ascolto dei messaggi Telegram tramite **Telethon** (client utente, non serve essere admin del gruppo).
- Estrazione automatica del segnale da testo libero con **Gemini**, che restituisce un dizionario Python strutturato.
- Tipi di ordine supportati: `BUY`, `SELL`, `BUY_LIMIT`, `BUY_STOP`, `SELL_LIMIT`, `SELL_STOP`.
- Più take profit nello stesso segnale: viene aperto un ordine per ciascun TP.
- Gestione delle modifiche ai segnali già aperti: spostamento dello SL a breakeven, chiusura, aggiornamento SL, aggiornamento trailing, chiusura parziale (*book*).
- **Trailing** gestito dallo script (MT5 non lo espone via API Python), espresso in pips.
- **Calcolo automatico del volume** in base alla perdita massima accettata per trade (`MAX_LOSS_LIMIT`).
- Più conti MT5 associati allo stesso bot, con login automatico per ciascuno.
- Controllo di **obiettivo (goal)** e **max drawdown** per ogni conto.
- Configurazione dei bot (conti, mercati, timeframe) letta da un database **Microsoft Access**.

---

## Architettura

```mermaid
flowchart LR
    TG["Gruppo Telegram"] -->|nuovo messaggio| TL["Client Telethon"]
    TL --> Q[("message_queue")]
    Q --> R["regista()"]
    R -->|testo| GM["Gemini"]
    GM -->|segnale dict| R
    R --> BT["BotTelegram.operate()"]
    R --> BA["Bot.operate() algoritmici/AI"]
    BA --> OF["BotsOperateFunctions"]
    BT --> MT5[("MetaTrader 5")]
    BA --> MT5
    DB[("Database Access")] --> R
```

Il flusso è questo:

1. Telethon riceve i messaggi e li mette in una coda (`message_queue`).
2. Un ciclo (`regista()`), eseguito su un thread separato tramite `run_in_executor` per non bloccare l'event loop di Telethon, svuota la coda.
3. Per ogni messaggio di un gruppo associato a un bot Telegram, Gemini estrae il segnale e il bot lo esegue su MT5.
4. A ogni giro i bot algoritmici/AI vengono processati a rotazione (round-robin): scaricano i dati di mercato, eseguono la propria funzione di strategia, applicano il trailing e controllano goal e drawdown.

### Convenzioni importanti

- Un **bot Telegram** viene riconosciuto dal **nome**: il campo `Name` del bot nel database deve coincidere con il **titolo del gruppo Telegram**.
- Un **bot algoritmico/AI** cerca in `BotsOperateFunctions.py` una funzione con **lo stesso nome del bot**. Riceve il DataFrame dei dati di mercato e restituisce `True` se ha operato correttamente.
- I timeframe nel database sono stringhe: `1m`, `5m`, `10m`, `15m`, `30m`, `1h`, `3h`, `4h`, `6h`, `12h`, `1d`, `1w`, `1M`.

---

## Struttura del repository

```
.
├── main.py                      # avvio: client Telethon + ciclo regista()
├── BotClasses.py                # Trade, TradingAccount, MarketConfiguration,
│                                # BotGeneral (ABC), Bot, BotTelegram
└── Utils/
    ├── Costants.py              # costanti, credenziali, prompt di Gemini
    ├── DBUtils.py               # connessione al database Access
    ├── GeneralUtils.py          # creazione dei bot dal DB, estrazione con Gemini, log
    ├── VolumeUtils.py           # calcolo di perdita e volume rispetto a MAX_LOSS_LIMIT
    └── BotsOperateFunctions.py  # strategie dei bot algoritmici/AI (una funzione per bot)
```

| Modulo | Responsabilità |
|---|---|
| `Trade` | Una posizione/ordine: richiesta inviata a MT5, ticket, trailing, id del messaggio Telegram che l'ha generata. |
| `TradingAccount` | Credenziali del conto MT5 e dizionario dei trade aperti (per ticket e, per i bot Telegram, per id messaggio). |
| `MarketConfiguration` | Coppia simbolo/timeframe e scarico delle candele da MT5. |
| `BotGeneral` | Classe astratta con la logica comune: invio ordini, chiusure, trailing, controllo goal e drawdown. |
| `Bot` | Bot algoritmico/AI: esegue la funzione di strategia per ogni configurazione di mercato e conto. |
| `BotTelegram` | Bot Telegram: apre i trade da un segnale e applica le modifiche ai segnali precedenti. |

---

## Formato del segnale

Gemini restituisce un dizionario Python con questa struttura:

```python
{
    'type': 'BUY_LIMIT',     # BUY, SELL, BUY_STOP, BUY_LIMIT, SELL_STOP, SELL_LIMIT
    'symbol': 'XAUUSD',
    'sl': 50,
    'tp': [100, 150],        # sempre una lista, anche con un solo TP
    'trailing': 20,          # in pips, 0 se assente
    'modify': None,          # vedi tabella sotto
    'entry_price': 2650.0,   # obbligatorio solo per ordini limit/stop, altrimenti None
    'unit': 'pips',          # 'pips' oppure 'money' (valgono sia per sl che per tp)
    'warnings': None         # segnalazioni di Gemini, es. "trovati 3 segnali, usato il primo"
}
```

Se nel messaggio non c'è un segnale valido (nessun SL, unità miste tra SL e TP, valuta diversa dal dollaro) il risultato è un dizionario vuoto e il messaggio viene ignorato.

### Modifiche a un segnale già aperto

| `modify` | Effetto |
|---|---|
| `move SL to breakeven` | Sposta lo SL al prezzo di ingresso |
| `close` | Chiude le posizioni associate al segnale |
| `update SL` | Imposta un nuovo SL |
| `update trailing` | Imposta il nuovo trailing (fisso oppure come variazione, se `warnings` contiene `TRAILING_DELTHA`) |
| `book` | Chiusura parziale, in percentuale `PERC_BOOK` (50% di default) |

Le modifiche si applicano ai trade del messaggio a cui si risponde su Telegram oppure, in assenza di reply, all'ultimo segnale aperto.

---

## Database

Il database è un file **Microsoft Access** (`.accdb`). Le tabelle e i campi sotto sono ricavati dalle query presenti nel codice: se lo schema cambia, aggiorna questa sezione.

| Tabella | Campi usati dal codice |
|---|---|
| `BOTS` | `Name`, `Type` (`Telegram`, altrimenti algoritmico/AI) |
| `TRADING_ACCOUNT` | `Name`, `Id_login`, `Password`, `Server`, `Goal`, `Max_dd`, `Associated_bot`, `End_test_date` |
| `CONFIG_MARKET` | `Symbol`, `Timeframe`, `Associated_bot` |

Lo schema concettuale originale (progettato con DB-MAIN) prevede anche una tabella `TRADE` per lo storico dei trade chiusi, non ancora usata dal codice attuale.

---

## Requisiti

- **Windows** (il pacchetto `MetaTrader5` e il driver ODBC di Access funzionano solo lì)
- **Python 3.10 o superiore** (il codice usa `match`)
- Terminale **MetaTrader 5** installato e un conto (anche demo)
- **Microsoft Access Database Engine** (driver ODBC `*.accdb`), con la stessa architettura (32/64 bit) di Python
- Credenziali **Telegram API** ([my.telegram.org](https://my.telegram.org)) e una **API key di Gemini** ([Google AI Studio](https://aistudio.google.com))

Librerie Python:

```
MetaTrader5
telethon
pyodbc
pandas
google-genai
colorama
pytz
```

---

## Installazione e configurazione

```bash
git clone https://github.com/errieccoci/Sentia.git
cd Sentia

python -m venv .venv
.venv\Scripts\activate

pip install MetaTrader5 telethon pyodbc pandas google-genai colorama pytz
```

Il progetto ha bisogno di queste impostazioni (oggi in `Utils/Costants.py`):

| Costante | Descrizione |
|---|---|
| `TELETHON_API_ID`, `TELETHON_API_HASH`, `TELETHON_PHONE` | Credenziali Telegram |
| `MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER` | Conto MT5 usato per l'inizializzazione |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Accesso a Gemini e modello usato |
| `DB_PATH` | Percorso del file `.accdb` |
| `MAX_LOSS_LIMIT` | Perdita massima per singolo trade, nella valuta del conto |
| `PERC_BOOK` | Percentuale chiusa con il comando `book` |

Poi crea il database Access con le tabelle della sezione [Database](#database) e inseriscici i tuoi bot, conti e configurazioni di mercato.

---

## Avvio

```bash
python main.py
```

Al primo avvio Telethon chiede il codice di verifica inviato da Telegram e crea un file di sessione locale, riutilizzato negli avvii successivi.

---

## Sicurezza

**Non pubblicare mai credenziali nel repository.** Prima del primo `git push`:

- sposta chiavi, password e numero di telefono fuori da `Costants.py` (variabili d'ambiente o file `.env` non versionato);
- verifica che `.gitignore` escluda file `.env`, sessioni Telethon (`*.session`) e database (`*.accdb`);
- se una credenziale è già finita in un commit, considerala compromessa: **rigenerala** e ripulisci la cronologia di git.

---

## Roadmap

- [ ] Primo test end-to-end su conto demo
- [ ] Strategie dei bot algoritmici/AI in `BotsOperateFunctions.py`
- [ ] Sincronizzazione dei trade chiusi su MT5 con la tabella `TRADE`
- [ ] Persistenza della coda dei messaggi, per non perderli in caso di crash
- [ ] Heartbeat della connessione MT5 con login automatico
- [ ] Logging su file con il modulo `logging` e livelli di gravità
- [ ] Notifiche di errori critici su Telegram
- [ ] Dashboard di monitoraggio (Streamlit)
- [ ] Backtesting delle strategie sui dati storici di MT5
- [ ] Esecuzione in parallelo dei bot algoritmici

---

## Disclaimer

Questo progetto ha scopo didattico e sperimentale. Il trading, in particolare con leva, comporta un elevato rischio di perdita del capitale. Il software viene fornito così com'è, senza alcuna garanzia: provalo su conti demo prima di qualsiasi uso reale. L'autore non è responsabile di eventuali perdite.
