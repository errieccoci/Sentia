import MetaTrader5 as mt5
from abc import ABC, abstractmethod
import colorama
import re
from Utils.GeneralUtils import gemini_extract, gemini_send_rtext
from Utils.VolumeUtils import check_volume
from collections import OrderedDict
from datetime import datetime
import json
import datetime as dt
from Utils.ConstantsGIT import *
import pytz
import inspect
import pandas as pd

class Trade():
    order = {}
    trailing = 0
    ticket = 0
    last_price_update = 0
    bot = None
    message_id = None

    def __init__(self, order, ticket, bot, message_id = None, trailing = 0):
        self.order = order
        self.trailing = trailing if trailing > 0 else 0
        self.ticket = ticket if ticket > 0 else 0
        self.last_price_update = order["entry_price"]
        self.bot = bot
        self.message_id = message_id

    def get_symbol(self):
        return mt5.positions_get(ticket = self.ticket)[0].symbol
    
    def trailing(self):
        if mt5.account_info() != None and self.trailing > 0:
            p = 1
            t = self.order["type"] 
            if t == mt5.ORDER_TYPE_SELL_STOP or t == mt5.ORDER_TYPE_SELL_LIMIT or t == mt5.ORDER_TYPE_SELL:
                p = -1
            
            si = mt5.symbol_info()
            current_price = mt5.symbol_info_tick().ask if p == 1 else mt5.symbol_info_tick().bid
            pip_mul = 10 if si.digits in [3,5] else 1
            deltha = pip_mul*self.trailing*si.point
            if p*(current_price - self.last_price_update) >= deltha:
                new_sl = self.order["sl"] + deltha*p
                new_tp = self.order["tp"] + deltha*p
                self.bot.__send_order(
                    action = mt5.TRADE_ACTION_SLTP,
                    sl = new_sl,
                    tp = new_tp,
                    ticket = self.ticket
                )
                self.order["tp"] = new_tp
                self.order["sl"] = new_sl
                self.last_price_update = current_price
                               
class TradingAccount():
    trade_dic = OrderedDict()
    id = None
    password = ""
    server = ""
    goal = None
    max_dd = None
    type = ""
    def __init__(self, id, passwd, server, goal, max_dd, type):
        self.id = id
        self.password = passwd
        self.server = server
        self.goal = goal
        self.max_dd = max_dd
        self.type = type

    def add_newtrade(self, trade):
        if not isinstance(trade, Trade):
            return False
        try:
            if trade.message_id is not None and self.type == TELEGRAM_BOT_TYPE:
                if trade.message_id not in self.trade_dic.keys(): 
                    self.trade_dic[trade.message_id] = []
                self.trade_dic[trade.message_id].append(trade)
            self.trade_dic[trade.ticket] = trade
        except:
            return False
        return True
    
    def get_trades(self, symbol = None):
        return [v for k, v in self.trade_dic \
                if isinstance(v, Trade) and (symbol is None or v.get_symbol() == symbol)]
    
    def trade_by_ticket(self, ticket):
        return self.trade_dic[ticket]
              
    def __trailing_list_trades(self, lst):
        for l in lst:
            l.trailing()

    def trailing_trades(self):
        if self.type == TELEGRAM_BOT_TYPE:
            for msg, lst in self.trade_dic:
                self.__trailing_list_trades(lst)
        else:
            self.__trailing_list_trades(self.trade_dic.values())

    def remove(self, ticket):
        if self.type == TELEGRAM_BOT_TYPE:
            trade = self.trade_by_ticket(ticket)
            del self.trade_dic[ticket]
            if trade.message_id in self.trade_dic.keys():
                trades = self.trade_dic[trade.message_id]
                del self.trade_dic[trade.message_id]
                for t in trades:
                    self.remove(t)
        return True

