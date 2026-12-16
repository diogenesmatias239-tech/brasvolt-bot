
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

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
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
DATABASE_ID = os.environ["APPWRITE_DATABASE_ID"]
WELCOME_TABLE_ID = os.environ["APPWRITE_WELCOME_TABLE_ID"]
LINK_TABLE_ID = os.environ["APPWRITE_LINK_TABLE_ID"]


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
    "sujeitos a regulamento e confirmação das condições.\n\n"
    "Nosso compromisso é apresentar informações, condições e riscos com "
    "clareza antes de qualquer decisão. Investimentos envolvem riscos."
)


LINK_MESSAGE = (
    "🔗 VINCULAR SUA CONTA BRASVOLT\n\n"
    "Seu cadastro foi identificado!\n\n"
    "Agora precisamos conectar sua conta Brasvolt ao Telegram.\n\n"
    "Toque no botão abaixo para gerar seu código de vinculação."
)


MENU_TEXT = (
    "🏦 BRASVOLT\n\n"
    "Sua conta está vinculada com sucesso!\n\n"
    "Escolha uma opção:"
)


LINK_MENU = InlineKeyboardMarkup([
    [
        InlineKeyboardButton(
            "🔗 Vincular conta",
            callback_data="vincular"
        )
    ],
    [
        InlineKeyboardButton(
            "💬 Atendimento",
            callback_data="suporte"
        )
    ],
])


MENU = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📈 Investir", callback_data="investir"),
        InlineKeyboardButton(
            "📂 Meus investimentos",
            callback_data="meus_investimentos"
        ),
    ],
    [
        InlineKeyboardButton(
            "💹 Rendimentos",
            callback_data="rendimentos"
        ),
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


def now_iso():
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def create_appwrite_client():
    client = Client()
    client.set_endpoint(os.environ["APPWRITE_ENDPOINT"])
    client.set_project(os.environ["APPWRITE_PROJECT_ID"])
    client.set_key(os.environ["APPWRITE_API_KEY"])
    return client


def row_to_dict(row):
    if hasattr(row, "model_dump"):
        raw = row.model_dump(by_alias=True)
    elif isinstance(row, dict):
        raw = row
    else:
        raw = {}

    data = raw.get("data")

    if not isinstance(data, dict):
        data = raw

    row_id = raw.get("$id") or raw.get("id")

    return row_id, data


def get_welcome_record(telegram_user_id):
    tables = TablesDB(create_appwrite_client())

    result = tables.list_rows(
        database_id=DATABASE_ID,
        table_id=WELCOME_TABLE_ID,
        queries=[
            Query.equal("telegramUserId", str(telegram_user_id)),
            Query.limit(1),
        ],
    )

    if not result.rows:
        return None, None

    return row_to_dict(result.rows[0])


def create_welcome_record(user, message_id, chat_id, signup_token):
    tables = TablesDB(create_appwrite_client())

    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=7)
    ).isoformat(timespec="seconds").replace("+00:00", "Z")

    token_hash = hashlib.sha256(
        signup_token.encode("utf-8")
    ).hexdigest()

    return tables.create_row(
        database_id=DATABASE_ID,
        table_id=WELCOME_TABLE_ID,
        row_id=ID.unique(),
        data={
            "telegramUserId": str(user.id),
            "createdAt": now_iso(),
            "status": "welcome",
            "chatId": str(chat_id),
            "messageId": int(message_id),
            "updatedAt": now_iso(),
            "signupTokenHash": token_hash,
            "signupTokenExpiresAt": expires_at,
        },
    )


def update_message_reference(row_id, chat_id, message_id):
    tables = TablesDB(create_appwrite_client())

    return tables.update_row(
        database_id=DATABASE_ID,
        table_id=WELCOME_TABLE_ID,
        row_id=row_id,
        data={
            "chatId": str(chat_id),
            "messageId": int(message_id),
            "updatedAt": now_iso(),
        },
    )


def save_link_code(user, code_hash, expires_at):
    tables = TablesDB(create_appwrite_client())

    return tables.create_row(
        database_id=DATABASE_ID,
        table_id=LINK_TABLE_ID,
        row_id=ID.unique(),
        data={
            "codeHash": code_hash,
            "telegramUserId": str(user.id),
            "telegramUsername": (user.username or "")[:64],
            "expiresAt": expires_at,
            "used": False,
        },
    )


