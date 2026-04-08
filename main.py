import asyncio
from telethon import TelegramClient, events

api_id = 'Enter your API ID'
api_hash = 'Enter your API hash'
phone = 'Enter your account number here like (+1555555)'
client = TelegramClient('aayco', api_id, api_hash)

@client.on(events.NewMessage())
async def handle_action(event):
    me = await client.get_me()
    try:
        if event.is_private and event.sender_id != me.id:
            async with client.action(event.chat_id, 'game'):
                await asyncio.sleep(8)
    except Exception as e:
        await event.reply(str(e))

with client:
    client.start(phone=phone)
    client.run_until_disconnected()