class MarketConfiguration():
    symbol = ""
    timeframeDataFrame = ""
    last_update_tc = None
    timeframeCheck = ""
    last_update_dic = {}
    params = {}
    tf_needed = []
    df = {}

    def __init__(self, s, tdf, params, tc, tfn):
        self.symbol = s
        self.timeframeDataFrame = tdf
        self.timeframeCheck = tc
        self.params = params
        self.last_update = datetime.now(tz=pytz.timezone('Europe/Rome'))
        self.timeframeCheck = tc
        self.tf_needed = tfn
        self.last_update_dic = {t:  datetime.now(tz = pytz.timezone('Europe/Rome')) \
                               for t in tfn}
        self.df = {t:pd.DataFrame() for t in tfn}
        self.df = self.get_df()

    def to_string(self):
        """
        Return some information about the MarketConfiguration.
        """
        return "symbol: " + self.symbol + " timeframe: " + self.timefrmae + \
            " timeframe needed: " + str(self.tf_needed)
    
    def __str_to_meta_tf(self, timeframe):
        """
        Get a timeframe str and return the corrispective
        MetaTrader5 timeframe.
        """
        tfs = {
            "1m" : mt5.TIMEFRAME_M1,
            "5m" : mt5.TIMEFRAME_M5,
            "10m" : mt5.TIMEFRAME_M10,
            "15m" : mt5.TIMEFRAME_M15,
            "30m" : mt5.TIMEFRAME_M30,
            "1h" : mt5.TIMEFRAME_H1,
            "3h" : mt5.TIMEFRAME_H3,
            "4h" : mt5.TIMEFRAME_H4,
            "6h" : mt5.TIMEFRAME_H6,
            "12h" : mt5.TIMEFRAME_H12,
            "1d" : mt5.TIMEFRAME_D1,
            "1w" : mt5.TIMEFRAME_W1,
            "1M" : mt5.TIMEFRAME_MN1
        }
        try:
            return tfs[timeframe]
        except:
            self.log("Timeframe error, not suported")
            return None
        
    def __fetch_data(self, symbol, timeframe, limit = 250):
        """
        Download a big quantity of data, starting from since and ending
        to end. These are not optionally atrib. If limit is not none, 
        is considered only since and not end
        """
        try:
            if isinstance(timeframe, str):
                timeframe = self.__str_to_meta_tf(timeframe)
            if timeframe is None:
                self.log("Impossible to fetch data")
                return pd.DataFrame()
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, limit)
            rates['time'] = pd.to_datetime(rates['time'], unit='s')
            rates.set_index('time', inplace = True)
            return rates
        except Exception as e:
            self.log(f"Error fetching data {e}")
            return pd.DataFrame()
    
    def __timed_from_str(self, timeframe):
        """
        Take in input a timeframe as string and get in output
        the corrispective timedeltha
        """
        mre = re.match(r"^(\d+)([mhdwM])$", timeframe)
        v, m = mre.group()
        match m:
            case 'm':
                return dt.timedelta(minutes=int(v))
            case 'h':
                return dt.timedelta(hours=int(v))
            case 'd':
                return dt.timedelta(days=int(v))
            case 'M':
                return dt.timedelta(days=30*int(v))
            
    def enabled_checking(self, timeframe = None):
        """
        Check if is time to update the dataframe.
        If timeframe is none, it is used the main timeframe.
        """
        timeframe = self.timeframeDataFrame if timeframe is None else timeframe
        now = datetime.now(tz = pytz.timezone('Europe/Rome'))
        # if the timeframe to check the data is none 
        # (so i want to update the df every time i touch it) 
        # or if is enought time is passed since the last update or 
        # if the time since the last update is greater than the timedeltha
        # of the timeframe, return true
        # #
        enabled = self.timeframeCheck is None or \
            now - self.last_update_tc > self.__timed_from_str(self.timeframeCheck) or \
            now - self.last_update_dic[timeframe]
        if enabled and now - self.last_update_tc > self.__timed_from_str(self.timeframeCheck):
            self.last_update_tc = now
        if enabled and now - self.last_update_dic[timeframe]:
            self.last_update_dic[timeframe] = now
        return enabled
    
    def __update_dataframe(self):
        """
        For all the timeframes, check for all the timeframes
        if is needed to update the dataframe for it.  
        """
        for timeframe in self.tf_needed:
            if len(self.df[timeframe]) == 0 or self.enabled_checking(timeframe):
                df_t = self.__fetch_data(self.symbol, timeframe)
            self.df[timeframe] = df_t
        print(self.to_string() + " updated df:\n" + str({k:len(v) for k, v in self.df.items()}))
        print(self.last_update_dic)

    def get_df(self):
        """
        Return the dataframe of the principal timeframe. 
        If needed, it is updated. 
        """
        self.__update_dataframe()
        return self.df[self.timeframeDataFrame]
    
    def get_entyre_df(self):
        """
        Return the entyre dataframe as a dict. 
        If needed, it is updated.quack 
        """
        self.__update_dataframe()
        return self.df
    
    def get_params(self):
        return self.params
    
