from Utils.DBUtils import *
from telethon import TelegramClient
from telethon import events
from Utils.ConstantsGIT import *
from Utils.GeneralUtils import *
import asyncio
from concurrent.futures import ThreadPoolExecutor
import MetaTrader5 as mt5

def regista():
    bot_telegram_list = [
        bot.info[NAME] 
        for bot in bot_dic.values()
        if bot.info[TYPE_DB] == TELEGRAM_BOT_TYPE
    ]

    logger.info(f"Telegram bots time, message queue {len(message_queue)}...")
    while len(message_queue) > 0:
        message, group_name = message_queue.pop(0)

        if group_name in bot_telegram_list and any(p in message for p in ['buy', 'long', 'short', 'sell', 'close', 'hold']):
            signal = gemini_extract(message.message)
            if signal == None or signal == {}:
                logger.info("Received message for", group_name, "but with no signal.")
                continue
            try:
                bot = bot_dic[group_name]
            except:
                logger.error(f"Telegram error. {group_name} is not a bot.")
                continue
            if bot != None and isinstance(bot, BotTelegram):
                if not bot.operate(signal, message.id, message.get_sender().id):
                    logger.error("Telegram error. Operate failed for ", group_name)
                else:
                    logger.info("Telegram Success. Operated well for", group_name)
            else:
                logger.info(f"Telegram error. {group_name} is none or not {type(BotTelegram)} type.")

    logger.info(f"Algoritmic/AI bots time, queue {len(bot_queue)}")
    if len(bot_queue) > 0:
        bot = bot_queue.pop()
        bot_queue.append(bot)
        logger.info("Operating for analitic/ai bot", bot.info[NAME], "...")
        if not bot.operate():
            logger.error("Operating error for", bot.info[NAME])
        else:
            logger.info("Operating success for", bot.info[NAME])

if not mt5.initialize():
    print("Error, impossible to initialize MetaTrader. Quit")
    quit()
    
message_queue = []
executor = ThreadPoolExecutor()
message_queue = []
conn = create_conn_db()
bot_dic = create_bot_dic(conn)
bot_queue = [bot for bot in bot_dic.values() 
             if bot.info["Type"] != TELEGRAM_BOT_TYPE]

client = TelegramClient("sessione", TELETHON_API_ID, TELETHON_API_HASH)

@client.on(events.NewMessage)
async def on_message(event):
    chat = await event.message.get_chat()
    message_queue.append((event.message, chat.title))

async def loop_regista():
    while True:
        await asyncio.get_event_loop().run_in_executor(executor, regista)
        await asyncio.sleep(1)

async def main():
    await client.start()
    asyncio.create_task(loop_regista())
    await client.run_until_disconnected()

asyncio.run(main())
