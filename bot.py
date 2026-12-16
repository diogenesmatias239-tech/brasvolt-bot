
import hashlib
import logging
import os
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

WELCOME = (
    "Bem-vindo à Brasvolt!\n\n"
    "Escolha uma opção no menu abaixo.\n\n"
    "Esta versão é informativa e ainda não realiza operações financeiras."
)

MENU = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📝 Cadastrar", callback_data="cadastro"),
        InlineKeyboardButton("📈 Investir", callback_data="investir"),
    ],
    [
        InlineKeyboardButton("📂 Meus investimentos", callback_data="meus_investimentos"),
        InlineKeyboardButton("💹 Rendimentos", callback_data="rendimentos"),
    ],
    [
        InlineKeyboardButton("💰 Saldo", callback_data="saldo"),
        InlineKeyboardButton("🏦 Saque", callback_data="saque"),
    ],
    [
        InlineKeyboardButton("📋 Planos", callback_data="planos"),
        InlineKeyboardButton("🤝 Indicar", callback_data="indicar"),
    ],
    [InlineKeyboardButton("🎧 Atendimento", callback_data="suporte")],
])

RESPONSES = {
    "cadastro": "📝 CADASTRO\n\nO cadastro ainda está em desenvolvimento. Não envie CPF ou documentos pelo chat.",
    "investir": "📈 INVESTIR\n\nConsulte as informações oficiais, condições, taxas e riscos antes de qualquer decisão. Este bot não recebe investimentos.",
    "meus_investimentos": "📂 MEUS INVESTIMENTOS\n\nA consulta individual ainda não está disponível.",
    "rendimentos": "💹 RENDIMENTOS\n\nNão há rendimentos calculados ou creditados por este bot.",
    "saldo": "💰 MEU SALDO\n\nA consulta de saldo ainda está em desenvolvimento.",
    "saque": "🏦 SAQUE\n\nAs solicitações de saque ainda não estão habilitadas. Não envie dados bancários pelo chat.",
    "planos": "📋 PLANOS\n\nAs condições e documentos dos planos ainda precisam ser publicados e verificados.",
    "indicar": "🤝 INDICAR\n\nO programa de indicações ainda não está ativo. Nenhuma comissão está disponível neste momento.",
    "suporte": "🎧 ATENDIMENTO\n\nBem-vindo ao atendimento Brasvolt. O canal de suporte será divulgado em breve.",
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(WELCOME, reply_markup=MENU)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    response = RESPONSES.get(query.data, "Opção não reconhecida.")
    await query.message.reply_text(response, reply_markup=MENU)


async def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    external_url = os.getenv("RENDER_EXTERNAL_URL")

    if not token:
        raise RuntimeError("Configure TELEGRAM_BOT_TOKEN.")

    if not external_url:
        raise RuntimeError("RENDER_EXTERNAL_URL não foi fornecida pelo Render.")

    webhook_path = hashlib.sha256(
        ("brasvolt-webhook-" + token).encode()
    ).hexdigest()[:32]

    webhook_secret = hashlib.sha256(
        ("brasvolt-secret-" + token).encode()
    ).hexdigest()[:40]

    port = int(os.getenv("PORT", "10000"))
    webhook_url = f"{external_url.rstrip('/')}/{webhook_path}"

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(button_handler))

    logger.info("Iniciando Brasvolt Bot com webhook.")

    async with app:
        await app.start()
        await app.updater.start_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=webhook_path,
            webhook_url=webhook_url,
            secret_token=webhook_secret,
            allowed_updates=Update.ALL_TYPES,
        )

        try:
            await asyncio.Event().wait()
        finally:
            await app.updater.stop()
            await app.stop()


if __name__ == "__main__":
    asyncio.run(main())