class BotGeneral(ABC):
    conn = None
    name = ""
    info = {}
    dic_trading_account = OrderedDict()
    
    buy_type = (
        "buy",
        mt5.ORDER_TYPE_BUY,
        mt5.ORDER_TYPE_BUY_LIMIT,
        mt5.ORDER_TYPE_BUY_STOP
    )
    sell_type = (
        "sell",
        mt5.ORDER_TYPE_SELL_STOP,
        mt5.ORDER_TYPE_SELL_LIMIT,
        mt5.ORDER_TYPE_SELL,
    )
    close_type = (
        "close"
    )
    ERROR_KEYS = ["error", "errore", "not success", "fail", "failed"]
    SUCCESS_KEYS = ["success", "went well", "correctly", "right"]

    def __init__(self, db_conn, name, bot_info):
        super().__init__()
        colorama.init()
        self.conn = db_conn
        self.name = name
        self.info = bot_info
       

    def log(self, msg):
        if any(ke in msg for ke in self.ERROR_KEYS):
            prefix = colorama.Fore.RED + "[🚫] " + colorama.Style.RESET_ALL
        elif any(sk in msg for sk in self.SUCCESS_KEYS):
            prefix = colorama.Fore.BLUE + "[🎉] " + colorama.Style.RESET_ALL
        else:
            prefix = "[⚙️]"
        date = datetime.now(tz = pytz.timezone('Europe/Rome')).strftime("%m-%d %H-%M-%s")
        who = ". " + self.name + " - " + mt5.account_info().name
        prompt = prefix + date + str(msg) + who
        print(prompt)

    def positions_get(self, symbol = None):
        if not mt5.account_info() is None:
            self.log("Getting pos error: not logged")
            return -1
        positions = mt5.positions_get(symbol = symbol)
        if positions is None:
            self.log("Getting pos error: during getting")
            return -1
        return positions
    
    def __send_order(
            self,
            action,
            type,
            sl = None,
            tp = None,
            entry_price = None,
            deviation = 10,
            volume = 0.01,
            maginc = 1234,
            comment = "",
            type_time = mt5.ORDER_TIME_GTC,
            type_fill = mt5.ORDER_FILLING_IOC,
            ticket_trade = None,
            trailing = 0,
            message_id = None,
            symbol = None,
    ):
        self.log("Trying to send a order")
        if mt5.account_info() is None:
            self.log("Send order error: not logged")
            return False
        if ticket_trade is None:
            if symbol == None:
                self.log("Send order error. Symbol and ticket are None")
                return False
            
        volume = check_volume(volume, sl, symbol, type)
        if volume < mt5.symbol_info().volume_min or volume > mt5.symbol_info().volume_max:
            self.log(f"Send order error, volume not valid: {volume}")
            return False
        if type == CLOSE_TYPE:
            if ticket_trade is None:
                self.log("Send close order error, ticket is None")
                return False
            pos = mt5.get_position(ticket_trade)
            if pos is None or pos == {}:
                self.log(f"Send close order error. None {ticket_trade} in mt5")
                return False
            if pos.type in self.buy_type:
                type = mt5.ORDER_TYPE_SELL
            elif pos.type in self.sell_type:
                type = mt5.ORDER_TYPE_BUY
            else:
                self.log("Send close order error, type not valid")
                return False
        if entry_price is None and symbol is not None:
            s_tick = mt5.symbol_info_tick(symbol)
            if type == mt5.DEAL_TYPE_BUY:
                entry_price = s_tick.ask
            elif type == mt5.DEAL_TYPE_SELL:
                entry_price = s_tick.bid
        
        request = {
            'action': action,
            'symbol': symbol,
            'type': type,
            'volume': volume,
            'sl': sl,
            'tp': tp,
            'price': entry_price,
            'deviation': deviation,
            'magic': maginc,
            'comment': comment,
            'type_filLing': type_fill,
            'type_time': type_time,
            'position': ticket_trade
        }
        self.log(request)
        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            self.log("Order sended successfully")
            n_trade = Trade(order=request, 
                            ticket=result.order, 
                            bot = self, 
                            trailing = trailing,
                            message_id= message_id)
            self.__add_newtrade(n_trade, mt5.account_info().name)
        else:
            self.log("Send order error, " + mt5.last_error())
            return False
        
    def __calculate_max_dd(start_date=datetime(2000, 1, 1)):

        deals = mt5.history_deals_get(start_date, datetime.now(tz = pytz.timezone('Europe/Rome')))
        if deals is None or len(deals) == 0:
            return None
        df = pd.DataFrame(list(deals), columns=deals[0]._asdict().keys())
        df = df[df['entry'].isin([1, 2])]  # 1=OUT, 2=INOUT
        df = df.sort_values('time')
        balance_iniziale = mt5.account_info().balance - df['profit'].sum() - df['commission'].sum() - df['swap'].sum()
        df['equity_cumulativa'] = balance_iniziale + (df['profit'] + df['commission'] + df['swap']).cumsum()
        df['picco'] = df['equity_cumulativa'].cummax()
        df['drawdown'] = (df['equity_cumulativa'] - df['picco']) / df['picco'] * 100
        max_dd = df['drawdown'].min()  # è negativo, es. -12.5%
        return round(abs(max_dd), 2)  # ritorna positivo, es. 12.5
    
    def __check_goals(self):
        if mt5.account_info() is None:
            self.log("Checking goals error, not logged")
            return False

        goal = self.dic_trading_acc[mt5.account_info().name].goal
        dd = self.__calculate_max_dd()
        if dd > abs(self.dic_trading_account[mt5.account_info().name].max_dd):
            self.log(ACCOUNT_FAILED_STRING)
            del self.dic_trading_account[mt5.account_info().name]
        if mt5.account_info().equity >= goal:
            self.log(GOAL_PASSED_STRING)
            date = datetime.now(tz=pytz.timezone('Europe/Rome'))
            self.conn.execute(UPDATE_END_TEST_DATE,
                                params = [date, self.name, self.info[ID]])
        bilance = mt5.account_info().bilance 
        equity = mt5.account_info().equity
        self.conn.execute(UPDATE_EQUITY_BILANCE, 
                                params = [bilance, equity, self.name, self.info[ID]])
        return True
    
    def __check_data(self, symbol, volume, deviation, trailing, type, tp=None, sl=None):
        if type not in self.sell_type and type not in self.buy_type:
            self.log(f"Checking data error. {type} not valid as type.")
            return False
        if mt5.account_info() is None:
            self.log(f"{type} error, not logged")
            return False
        try:
            price = mt5.symbol_info_tick(symbol).ask
        except:
            self.log(f"{type} error, {symbol} had problem with mt5")
            return False
        if type in self.sell_type:
            return price > tp and price < sl and volume > 0 and deviation > 0 and trailing > 0
        elif type in self.buy_type:
            return price < tp and price > sl and volume > 0 and deviation > 0 and trailing > 0
    
    def __buy(self, symbol, volume=0.01, deviation = 10, trailing = 0, message_id = None, tp = None, sl = None):
        if self.__check_data(symbol, tp, sl, volume, deviation, trailing, "buy"):
            if self.__send_order(
                mt5.action_deal,
                symbol, 
                mt5.ORDER_TYPE_BUY,
                volume,
                sl,
                tp,
                deviation,
                message_id,
                trailing):
                self.log("BUY SENDED SUCCESSFULLY")
                return True
            else:
                self.log("Buy error. Order not sended")
                return False 
        else:   
            self.log("buy error. Something wrong with input data")
            return False
    
    def __sell(self, symbol, message_id = None, volume=0.01, deviation = 10, trailing = 0, tp=None, sl=None):
        if self.check_data( symbol, tp, sl, volume, deviation, trailing, "sell"):
            if self.__send_order(
            mt5.action_deal,
            symbol, 
            mt5.ORDER_TYPE_SELL,
            volume,
            sl,
            message_id,
            tp,
            deviation,
            trailing):
                self.log("SELL SENDED SUCCESSFULLY")
                return True
            else:
                self.log("sell error. Order not sended")
                return False 
        else:
           self.log("sell error. Something wrong with input data")
           return False
    
    def __sell_limit(self,symbol, volume=0.01, deviation = 10, trailing = 0, tp=None, sl=None):
        if self.check_data(symbol, tp, sl, volume, deviation, trailing, "sell_limit"):
            if self.__send_order(
            mt5.ORDER_ACTION_PENDING,
            symbol,
            mt5.ORDER_TYPE_SELL_LIMIT,
            volume,
            sl,
            tp,
            deviation,
            trailing,
            mt5.symbol_info_tick(symbol).bid
            ):
                self.log("SELL LIMIT SENDED SUCCESSFULLY")
                return True
            else:
                self.log("sell limit error. Order not sended")
                return False
        else:
            self.log("sell limit error. Something wrong with input data")
            return False
        
    def __sell_stop(self, symbol, price, volume=0.01, deviation = 10, trailing = 0, tp=None, sl=None):
        if self.check_data(symbol, tp, sl, volume, deviation, trailing, "sell_stop"):
            if self.__send_order(
            mt5.ORDER_ACTION_PENDING,
            symbol,
            mt5.ORDER_TYPE_SELL_STOP,
            volume,
            sl,
            tp,
            deviation,
            trailing,
            price
            ):
                self.log("SELL STOP SENDED SUCCESSFULLY")
                return False
            else:
                self.log("sell stop error. Order not sended")
                return False
        else:
            self.log("sell stop error. Something wrong with input data")
            return False
    
    def __buy_stop(self,symbol,  price, volume=0.01, deviation = 10, trailing = 0, tp=None, sl=None):
        if self.check_data(symbol, tp, sl, volume, deviation, trailing, "buy_stop"):
            if self.__send_order(
            mt5.ORDER_ACTION_PENDING,
            symbol,
            mt5.ORDER_TYPE_BUY_STOP,
            volume,
            sl,
            tp,
            deviation,
            trailing,
            price
            ):
                self.log("BUY STOP SENDED SUCCESSFULLY")
                return True
            else:
                self.log("buy stop error. Order not sended")
                return False
        else:
            self.log("buy stop error. Something wrong with input data")
            return False
        
    def __buy_limit(self,symbol, price, volume=0.01, deviation = 10, trailing = 0, tp=None, sl=None):
        if self.check_data(symbol, tp, sl, volume, deviation, trailing, "buy_limit"):
            if self.__send_order(
            mt5.ORDER_ACTION_PENDING,
            symbol,
            mt5.ORDER_TYPE_BUY_LIMIT,
            volume,
            sl,
            tp,
            deviation,
            trailing,
            price
            ):
                self.log("BUY LIMIT SENDED SUCCESSFULLY")
                return True
            else:
                self.log("buy limit error. Order not sended")
                return False
        else:
            self.log("buy limit error. Something wrong with input data")
            return False
    
    def __close(self,ticket, deviation = 10, volume_perc = 1):
        if mt5.account_info() == None:
            self.log("error close, not logged.")
            return False
        if mt5.get_position(ticket) == None:   
            self.log(f"error close, {ticket} doesn't exist or is still closed")
            return False
        trade = self.__trade_by_ticket(ticket, mt5.account_info().name)
        if isinstance(trade, Trade):
            volume = trade.order['volume']*volume_perc 
        if volume < mt5.symbol_info(trade.order['symbol']).volume_min:
            volume = trade.order['volume'] 
        if  self.__send_order(
            mt5.ACTION_TYPE_DEAL,
            ticket_trade = ticket,
            volume = volume
            ):
                self.log(f"{ticket} closed successfully")
                if volume_perc == 1:
                    if self.info.type == TELEGRAM_BOT_TYPE:
                        self.__remove_trade(ticket, mt5.account_info().name, trade.message_id)
                    else:
                        self.__remove_trade(ticket, mt5.account_info().name)
                return True
        else:
            self.log("close error, order not sended")
            return False
    
    def __trade_by_ticket(self, ticket, ac_name, **kwargs):
        return self.dic_trading_account[ac_name].trade_by_ticket(ticket)
    
    def __remove_trade(self, ticket, ac_name, **kwargs):
        self.dic_trading_account[ac_name].remove(ticket)

    def __trailing_trades(self):
        if self.dic_trading_account == {}:
            return False
        if not mt5.initialize():
            self.log(f"Closing all error, mt5 not initialized. {mt5.last_error()}")
            return False
        for ta_name, ta in self.dic_trading_account.items():
            if not mt5.login(ta[ID], ta[PASSWD], ta[SERVER]):
                self.log(f"Closing all error, impossible to login to {ta_name}")
                continue
            ta.trailing_trades()
        return True

    def __close_all_positive(self, symbol = None):
        self.__close_by_p(lambda x: x > 0)
    
    def __close_all_negative(self, symbol = None):
        self.__close_by_p(lambda x: x < 0)

    def __close_all_null(self, symbol = None):
        self.__close_by_p(lambda x: x == 0)

    def __close_by_p(self, p, symbol = None):
        if self.dic_trading_account == {}:
            return False
        if not mt5.initialize():
            self.log(f"Closing all error, mt5 not initialized. {mt5.last_error()}")
            return False
        for ta_name, ta in self.dic_trading_account.items():
            if not mt5.login(ta[ID], ta[PASSWD], ta[SERVER]):
                self.log(f"Closing all error, impossible to login to {ta_name}")
                continue
            for trade in ta.get_trades(symbol = symbol):
                profit = mt5.positions_get(trade.ticket).profit
                if p(profit):
                    self.close(trade.ticket)
                    ta.remove(trade.ticket)
                    
        return True
    
    def __close_all(self, symbol = None):
        self.__close_all_positive(symbol)
        self.__close_all_negative(symbol)
        self.__close_all_null(symbol)

    def __add_newtrade(self, trade, ac_name):
        return self.dic_trading_account[ac_name].add_newtrade(trade)

    
    @abstractmethod
    def operate(self, **kwargs):
        pass

