# Bug Report — TradeLab Bot System

---

## 1. Bug e Malfunzionamenti

### 1.1 `DBUtils.py`

#### `create_conn_db` — conn_str è un `set` invece di una stringa + typo nel driver

```python
# SBAGLIATO
# le graffe {} creano un set in Python, non una stringa
# "Access Driver(" manca lo spazio
# "accd" invece di "accdb"
conn_str = {
    r'Driver={Microsoft Access Driver(*.mdb, *accd)};'
    f'DBQ={path};'
}

# CORRETTO
conn_str = (
    r'DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};'
    f'DBQ={path};'
)
```

---

### 1.2 `GeneralUtils.py`

#### Query SQL con `==` invece di `=`

```python
# SBAGLIATO — SQL non usa ==
pd.read_sql("SELECT * FROM BOTS WHERE Name == ?", ...)

# CORRETTO
pd.read_sql("SELECT * FROM BOTS WHERE Name = ?", ...)
```

---

#### Accesso errato a `bot_data_db` — è una lista di dizionari, non un dizionario

```python
# SBAGLIATO
bot_data_db["Type"]   # bot_data_db è una lista, non un dizionario
bot_data_db[0]        # passato come bot_info ma usato male sopra

# CORRETTO
bot_data_db[0]["Type"]
bot_data_db[0]        # corretto come bot_info
```

---

#### `config_tmp_db` iterato in modo errato — `pd.read_sql` ritorna un DataFrame

```python
# SBAGLIATO
config_tmp = [
    MarketConfiguration(c[SYMBOL], c[TF])
    for c in config_tmp_db   # itera sulle colonne, non sulle righe!
]

# CORRETTO
config_tmp = [
    MarketConfiguration(row[SYMBOL], row[TF])
    for _, row in config_tmp_db.iterrows()
]
```

---

#### `dic_trading_accounts` usa `d["Name"]` come chiave ma `Name` non è nella query

```python
# SBAGLIATO — la query seleziona solo Id_login, Password, Server, Goal, Max_dd
# d["Name"] causa KeyError
dic_trading_accounts = {d["Name"]: TradingAccount(...) for d in dic_tmp}

# CORRETTO — aggiungi Name alla query
pd.read_sql(
    "SELECT Name, Id_login, Password, Server, Goal, Max_dd FROM TRADING_ACCOUNT WHERE Associated_bot = ?",
    conn,
    params=[b_name]
).to_dict(orient="records")
```

---

#### `gemini_extract` — parsing JSON fragile con slicing cieco

```python
# SBAGLIATO
# taglia ciecamente 7 caratteri dall'inizio e 3 dalla fine
# se Gemini non mette i backtick: crasha o taglia dati reali
json_str = response.text.strip()[7:-3]

# CORRETTO — pulizia robusta + ast.literal_eval più sicuro di json.loads
import ast

text = response.text.strip()
text = text.replace("```python", "").replace("```", "").strip()
if not text or text == "{}":
    return None
try:
    return ast.literal_eval(text)
except Exception as e:
    print(f"Gemini parsing error: {e}")
    return None
```

---

### 1.3 `main.py`

#### `message_queue.append` con le quadre invece delle tonde

```python
# SBAGLIATO — le quadre indicano accesso per indice, non chiamata a funzione
message_queue.append[event.message]

# CORRETTO
message_queue.append(event.message)
```

---

#### `get_chat()` non è sincrono — con Telethon è `async`

```python
# SBAGLIATO
group_name = message.getchat().title   # non awaittato + nome errato

# CORRETTO — sposta la logica dentro la funzione async e salva il titolo in coda
@client.on(events.NewMessage)
async def funzione(event):
    chat = await event.message.get_chat()
    message_queue.append((event.message, chat.title))

# e in regista() spacchetti la tupla
message, group_name = message_queue.pop(0)
```

---

#### `while True` dopo `run_until_disconnected` non viene mai raggiunto
# Da rivedere
`run_until_disconnected()` blocca il thread indefinitamente, quindi `regista()` non viene mai chiamato.

```python
# SBAGLIATO
client.run_until_disconnected()
while True:       # questo codice è irraggiungibile
    regista()
    time.sleep(1)

# CORRETTO — usa asyncio per far girare tutto in parallelo
import asyncio

async def loop_regista():
    while True:
        regista()
        await asyncio.sleep(1)

async def main():
    await client.start()
    asyncio.create_task(loop_regista())
    await client.run_until_disconnected()

asyncio.run(main())
```

---

#### `bot.info.name` e `bot.info.type` — se `bot_info` è un dizionario questi attributi crashano

