Arquivo: bot.py

import asyncio
import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from appwrite.client import Client
from appwrite.id import ID
from appwrite.query import Query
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
SITE_URL = "https://brasvolt-conta.onrender.com"
WELCOME = (
    "🌐 BEM-VINDO À BRASVOLT! 🚀\n\n"
    "Somos um grupo que apresenta oportunidades relacionadas ao setor "
    "de veículos elétricos, incluindo projetos envolvendo lotes de veículos "
    "da BYD, e informações sobre o mercado financeiro internacional.\n\n"
    "📈 MERCADO DA TURQUIA\n"
    "A proposta apresentada pela Brasvolt menciona uma taxa de 43,83% ao mês. "
    "Esse percentual precisa ter fonte, período e condições confirmados; "
    "não representa rendimento garantido. Taxas de referência não são, por si "
    "só, retorno ao investidor. A tributação depende da situação e da legislação aplicável.\n\n"
    "🤝 PROGRAMA DE INDICAÇÕES\n"
    "A proposta divulgada prevê R$ 100 por indicação válida e comissão de "
    "30% sobre os lucros efetivamente apurados pela pessoa indicada, "
    "sujeitos a regulamento, critérios de elegibilidade e confirmação das condições.\n\n"
    "Nosso compromisso é apresentar informações, condições e riscos com "
    "clareza antes de qualquer decisão. Investimentos envolvem riscos."
)
FIRST_VISIT_MENU = InlineKeyboardMarkup([
    [InlineKeyboardButton("📝 Cadastrar", url=SITE_URL)],
    [InlineKeyboardButton("💬 Atendimento", callback_data="suporte")],
])
MENU = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📝 Cadastrar", url=SITE_URL),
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
        "O programa de indicações ainda depende da publicação de seu regulamento."
    ),
    "suporte": (
        "🎧 ATENDIMENTO\n\n"
        "Aguarde, em instantes alguém irá te atender."
    ),
}
def create_appwrite_client():
    client = Client()
    client.set_endpoint(os.environ["APPWRITE_ENDPOINT"])
    client.set_project(os.environ["APPWRITE_PROJECT_ID"])
    client.set_key(os.environ["APPWRITE_API_KEY"])
    return client
def has_received_welcome(telegram_user_id):
    tables_db = TablesDB(create_appwrite_client())
    result = tables_db.list_rows(
        database_id=os.environ["APPWRITE_DATABASE_ID"],
        table_id=os.environ["APPWRITE_WELCOME_TABLE_ID"],
        queries=[
            Query.equal("telegramUserId", str(telegram_user_id)),
            Query.limit(1),
        ],
    )
    return len(result.rows) > 0
def mark_welcome_sent(user):
    tables_db = TablesDB(create_appwrite_client())
    return tables_db.create_row(
        database_id=os.environ["APPWRITE_DATABASE_ID"],
        table_id=os.environ["APPWRITE_WELCOME_TABLE_ID"],
        row_id=ID.unique(),
        data={
            "telegramUserId": str(user.id),
            "createdAt": datetime.now(timezone.utc).isoformat(
                timespec="seconds"
            ).replace("+00:00", "Z"),
        },
    )
def reset_welcome(telegram_user_id):
    """Apaga somente os registros de boas-vindas deste usuário."""
    tables_db = TablesDB(create_appwrite_client())
    result = tables_db.list_rows(
        database_id=os.environ["APPWRITE_DATABASE_ID"],
        table_id=os.environ["APPWRITE_WELCOME_TABLE_ID"],
        queries=[
            Query.equal("telegramUserId", str(telegram_user_id)),
            Query.limit(10),
        ],
    )
    deleted = 0
    for row in result.rows:
        row_data = {}
        if hasattr(row, "model_dump"):
            row_data = row.model_dump(by_alias=True)
            if not isinstance(row_data, dict):
                row_data = {}
        elif isinstance(row, dict):
            row_data = row
        row_id = (
            row_data.get("$id")
            or row_data.get("id")
            or getattr(row, "id", None)
            or getattr(row, "$id", None)
        )
        if not row_id:
            raise RuntimeError(
                "Não foi possível identificar o registro no Appwrite."
            )
        tables_db.delete_row(
            database_id=os.environ["APPWRITE_DATABASE_ID"],
            table_id=os.environ["APPWRITE_WELCOME_TABLE_ID"],
            row_id=row_id,
        )
        deleted += 1
    return deleted
def save_link_code(user, code_hash, expires_at):
    tables_db = TablesDB(create_appwrite_client())
    return tables_db.create_row(
        database_id=os.environ["APPWRITE_DATABASE_ID"],
        table_id=os.environ["APPWRITE_LINK_TABLE_ID"],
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
            f"Entre em {SITE_URL} e informe esse código na opção de "
            "vincular Telegram.\n\n"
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
    user = update.effective_user
    if not user:
        return
    try:
        already_seen = await asyncio.to_thread(
            has_received_welcome,
            user.id,
        )
        if not already_seen:
            await asyncio.to_thread(mark_welcome_sent, user)
            await update.effective_message.reply_text(
                WELCOME,
                reply_markup=FIRST_VISIT_MENU,
            )
            return
        await update.effective_message.reply_text(
            "Bem-vindo de volta à Brasvolt! Escolha uma opção:",
            reply_markup=MENU,
        )
    except Exception:
        logger.exception(
            "Não foi possível consultar/salvar a primeira visita."
        )
        await update.effective_message.reply_text(
            "Estamos com uma dificuldade temporária para abrir seu menu. "
            "Tente novamente em alguns instantes."
        )
async def reset_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    if not user:
        return
    try:
        deleted = await asyncio.to_thread(
            reset_welcome,
            user.id,
        )
        if deleted:
            await update.effective_message.reply_text(
                "♻️ Registro resetado com sucesso!\n\n"
                "Envie /start para receber a apresentação inicial novamente."
            )
        else:
            await update.effective_message.reply_text(
                "Seu registro de boas-vindas já estava limpo.\n\n"
                "Envie /start para começar."
            )
    except Exception:
        logger.exception("Erro ao resetar a primeira visita.")
        await update.effective_message.reply_text(
            "Não foi possível resetar agora. "
            "Tente novamente mais tarde."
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
    token = (
        os.getenv("TELEGRAM_BOT_TOKEN", "")
        .replace("\r", "")
        .replace("\n", "")
        .strip()
    )
    external_url = (
        os.getenv("RENDER_EXTERNAL_URL", "")
        .replace("\r", "")
        .replace("\n", "")
        .strip()
    )
    if not token:
        raise RuntimeError("Configure TELEGRAM_BOT_TOKEN.")
    if any(char.isspace() for char in token):
        raise RuntimeError(
            "O token do Telegram contém espaços ou caracteres inválidos. "
            "Confira a variável no Render."
        )
    if not external_url:
        raise RuntimeError("RENDER_EXTERNAL_URL não foi fornecida.")
    if not os.getenv("APPWRITE_WELCOME_TABLE_ID"):
        raise RuntimeError("Configure APPWRITE_WELCOME_TABLE_ID.")
    webhook_path = hashlib.sha256(
        ("brasvolt-webhook-" + token).encode()
    ).hexdigest()[:32]
    webhook_secret = hashlib.sha256(
        ("brasvolt-secret-" + token).encode()
    ).hexdigest()[:40]
    port = int(os.getenv("PORT", "10000"))
    webhook_url = (
        f"{external_url.rstrip('/')}/{webhook_path}"
    )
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
    app.add_handler(CommandHandler("reset", reset_command))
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