class Bot(BotGeneral):
    class_operate = None
    market_config = []
    def __init__(self,
                db_conn,
                name,
                bot_info,
                dta,
                o_class,
                market_config
        ):
        super().__init__(db_conn, name, bot_info)
        self.class_operate = o_class
        self.dic_trading_account = dta
        self.market_config = market_config
    
    def operate(self):
        operate_well = True
        self.log(f"OPERATING WITH {self.name}")

        for config in self.market_config:
            self.log(f"Operating with config {config.to_string()}")
            if not config.enabledChecking():
                continue
            market_data = config.get_df()
            if not isinstance(market_data, pd.DataFrame) or len(market_data) < 0:
                self.log(f"Operate error downloading data for config {config.to_string()}")
                operate_well = False
                continue
            for ta_name, ta in self.dic_trading_account.items():
                self.log(f"Operating {ta_name}")
                if not mt5.login(ta.id, ta.password, ta.server):
                    self.log(f"Operate error during login {mt5.last_error()}")
                    operate_well = False
                    continue
                if not self.class_operate.execute(market_data, self, config.get_params(), config.symbol):
                    self.log("Operate error during class operate")
                    operate_well = False
                    continue
                else:
                    self.log("Operate success")
                
                if not self.__trailing_trades():
                    self.log("Operating error during trailing trades")
                    operate_well = False
                if not self.__check_goals():
                    self.log("Operating error during checking goals")
                    operate_well = False
                mt5.shutdown()
        self.log("Operating ended " + ("with problems" if not operate_well else "well"))
        return operate_well



