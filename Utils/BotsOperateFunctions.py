import pandas as pd
import MetaTrader5 as mt5
import talib
import numpy as np
from BotClasses import Bot, BotAIGeneral
from GeneralUtils import gemini_send_rtext, gemini_extract
from Utils.VolumeUtils import calculate_volume_from_capital
from Utils.ConstantsGIT import *
from abc import ABC, abstractmethod

class Strategy(ABC):
    def __init__(self):
        super().__init__()
    @abstractmethod
    def execute(self, data: pd.DataFrame = None, bot: Bot = None, params: dict = {}, symbol = "") -> bool:
        pass


class DayOfWeekStrategy(Strategy):
    """
    Strategy based on buy and hold in specifics day of the week. 
    The daily operations are specified as params on the execute function
    """
    symbols_sessions = pd.DataFrame()

    def __init__(self):
        super().__init__()
        self.symbols_sessions = pd.DataFrame(
            [
                ['US30', H_15_30, H_22_00, np.nan],
                ['US500', H_15_30, H_22_00, np.nan], 
                ['FTSE.MIB', H_9_00, H_17_30, np.nan]
            ], columns=['Symbol', 'StartSession', 'EndSession', 'LastDayTrade'],
        )
        self.symbols_sessions.set_index('Symbol', inplace=True)

    def get_operation(self, day_idx, params):
                if day_idx == "Monday": return params['mon']
                if day_idx == "Tuesday": return params['tue']
                if day_idx == "Wednesday": return params['wed']
                if day_idx == "Thursday": return params['thr']
                if day_idx == "Friday": return params['fri']
                return 'CLOSE'
    
    def execute(self, data:pd.DataFrame, bot: Bot, params : dict, symbol):
        stoc_k, stoc_d = talib.STOCH(high=data['high'],
                                    low = data['low'],
                                    close= data['close'])
        ok = True
        now = datetime.datetime.now(tz=pytz.timezone('Europe/Rome'))
        symbol_row = self.symbols_sessions.loc[symbol]
        start_session = datetime.datetime.combine(now, symbol_row[0])
        end_session = datetime.datetime.combine(now, symbol_row[1])
        # the strategy is executed only during the start of the symbol session
        if now.time() >= start_session and now.time() - start_session < datetime.timedelta(minutes=31):
            if not symbol in self.symbol_ession.index:
                bot.log("DayOfWeekStrategy error: {symbol} not in session dataframe")
                return False
            
            current_day = data.index[-1].strftime("%A")
            operation = self.get_operation(current_day, params)
            pct_risk = params['pct_risk']
            size = calculate_volume_from_capital(symbol, pct_risk*mt5.account_info().equity, operation)
            if size == 0.0:
                bot.log(f"Warning DayOfWeekStrategy {symbol}: size is zero")
                
            if operation == 'HOLD':
                return ok
            
            if operation == 'BUY' and stoc_k[-1] < params['stoc_oversold']:
                if bot.positions_get(symbol) > 0:
                    ok = ok and bot.__close_all(symbol)
                ok = ok and bot.__buy(symbol=symbol,
                        volume=size)
                
            if operation == 'SELL' and stoc_k[-1] > params['stoc_overbought']:
                if bot.positions_get(symbol) > 0:
                    ok = ok and bot.__close_all(symbol)
                ok = ok and bot.__sell(symbol, volume=size)
            if operation == 'CLOSE':
                if bot.positions_get(symbol) > 0:
                    ok = ok and bot.__close_all(symbol)
        # to avoid spread, close all positions for the symbol on the final
        # session of friday
        if now.strftime("%A") == "Friday" and \
            (now.time() >= end_session - datetime.timedelta(minutes=31)):
            if bot.positions_get(symbol) > 0:
                ok = ok and bot.__close_all(symbol)
        return ok

class BotAIGeminiTest(BotAIGeneral):
    def set_prompt(self):
        self.promt = """
                    Questo è un prompt di prova. Non rappresenta alcuna strategia.
                    Fa si che risulti sempre che non ci siano sengali
                    """
class BotAIGemini(BotAIGeneral):
    pass

