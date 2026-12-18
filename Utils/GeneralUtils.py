from Utils.ConstantsGIT import GEMINI_MODEL, GEMINI_API_KEY, TELEGRAM_BOT_TYPE, GEMINI_PROMPT
from google import genai
from BotsOperateFunctions import *
from BotClasses import *
import pandas as pd
import pyodbc
import ast
from collections import OrderedDict
import json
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


def create_bot_dic(conn):
    if conn is None:
        logger.error("Creating bot dic error. DB connection is None")
        return {}
    dic = {}
    bot_names = get_bot_names(conn)
    logger.info("Bot names:" + str(bot_names)) #temporary: to controll type list
    for b_name in bot_names:
        bot = bot_from_conn(b_name, conn)
        if bot != None: dic[b_name] = bot
    return dic

def get_bot_names(conn):
    return pd.read_sql("SELECT Name FROM BOTS", conn)["Name"]
    
def gemini_send(prompt):
    """
    Send a prompt to gemini and return the entyre response
    """
    client_gemini = genai.Client(
    api_key=GEMINI_API_KEY, 
    http_options={'api_version': 'v1beta'} 
    )
    try:
        return client_gemini.models.generate_content(
            model=GEMINI_MODEL, 
            contents=prompt
        )
    except Exception as e:
        logger.error(f"Gemini send parting error: {e}")
        return None 
        
def gemini_send_rtext(prompt):
    """
    Send a prompt to gemini and return only the response text
    """
    return gemini_send(prompt).text.strip() or None 

def gemini_extract(text):
    """
    Extract the trade signal from a message. 
    Args:
        text (string): the entyre message
    Return:
        the signal in json format
    """
    
    try:
        prompt = GEMINI_PROMPT + text.replace("\n", "")
        text = gemini_send_rtext(prompt)
        text = text.replace("```python", "").replace("```", "").strip()
        if not text or text == "{}":
            return None
        return ast.literal_eval(text)
    except Exception as e:
        print(f"Gemini extract parsing error: {e}")
        return None

def bot_from_conn(b_name, conn):
    if not isinstance(b_name, str):
        logger.error(f"Creating bot error. {b_name} not string.")
        return None
    if not isinstance(conn, pyodbc.Connection):
        logger.error(f"Creating bot error. {conn} not db connection")
        return None
    bot_data_db = pd.read_sql("SELECT * FROM BOTS WHERE Name = ?",
                              conn, 
                              params=[b_name]).to_dict(orient="records")
    if len(bot_data_db) != 1:
        logger.error(f"Creating bot error. Too many or no one tuples for {b_name}")
        return None
    config_tmp_db = pd.read_sql("SELECT Symbol, TimeframeDataFrame, TimeframeCheck FROM CONFIG_MARKET WHERE Associated_bot = ?",
                             conn,
                             params=[b_name])
    if (config_tmp_db is None or config_tmp_db == {}) and bot_data_db[0]['Type'] != TELEGRAM_BOT_TYPE:
        logger.warning(f"Warning, no configurations founded for {b_name}")
    config_tmp = [
        MarketConfiguration(row[SYMBOL], row[TFDF], ast.literal_eval(row[PARAMS]), row[TFC], ast.literal_eval(row[TFND]))
        for _, row in config_tmp_db.iterrows()
    ]
    dic_tmp = pd.read_sql("SELECT Name, Id_login, Password, Server, Goal, Max_dd FROM TRADING_ACCOUNT WHERE Associated_bot = ?", 
                          conn,
                          params=[b_name]).to_dict(orient="records")
    if len(dic_tmp) == 0:
        logger.error(f"Creating bot error. No trading accounts for {b_name}")
        return None
    dic_trading_accounts = {d["Name"] : TradingAccount(d[ID],
                                        d[PASSWD],
                                        d[SERVER],
                                        d[GOAL],
                                        d[MAX_DD],
                                        bot_data_db[0]["Type"]) for d in dic_tmp}
    logger.info(f"Dic trading accounts for {b_name}" + str(len(dic_trading_accounts.keys()))) 
    bot = None
    if bot_data_db[0]['Type'] == TELEGRAM_BOT_TYPE:
        bot =  BotTelegram(
            db_conn = conn,
            name = b_name,
            bot_info = bot_data_db[0],
            dta = dic_trading_accounts
        )
    elif bot_data_db[0]['Type'] == AI_BOT_TYPE:
        operate_class = globals().get(b_name)()
        if operate_class is None:
            logger.error(f"Creating bot error. not ai operate class for {b_name}")
            return None 
        bot = operate_class(
            db_conn= conn,
            name = b_name,
            bot_info= bot_data_db[0],
            mk= config_tmp
        )
    elif bot_data_db[0]['Type'] == ANALITIC_BOT_TYPE:
        operate_class = globals().get(b_name)()
        if operate_class is None:
            logger.error(f"Creating bot error: not analitic operate calss for {b_name}")
            return None
        bot = Bot(
            db_conn = conn,
            name = b_name,
            bot_info = bot_data_db[0],
            dta = dic_trading_accounts,
            o_class = operate_class,
            market_config = config_tmp 
        )
    if bot is not None: 
        logger.info(f"Creating {bot_data_db[0]['Type']} bot {b_name} success")
    return bot