class BotTextSignal(BotGeneral):
    
    def operate_text(self, signal, text_id, text_id_reply = None):
        operate_well = True
        self.log("Operating text signal start")
        self.log(signal)
        self.log(f"Id message: {text_id}" +
                (f" that reply {text_id_reply}" 
                 if text_id_reply is not None else ""))
        
        for ta_name, ta in self.dic_trading_account.items():
            id = ta.id
            password = ta.password
            server = ta.server
            if not mt5.login(id, password, server):
                self.log(f"Operating text signal error in login: {mt5.last_error()}")
                operate_well = False
                continue
            self.log("Logged")
            if signal[MODIFY] is not None:
                if text_id_reply is not None:
                    if not self.__modify_trade(signal, text_id_reply):
                        operate_well = False
                        continue
                else:
                    key, value = list(ta.trade_dic.items()[-1])
                    if isinstance(value, tuple) or isinstance(value, dict):
                        self.__modify_trade(signal, key)
                    elif isinstance(value, Trade):
                        self.__modify_trade(signal, value.text_id)
                    else:
                        self.log("Operating text signal error in dic trading")
                        operate_well = False
                        continue
            else:
                if self.__open_textsignal_trade(signal, text_id):
                    self.log("Operating text signal success. Trade opened")
                else:
                    self.log("Operating text signal error. Trade not opened")
                    operate_well = False
            if not self.__check_goals():
                self.log("Operating ended with checking goals error")
            mt5.shutdown()
        return operate_well
    
    def __pips_to_money(self, pips, symbol):
        "It return how much money it correspond an ammount of pips"
        symbol_info = mt5.symbol_info(symbol)
        pip_multip = 10 if symbol_info.digits in [3,5] else 1
        point_value = symbol_info.point
        return pips*point_value*pip_multip
    
    def __modify_trade(self, signal, text_id):
        trade_list = self.dic_trading_account[mt5.account_info().name].trade_dic[text_id]
        operating_well = True
        signal_type = signal[TYPE_S]
        if len(trade_list) == 0:
            self.log("Modify trade error: trade list empty")
            return False
        if signal_type in self.close_type:
            for trade in trade_list:
                if self.__close(trade.ticket):
                    self.log(f"Modify success, {trade.id} closed")
                else:
                    self.log(f"Modify error. {trade.id} NOT closed")
                    operating_well = False
                    continue
        if signal_type == SL_TO_BK or signal_type == SL_UPDATE:
            for trade in trade_list:
                sl = 0
                if signal_type == SL_TO_BK:
                    sl = trade.order['entry_price']
                else:
                    if trade.order['sl'] is None and signal[UNITS] == PIPS:
                        self.log(f"Modify order error, {trade.ticket} with none sl and unit is pips")
                        operating_well = False
                        continue
                    deltha_money = self.__pips_to_money(signal[SL], trade.order['symbol'])
                    if trade.order['type'] in self.buy_type:
                        sl = trade.order[SL] + deltha_money
                    else:
                        sl = trade.order[SL] - deltha_money
                
                if self.__send_order(
                    action = mt5.TRADE_ACTION_SLTP,
                    ticket_trade= trade.ticket,
                    sl = sl
                ):
                    self.log(f"Modify success ticket {trade.ticket}")
                    trade.order['sl'] = sl
                else:
                    self.log(f"Modify error ticket {trade.ticket}")
                    operating_well = False
                    continue
        if signal_type == UPDATE_TRAILING:
            for trade in trade_list:  
                st = signal[TRAILING]
                if not isinstance(st, int) and not isinstance(st, float):
                    self.log(f"Modify trade error, trailing not a number: {st}")
                    continue
                if signal[WARNINGS] in TRAILING_DELTHA_STRING:
                    trade.trailing = trade.trailing + st
                else:
                    trade.trailing = st
            self.log("Modify success, all trade trailing modifyed")

        if signal_type == BOOK:
            for trade in trade_list:
                if PERC_BOOK == 1: self.log("Modify trade warning: closing")
                if self.__close(trade.ticket, volume_perc=PERC_BOOK):
                    self.log(f"Modify ended succesfully, book {trade.ticket}")
                else:
                    self.log(f"Modify error during book {trade.ticket}")
                    operating_well = False
        return operating_well

    def _exec_signal_func(self, func, signal, text_id, tp):
        """
        Esegue 'func' costruendo kwargs da 'signal' e filtrandoli
        secondo la signature di func. Ritorna (ok: bool, final: 'success'|'error').
        """
        kwargs = {
            'symbol': signal[SYMBOL],
            'tp': tp,
            'sl': signal[SL_STRING],
            'text_id': text_id,
            'volume': signal[VOLUME_STRING],
            'trailing': signal[TRAILING],
        }
        sig = inspect.signature(func)
        filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
        try:
            ok = func(**filtered)
            return ok
        except Exception as e:
            self.log(f"Error executing trade function: {e}")
            return False
    
    def __open_textsignal_trade(self, signal, text_id):
        operating_well = True
        for tp in signal[TP_STRING]:
                type = signal[TYPE_S]
                # mappa tipo -> funzione eseguibile
                func_map = {
                    TYPE_BUY_GEMINI: self.__sell,
                    TYPE_SELL_GEMINI: self.__buy,
                    TYPE_SELL_LIMIT_GEMINI: self.__sell_limit,
                    TYPE_SELL_STOP_GEMINI: self.__sell_stop,
                    TYPE_BUY_STOP_GEMINI: self.__buy_stop,
                    TYPE_BUY_LIMIT_GEMINI: self.__buy_limit,
                }
                func = func_map.get(type)
                if func is None:
                    self.log(f"Open text signal error: func {type} not found")
                    operating_well = False
                    continue

                ok = self._exec_signal_func(func, signal, text_id, tp)
                if not ok:
                    operating_well = False
                final = "success" if ok else "error"
                self.log(f"Open text signal {final}, \
                        \n\ttp: {tp} \t\nmessage id: {text_id}\n\ttype: {type}")
        return operating_well
    