```python
# SBAGLIATO — se bot_info è un dizionario
bot.info.name    # AttributeError
bot.info.type    # AttributeError

# CORRETTO
bot.info["Name"]
bot.info["Type"]

# oppure in bot_from_conn, al momento della creazione del bot,
# converti bot_info in un oggetto con attributi usando dataclasses o namedtuple
```

---

### 1.4 `VolumeUtils.py`

#### Controllo `map is None` sbagliato — viene controllato il dizionario invece del tipo

```python
# SBAGLIATO — map non sarà mai None, è il dizionario che hai appena definito
if map is None:
    log(f"Checking volume error, {type} not valid")
    return 0

# CORRETTO
mapped_type = map.get(type)
if mapped_type is None:
    log(f"Checking volume error, {type} not valid")
    return 0
```

---

#### Ordine dei parametri inconsistente tra `check_volume` e `calcolate_volume`

```python
# check_volume chiama calcolate_volume con gli argomenti in ordine sbagliato
def check_volume(sl, symbol, type, volume=None):      # sl, symbol, type
    ...
    volume = calcolate_volume(sl, symbol, type)        # passa sl come symbol!

def calcolate_volume(symbol, type, sl, max_loss=MAX_LOSS_LIMIT):  # symbol, type, sl

# CORRETTO — uniforma le firme o usa kwargs esplicitamente
volume = calcolate_volume(symbol=symbol, type=type, sl=sl)
```

---

## 2. Problemi di Stile

#### Typo nel nome delle funzioni — `calcolate` invece di `calculate`

```python
# SBAGLIATO
def calcolate_loss(...)
def calcolate_volume(...)

# CORRETTO
def calculate_loss(...)
def calculate_volume(...)
```

---

#### Costante `TYPE` definita due volte in `Costants.py` — la seconda sovrascrive la prima

```python
# riga 1
TYPE = "type"    # minuscolo

# riga 2 — sovrascrive silenziosamente la prima
TYPE = "Type"    # maiuscolo
```

Decidi quale delle due ti serve e rimuovi l'altra. Se ti servono entrambe usa nomi diversi:

```python
TYPE_LOWER = "type"
TYPE_UPPER = "Type"
```

---

#### Typo nel nome del file `Costants.py`

Il file dovrebbe chiamarsi `Constants.py` (manca la `n`). Va aggiornato anche in tutti gli import.

---

#### `print` temporanei non rimossi — sostituirli con `log()`

```python
# DA RIMUOVERE O SOSTITUIRE
print("Bot names:", bot_names)
print(f"Dic trading accounts for {b_name}", dic_trading_accounts)
```

---

#### `log()` ha firma inconsistente — a volte 1 argomento, a volte 3

```python
# USO ATTUALE — inconsistente
log("error")
log("Telegram error.", group_name, "...")

# PROPOSTA — usa il modulo logging standard di Python
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("tradelab.log"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("TradeLab")
logger.info(f"Bot {b_name} creato correttamente")
logger.error(f"Errore login per {trad_acc_name}")
```

---

## 3. Funzionalità Future

### 3.1 Persistenza della `message_queue`
Se il programma crasha, i messaggi in coda vengono persi. Potresti salvarli su DB o su file JSON prima di processarli e rimuoverli solo dopo l'elaborazione.

### 3.2 Heartbeat per MT5
Se MT5 si disconnette durante la notte il bot smette di funzionare senza accorgersene. Aggiungi un task asincrono che verifica periodicamente la connessione e tenta il re-login automatico.

```python
async def heartbeat_mt5():
    while True:
        if mt5.account_info() is None:
            logger.error("MT5 disconnesso, tentativo di riconnessione...")
            mt5.initialize()
        await asyncio.sleep(30)
```

### 3.3 Notifiche di errore su Telegram
Manda un messaggio Telegram a te stesso quando si verifica un errore critico (login fallito, crash del bot, account che raggiunge il max DD).

### 3.4 Logging su file
Sostituire tutti i `print` e `log()` con il modulo `logging` di Python (vedi sezione 2) che supporta livelli (DEBUG, INFO, WARNING, ERROR) e scrittura automatica su file.

### 3.5 Dashboard di monitoraggio
Una semplice interfaccia web con **Streamlit** per vedere in tempo reale:
- Stato di ogni bot (operativo / in test / fermo)
- Posizioni aperte e loro P&L
- Performance storiche per account
- Log degli ultimi eventi

### 3.6 Backtesting
Usare i dati storici di MT5 (`copy_rates_from`) per testare le strategie prima di andare live, senza rischiare capitale reale.

### 3.7 Gestione multi-account parallela
Attualmente i bot analitici vengono processati in sequenza (round-robin nella `bot_queue`). Con `asyncio` potresti farli girare in parallelo, soprattutto utile se hai molti bot con timeframe diversi.