async def edit_saved_message(
    bot,
    row_id,
    chat_id,
    message_id,
    text,
    keyboard,
):
    try:
        await bot.edit_message_text(
            chat_id=int(chat_id),
            message_id=int(message_id),
            text=text,
            reply_markup=keyboard,
        )
        return True

    except Exception as error:
        if "message is not modified" in str(error).lower():
            return True

        logger.warning(
            "Não foi possível editar a mensagem anterior: %s",
            error,
        )

    # Se a mensagem antiga não existir mais, cria uma nova
    # e atualiza a referência salva no Appwrite.
    sent = await bot.send_message(
        chat_id=int(chat_id),
        text=text,
        reply_markup=keyboard,
    )

    await asyncio.to_thread(
        update_message_reference,
        row_id,
        sent.chat_id,
        sent.message_id,
    )

    return True


async def create_link_code(query):
    user = query.from_user

    try:
        code = secrets.token_hex(8).upper()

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

        # A mesma mensagem passa a mostrar o código.
        # O botão desaparece enquanto o código é exibido.
        await query.message.edit_text(
            "🔗 CÓDIGO DE VINCULAÇÃO\n\n"
            "Use este código no site Brasvolt:\n\n"
            f"<code>{code}</code>\n\n"
            "O código expira em 10 minutos e só pode ser utilizado uma vez.\n"
            "Não compartilhe este código.",
            parse_mode="HTML",
        )

    except Exception:
        logger.exception("Erro ao gerar código de vinculação.")

        await query.message.reply_text(
            "Não foi possível gerar seu código agora. "
            "Envie /start para tentar novamente."
        )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not user or not message:
        return

    try:
        record_id, data = await asyncio.to_thread(
            get_welcome_record,
            user.id,
        )

        # PRIMEIRA ENTRADA
        if not record_id:
            signup_token = secrets.token_urlsafe(32)

            signup_url = (
                SITE_URL + "/?signup=" + signup_token
            )

            first_menu = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "📝 Cadastrar",
                        url=signup_url,
                    )
                ],
                [
                    InlineKeyboardButton(
                        "💬 Atendimento",
                        callback_data="suporte",
                    )
                ],
            ])

            sent = await message.reply_text(
                WELCOME,
                reply_markup=first_menu,
            )

            await asyncio.to_thread(
                create_welcome_record,
                user,
                sent.message_id,
                sent.chat_id,
                signup_token,
            )
            return

        status = data.get("status", "welcome")
        chat_id = data.get("chatId")
        message_id = data.get("messageId")

        # SE AINDA ESTÁ NA ETAPA DE BOAS-VINDAS,
        # NÃO CRIA OUTRA MENSAGEM.
        if status == "welcome":
            return

        # CADASTRO CONCLUÍDO: MOSTRA SOMENTE VINCULAR CONTA.
        if status == "awaiting_link":
            if chat_id and message_id:
                await edit_saved_message(
                    context.bot,
                    record_id,
                    chat_id,
                    message_id,
                    LINK_MESSAGE,
                    LINK_MENU,
                )
            return

        # CONTA VINCULADA: MOSTRA SOMENTE O MENU PRINCIPAL.
        if status == "linked":
            if chat_id and message_id:
                await edit_saved_message(
                    context.bot,
                    record_id,
                    chat_id,
                    message_id,
                    MENU_TEXT,
                    MENU,
                )
            return

        await message.reply_text(
            "Não foi possível identificar a etapa da sua conta. "
            "Entre em contato com o atendimento."
        )

    except Exception:
        logger.exception("Erro ao processar /start.")

        await message.reply_text(
            "Estamos com uma dificuldade temporária para abrir seu menu. "
            "Tente novamente em alguns instantes."
        )


async def reset_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    user = update.effective_user

    if not user:
        return

    try:
        tables = TablesDB(create_appwrite_client())

        result = await asyncio.to_thread(
            tables.list_rows,
            database_id=DATABASE_ID,
            table_id=WELCOME_TABLE_ID,
            queries=[
                Query.equal("telegramUserId", str(user.id)),
                Query.limit(10),
            ],
        )

        deleted = 0

        for row in result.rows:
            row_id, _ = row_to_dict(row)

            if row_id:
                await asyncio.to_thread(
                    tables.delete_row,
                    database_id=DATABASE_ID,
                    table_id=WELCOME_TABLE_ID,
                    row_id=row_id,
                )
                deleted += 1

        await update.effective_message.reply_text(
            "♻️ Registro resetado.\n\n"
            "Envie /start para começar novamente."
        )

    except Exception:
        logger.exception("Erro ao resetar registro.")

        await update.effective_message.reply_text(
            "Não foi possível resetar agora."
        )


async def help_command(update, context):
    await start(update, context)


async def button_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    await query.answer()

    if query.data == "vincular":
        await create_link_code(query)
        return

    response = RESPONSES.get(
        query.data,
        "Opção não reconhecida.",
    )

    await query.message.reply_text(response)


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
            "O token contém espaços ou caracteres inválidos."
        )

    if not external_url:
        raise RuntimeError(
            "RENDER_EXTERNAL_URL não foi fornecida."
        )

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
