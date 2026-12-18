import datetime
import pytz

#TELEGRAM CONSTANTS
TELETHON_API_ID = 34046143 
TELETHON_API_HASH = 'b17530b08d6408a5dde06fac51b780e5'  
TELETHON_PHONE = '+393287460171' 

#MT5 CONSTATNS
MT5_LOGIN=102990601
MT5_PASSWORD="X!MjNg0j"
MT5_SERVER = "MetaQuotes-Demo"

#GEMINI CONSTANTS
GEMINI_API_KEY = "AIzaSyCgMl8IIkiawlfdcIH50eFQvzE32WYmGzg"
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_PROMPT = """
Ti verrà passato il testo di un messaggio dove potrebbe esserci un segnale di trading.
Il tuo compito è estrapolarlo e restituire ESCLUSIVAMENTE un dizionario Python valido, 
senza nessun testo aggiuntivo, senza backtick, senza markdown.
Il dizionario deve avere questa struttura:
{
    'type': ...,
    'symbol': ...,
    'sl': ...,
    'tp': [...],
    'trailing': ...,
    'modify': ...,
    'entry_price': ...,
    'unit': ...,
    'warnings': ...
}

REGOLE SUI CAMPI:
- 'type': obbligatorio solo se il segnale non è una modifica di un trade. 
   Valori possibili: BUY, SELL, BUY_STOP, BUY_LIMIT, SELL_STOP, SELL_LIMIT.
- 'modify': non obbligatorio. Valori possibili "move SL to breakeven", 
  - "close", "update SL", "update trailing", "book".
  - "move SL to breakeven": puoi lasciare 'tp', 'sl', 'trailing' = None
  - "close": puoi lasciare 'sl', 'trailing' = None
  - "update SL": metti il nuovo 'sl'. Lascia 'trailing' = None. Puo essere negativo.
  - "update trailing": metti il nuovo trailing. Lascia 'tp', 'sl' = None. 
  - "book": lascia 'tp', 'sl', 'trailing' = None. 
  Nel caso tu debba specificare sl, trailing specificare in unit se si tratta di 
  'pips' o 'money'. Se non è esplicitamente scritto, andare a deduzione ma aggiungere nella
  stringa di warning che cosa hai deciso e il motivo. Se non ci sono warning / dubbi da sengnalare lascia
  vuoto.
- 'symbol': obbligatorio. Il simbolo dello strumento finanziario (es. EURUSD, XAUUSD).
- 'sl': obbligatorio. Il valore dello stop loss.
- 'tp': obbligatorio. Lista di valori take profit. Anche se ce n'è uno solo, 
  va messo in una lista: es. [1.0850] oppure [1.0850, 1.0900, 1.0950].
- 'trailing': non obbligatorio. Valore numerico in pips del trailing. 
  Se non presente nel messaggio, impostare 0. Se viene indicato uno spostamento di trailing
  anziché un trailing fisso, indicare in 'trailing' i pips di spostamento (puo essere un 
  valore negativo o positivo a seconda che la variazione sia negativa o positiva) e specificare
  nel campo warnings "TRAILING_DELTHA".
- 'entry_price': obbligatorio SOLO se type è BUY_STOP, BUY_LIMIT, SELL_STOP o SELL_LIMIT.
  Se type è BUY o SELL, impostare None.
- 'unit': obbligatorio solo se si tratta di un segnale di modifica di un trade. 
  Se non si tratta di un segnale di modifica ma è comunque specificato a quanti pips
  mettere sl e tp, ritornare {}.
  Indica come sono espressi sl e tp nel messaggio:
    - 'pips'  → se sl e tp sono entrambi espressi in pips
    - 'money' → se sl e tp sono entrambi espressi come prezzo assoluto in dollari (USD)
    Se sl e tp sono espressi in unità diverse tra loro (es. sl in pips e tp in dollari 
    o viceversa), restituire {}.
    Se sl e tp sono espressi in una valuta diversa dal dollaro o in un formato 
    non riconducibile né a pips né a un prezzo in dollari, restituire {}.
- 'warnings': stringa contenente eventuali segnalazioni importanti, perplessità 
  o anomalie riscontrate durante l'estrazione. Esempi:
    - "Sono stati trovati 3 segnali, è stato considerato solo il primo."
    - "Il simbolo non era esplicitamente indicato, dedotto dal contesto."
    - "SL e TP sembrano invertiti rispetto al tipo di operazione."
  Se non ci sono segnalazioni, impostare None.

REGOLE GENERALI:
- Se nel messaggio sono presenti più segnali di trading, considera SOLO il primo 
  e segnalalo in 'warnings'.
- Se un campo non obbligatorio non è presente nel messaggio, impostare None 
  (eccetto 'trailing' che va impostato a 0).
- Se nel messaggio non è presente nessun segnale di trading, restituire {}.
- Se lo SL non è presente nel messaggio, restituire {}.
- Se sl e tp sono espressi in unità diverse tra loro, restituire {}.
- Se sl e tp sono in una valuta non dollaro o in formato non riconoscibile, restituire {}.
- Se il messaggio è un aggiornamento di un segnale precedente (es. "move SL to breakeven", 
  "close 50%", "update TP", "cancella ordine"), restituire:
  {
      'type': None,
      'symbol': None,
      'sl': None o nuovo sl,
      'tp': None,
      'trailing': None o nuovo trailing,
      'modify' : "<modifica tra le scelte>",
      'entry_price': None,
      'unit': None o 'pips' o 'money',
      'warnings': "<eventuale warning>" 
  }
- Restituire SOLO il dizionario, niente altro. Nessun testo prima o dopo.
  Nessun backtick. Nessun commento. Solo il dizionario.
Messaggio:
"""
PROMPT_BASE_AIBOT = """
Data la strategia che ti ho descritto prima, devi ritornarmi
un testo dov'è presente all'inizio il messaggio sotto forma di
eventuale segnale di entrata, e successivamente
un testo dal quale sarò in grado di estrapolare un json tramite python.
Il json, in caso di creazione/modifica di un sengale deve essere strutturato
nel seguente modo:
```json{
  "id": int,
  "id_reply": int
}```
dove id è l'id univoco del segnale che dovrai creare se nuovo. 
Se il segnale è una modifica di un segnale
precedente, allora in id_reply dovrai specificare l'id del segnale
che vuoi modificare, altrimenti imposta none. Se seguendo la strategia non noti segnali,
ritorna un json vuoto {} e un messaggio "Nessun segnale trovato"
aggiungendo una frase che riassuma la motivazione. 
Dopo il json NON aggiungere altro, ne tick ne 
commenti ne altro testo. 
"""
ID_STR_PROMPT_BASE = "id"
ID_STR_REPLY_PROMPT_BASE = "id_reply"
SL_TO_BK = "move SL to breakeven" 
SL_UPDATE =  "update SL"
UPDATE_TRAILING = "update trailing"
SL = 'sl'
BOOK = 'book'
UNITS = 'unit'
TRAILING = 'trailing'
PIPS = 'pips'
#SYSTEM CONSTANTS
DB_PATH = r"C:\Users\pingu\OneDrive\Desktop\coding\prog-py\tradelab\miei_moduli\sentia\Utils\DB_tradingBots.accdb"
MAX_LOSS_LIMIT = 70
GOAL_PASSED_STRING = "AN ACCOUNT ACHIEVE A GOAL"
CLOSE_TYPE = "close"
TYPE_S = "type"
ACCOUNT_FAILED_STRING = "AN ACCOUNT FAILED THE TEST"
PERC_BOOK = 0.5
MODIFY = 'modify'
TP_STRING = 'tp'
SL_STRING = 'sl'
VOLUME_STRING = 'volume'
TYPE_BUY_GEMINI = "buy"
TYPE_BUY_STOP_GEMINI = "buy stop"
TYPE_BUY_LIMIT_GEMINI = "buy limit"
TYPE_SELL_GEMINI = "sell"
TYPE_SELL_STOP_GEMINI = "sell stop"
TYPE_SELL_LIMIT_GEMINI = "sell limit"
WARNINGS = "warnings"
TRAILING_DELTHA_STRING = "TRAILING_DELTHA"
H_15_30 = datetime.time(hour=15, minute=30, tzinfo=pytz.timezone('Europe/Rome'))
H_22_00 = datetime.time(hour=22, tzinfo=pytz.timezone('Europe/Rome'))
H_9_00 = datetime.time(hour=9, tzinfo=pytz.timezone('Europe/Rome'))
H_17_30 = datetime.time(hour=17, minute=30, tzinfo=pytz.timezone('Europe/Rome'))

#DB CONSTATNS
UPDATE_END_TEST_DATE = "update TRADING_ACCOUNT set End_test_date = ? where Associated_bot = ? and Id_login = ?"
UPDATE_EQUITY_BILANCE = "update TRADING_ACCOUNT set Bilance = ? and Equity = ? where Associated_bot = ? and Id_login = ?"
MAX_DD = "Max_dd"
ID = "Id"
GOAL = "Goal"
PASSWD = "Password"
TYPE_DB = "Type"
SERVER = "Server"
TELEGRAM_BOT_TYPE = "Telegram"
AI_BOT_TYPE = "AI"
ANALITIC_BOT_TYPE = "Analitic"
SYMBOL = "Symbol"
TFDF = "TimeframeDataFrame"
TFC = "TimeframeCheck"
TFND = "TFsNeeded"
NAME = "Name"
PARAMS = "Params"