class BotTelegram(BotTextSignal):
    def operate(self, signal, message_id, message_id_reply=None):
        self.log("Operating for telegram...")
        if super().operate_text(signal, message_id, message_id_reply):
            print("Operating telegram success")
        else:
            print("Operating telegram error")

class BotAIGeneral(BotTextSignal):
    prompt_base = PROMPT_BASE_AIBOT
    promt = ""
    market_config = []

    def __init__(self, db_conn, name, bot_info, mk):
        self.market_config = mk 
        super().__init__(db_conn, name, bot_info)
    @abstractmethod
    def set_prompt(self):
        """
        Used to setting the prompt
        """
        pass 

    def message_json(self, text: str):
        """
        Input: text of the gemini response containing the signal message
        and the json with the ids
        Output: message string, json
        """
        split = text.split("```json")
        message = split[0]
        return message, json.loads(split[1].split("```")[0])
        
    def operate(self):
        self.log("Operating AI bot...")
        self.set_prompt()
        text = gemini_send_rtext(self.prompt + self.prompt_base)
        message, j = self.message_json(text)
        if j != {}:
            self.log("Founded a signal...")
            signal = gemini_extract(message)
            self.operate(
                signal, 
                j[ID_STR_PROMPT_BASE],
                j[ID_STR_REPLY_PROMPT_BASE])
        else:
            self.log("No signal founded: " + message)
    def operate(self, signal, ai_message_id, ai_message_id_reply=None):
        return super().operate_text(signal, ai_message_id, ai_message_id_reply)