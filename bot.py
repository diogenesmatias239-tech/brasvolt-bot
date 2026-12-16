
import logging
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)

WELCOME = (
    "Bem-vindo à Brasvolt!\n\n"
    "Escolha uma opção no menu abaixo.\n\n"
    "Esta versão é informativa e ainda não realiza "
    "operações financeiras."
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
    [
        InlineKeyboardButton("🎧 Atendimento", callback_data="suporte")
    ],
])

RESPONSES = {
    "cadastro": (
        "📝 CADASTRO\n\n"
        "O cadastro ainda está em desenvolvimento. "
        "Não envie CPF ou documentos pelo chat."
    ),
    "investir": (
        "📈 INVESTIR\n\n"
        "Consulte as informações oficiais, condições, "
        "taxas e riscos antes de qualquer decisão. "
        "Este bot não recebe investimentos."
    ),
    "meus_investimentos": (
        "📂 MEUS INVESTIMENTOS\n\n"
        "A consulta individual ainda não está disponível."
    ),
    "rendimentos": (
        "💹 RENDIMENTOS\n\n"
        "Não há rendimentos calculados ou creditados "
        "por este bot."
    ),
    "saldo": (
        "💰 MEU SALDO\n\n"
        "A consulta de saldo ainda está em desenvolvimento."
    ),
    "saque": (
        "🏦 SAQUE\n\n"
        "As solicitações de saque ainda não estão habilitadas. "
        "Não envie dados bancários pelo chat."
    ),
    "planos": (
        "📋 PLANOS\n\n"
        "As condições e documentos dos planos ainda "
        "precisam ser publicados e verificados."
    ),
    "indicar": (
        "🤝 INDICAR\n\n"
        "O programa de indicações ainda não está ativo. "
        "Nenhuma comissão está disponível neste momento."
    ),
    "suporte": (
        "🎧 ATENDIMENTO\n\n"
        "Bem-vindo ao atendimento Brasvolt. "
        "O canal de suporte será divulgado em breve."
    ),
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        WELCOME,
        reply_markup=MENU
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def button_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    response = RESPONSES.get(
        query.data,
        "Opção não reconhecida."
    )

    await query.message.reply_text(
        response,
        reply_markup=MENU
    )


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise RuntimeError(
            "Configure a variável TELEGRAM_BOT_TOKEN."
        )

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("Brasvolt Bot iniciado!")

    app.run_polling()


if __name__ == "__main__":
    main()
