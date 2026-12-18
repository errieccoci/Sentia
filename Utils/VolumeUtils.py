import MetaTrader5 as mt5
from GeneralUtils import log
from Utils.ConstantsGIT import *

def calculate_volume_from_capital(symbol: str, capitale_allocato: float, operation: str) -> float:
    # 1. Inizializzazione della connessione con MT5
    if not mt5.initialize():
        print(f"Errore connessione MT5: {mt5.last_error()}")
        return 0.0
    if not operation.lower() in ['buy', 'sell']:
        print(f'Warning calculating volume: operation is not sell or buy')
        return 0.0
    
    # 2. Verifica/Abilitazione del simbolo nella Market Watch
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Simbolo {symbol} non trovato.")
        mt5.shutdown()
        return 0.0

    if not symbol_info.visible:
        mt5.symbol_select(symbol, True)

    # 3. Estrazione del prezzo corrente (Ask per acquisto BUY)
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        print(f"Impossibile ottenere il prezzo corrente per {symbol}.")
        mt5.shutdown()
        return 0.0
    
    prezzo_acquisto = tick.ask if operation == 'buy' else tick.bid

    # 4. Specifiche del contratto del broker
    contract_size = symbol_info.trade_contract_size  # es. 100000 per FX, 1 per Indici/Azioni
    volume_step = symbol_info.volume_step            # es. 0.01
    volume_min = symbol_info.volume_min              # es. 0.01
    volume_max = symbol_info.volume_max              # es. 100.0

    # 5. Calcolo dei lotti grezzi
    valore_lotto_intero = prezzo_acquisto * contract_size
    
    if valore_lotto_intero == 0:
        mt5.shutdown()
        return 0.0

    lotti_grezzi = capitale_allocato / valore_lotto_intero

    # 6. Normalizzazione in base allo step accettato dal broker
    # Esempio: se lotti_grezzi = 0.128 e step = 0.01 -> arrotonda a 0.12
    lotti_normalizzati = round(lotti_grezzi / volume_step) * volume_step
    lotti_finali = round(lotti_normalizzati, 8)  # Pulizia dai decimali floating-point di Python

    # 7. Applicazione dei limiti Minimo / Massimo del Broker
    if lotti_finali < volume_min:
        print(f"Attenzione: Capitale insufficiente per la dimensione minima ({volume_min} lotti).")
        lotti_finali = 0.0
    elif lotti_finali > volume_max:
        lotti_finali = volume_max

    mt5.shutdown()
    return lotti_finali

def check_volume(sl, symbol, type, volume = None):
    if mt5.account_info() is None:
        log("Volume error. Not logged")
        return 0
    map = {
        mt5.ORDER_TYPE_BUY : TYPE_BUY_GEMINI,
        mt5.ORDER_TYPE_BUY_LIMIT: TYPE_BUY_GEMINI,
        mt5.ORDER_TYPE_BUY_STOP: TYPE_BUY_GEMINI,
        mt5.ORDER_TYPE_SELL : TYPE_SELL_GEMINI,
        mt5.ORDER_TYPE_SELL_LIMIT: TYPE_SELL_GEMINI,
        mt5.ORDER_TYPE_SELL_STOP: TYPE_SELL_GEMINI
    }
    type = map.get(type)
    if type is None:
        log(f"Checking volume error, {type} not valid")
        return 0
    if volume is None or calculate_loss(volume, sl, symbol, type) > MAX_LOSS_LIMIT:
        volume = calculate_volume_from_sl(symbol=symbol,
                                  type=type,
                                  sl = sl)
    return volume

def calculate_loss(volume, sl, symbol, type):
    if mt5.account_info() is None:
        log("Calcolating loss error, not logged")
        return 0
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if type == "buy":  # BUY
        punti_rischio = (tick.bid - sl) / info.point
    else:              # SELL
        punti_rischio = (sl - tick.ask) / info.point
    valore_punto = info.trade_tick_value * (info.point / info.trade_tick_size)
    perdita = punti_rischio * valore_punto * volume
    return round(perdita, 2)

def calculate_volume_from_sl(symbol, type, sl, max_loss = MAX_LOSS_LIMIT):
    if mt5.account_info() is None:
        log("Calcolating volume error, not logged")
        return 0
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if type == 'buy':
        price = tick.ask
        punti_rischio = (price - sl) / info.point
    else:  # SELL
        price = tick.bid
        punti_rischio = (sl - price) / info.point
 
    valore_punto = info.trade_tick_value * (info.point / info.trade_tick_size)
    volume = max_loss / (punti_rischio * valore_punto)
    volume = (volume // info.volume_step) * info.volume_step
    volume = round(volume, 2)
    return volume
        