
import asyncio
import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from appwrite.client import Client
from appwrite.id import ID
from appwrite.services.tables_db import TablesDB

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import NetworkError
from telegram.request import HTTPXRequest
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
        InlineKeyboardButton("🔗 Vincular conta", callback_data="vincular"),
    ],
    [
        InlineKeyboardButton("📈 Investir", callback_data="investir"),
        InlineKeyboardButton("📂 Meus investimentos", callback_data="meus_investimentos"),
    ],
    [
        InlineKeyboardButton("💹 Rendimentos", callback_data="rendimentos"),
        InlineKeyboardButton("💰 Saldo", callback_data="saldo"),
    ],
    [
        InlineKeyboardButton("🏦 Saque", callback_data="saque"),
        InlineKeyboardButton("📋 Planos", callback_data="planos"),
    ],
    [
        InlineKeyboardButton("🤝 Indicar", callback_data="indicar"),
        InlineKeyboardButton("🎧 Atendimento", callback_data="suporte"),
    ],
])

RESPONSES = {
    "cadastro": (
        "📝 CADASTRO\n\n"
        "Acesse https://brasvolt-conta.onrender.com para criar sua conta. "
        "Confirme seu e-mail antes de entrar."
    ),
    "investir": (
        "📈 INVESTIR\n\n"
        "Consulte as informações oficiais, condições, taxas e riscos. "
        "Este bot não recebe investimentos."
    ),
    "meus_investimentos": (
        "📂 MEUS INVESTIMENTOS\n\n"
        "A consulta individual ainda não está disponível."
    ),
    "rendimentos": (
        "💹 RENDIMENTOS\n\n"
        "Não há rendimentos calculados ou creditados por este bot."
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
        "As condições e documentos dos planos ainda precisam ser publicados."
    ),
    "indicar": (
        "🤝 INDICAR\n\n"
        "O programa de indicações ainda não está ativo."
    ),
    "suporte": (
        "🎧 ATENDIMENTO\n\n"
        "O canal de suporte será divulgado em breve."
    ),
}


def create_appwrite_client():
    client = Client()
    client.set_endpoint(os.environ["APPWRITE_ENDPOINT"])
    client.set_project(os.environ["APPWRITE_PROJECT_ID"])
    client.set_key(os.environ["APPWRITE_API_KEY"])
    return client


def save_link_code(user, code_hash, expires_at):
    database_id = os.environ["APPWRITE_DATABASE_ID"]
    table_id = os.environ["APPWRITE_LINK_TABLE_ID"]

    tables_db = TablesDB(create_appwrite_client())

    return tables_db.create_row(
        database_id=database_id,
        table_id=table_id,
        row_id=ID.unique(),
        data={
            "codeHash": code_hash,
            "telegramUserId": str(user.id),
            "telegramUsername": (user.username or "")[:64],
            "expiresAt": expires_at,
            "used": False,
        },
    )


async def create_link_code(update, context):
    user = update.effective_user

    if not user:
        return

    try:
        code = secrets.token_hex(4).upper()
        code_hash = hashlib.sha256(
            code.encode("utf-8")
        ).hexdigest()

        expires_at = (
            datetime.now(timezone.utc) + timedelta(minutes=10)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")

        await asyncio.to_thread(
            save_link_code,
            user,
            code_hash,
            expires_at,
        )

        await update.effective_message.reply_text(
            "🔗 VINCULAR CONTA BRASVOLT\n\n"
            "Seu código temporário é:\n\n"
            f"<code>{code}</code>\n\n"
            "Entre em https://brasvolt-conta.onrender.com "
            "e informe esse código na opção de vincular Telegram.\n\n"
            "O código expira em 10 minutos e só pode ser usado uma vez. "
            "Não compartilhe com ninguém.",
            parse_mode="HTML",
        )

    except Exception:
        logger.exception("Erro ao gerar código de vinculação.")
        await update.effective_message.reply_text(
            "Não foi possível gerar seu código agora. "
            "Tente novamente mais tarde."
        )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        WELCOME,
        reply_markup=MENU,
    )


async def help_command(update, context):
    await start(update, context)


async def button_handler(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "vincular":
        await create_link_code(update, context)
        return

    response = RESPONSES.get(
        query.data,
        "Opção não reconhecida."
    )

    await query.message.reply_text(
        response,
        reply_markup=MENU,
    )


async def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    external_url = os.getenv("RENDER_EXTERNAL_URL")

    if not token:
        raise RuntimeError("Configure TELEGRAM_BOT_TOKEN.")

    if not external_url:
        raise RuntimeError("RENDER_EXTERNAL_URL não foi fornecida.")

    webhook_path = hashlib.sha256(
        ("brasvolt-webhook-" + token).encode()
    ).hexdigest()[:32]

    webhook_secret = hashlib.sha256(
        ("brasvolt-secret-" + token).encode()
    ).hexdigest()[:40]

    port = int(os.getenv("PORT", "10000"))
    webhook_url = f"{external_url.rstrip('/')}/{webhook_path}"

    telegram_request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=60,
        read_timeout=60,
        write_timeout=60,
        pool_timeout=60,
    )

    app = (
        Application.builder()
        .token(token)
        .request(telegram_request)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(button_handler))

    logger.info("Iniciando Brasvolt Bot.")

    while True:
        try:
            await app.initialize()
            break
        except NetworkError:
            logger.exception(
                "Falha de conexão com Telegram. "
                "Nova tentativa em 10 segundos."
            )
            await asyncio.sleep(10)

    try:
        await app.start()

        await app.updater.start_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=webhook_path,
            webhook_url=webhook_url,
            secret_token=webhook_secret,
            allowed_updates=Update.ALL_TYPES,
        )

        logger.info("Webhook do Brasvolt Bot iniciado.")
        await asyncio.Event().wait()

    finally:
        if app.updater.running:
            await app.updater.stop()

        if app.running:
            await app.stop()

        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
