
import hashlib
import logging
import os
import re
from datetime import datetime, timezone

import httpx

from appwrite.client import Client
from appwrite.query import Query
from appwrite.services.account import Account
from appwrite.services.tables_db import TablesDB

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("brasvolt-api")


APPWRITE_ENDPOINT = os.environ["APPWRITE_ENDPOINT"]
APPWRITE_PROJECT_ID = os.environ["APPWRITE_PROJECT_ID"]
APPWRITE_DATABASE_ID = os.environ["APPWRITE_DATABASE_ID"]
APPWRITE_LINK_TABLE_ID = os.environ["APPWRITE_LINK_TABLE_ID"]
APPWRITE_WELCOME_TABLE_ID = os.environ["APPWRITE_WELCOME_TABLE_ID"]
APPWRITE_API_KEY = os.environ["APPWRITE_API_KEY"]

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

MENU_TEXT = (
    "🏦 BRASVOLT\n\n"
    "Sua conta está vinculada com sucesso!\n\n"
    "Escolha uma opção:"
)

LINK_TEXT = (
    "🔗 VINCULAR SUA CONTA BRASVOLT\n\n"
    "Seu cadastro foi identificado!\n\n"
    "Agora precisamos conectar sua conta Brasvolt ao Telegram.\n\n"
    "Toque no botão abaixo para gerar seu código de vinculação."
)

MENU_KEYBOARD = {
    "inline_keyboard": [
        [
            {
                "text": "📈 Investir",
                "callback_data": "investir"
            },
            {
                "text": "📂 Meus investimentos",
                "callback_data": "meus_investimentos"
            }
        ],
        [
            {
                "text": "💹 Rendimentos",
                "callback_data": "rendimentos"
            },
            {
                "text": "💰 Saldo",
                "callback_data": "saldo"
            }
        ],
        [
            {
                "text": "🏦 Saque",
                "callback_data": "saque"
            },
            {
                "text": "📋 Planos",
                "callback_data": "planos"
            }
        ],
        [
            {
                "text": "🤝 Indicar",
                "callback_data": "indicar"
            },
            {
                "text": "🎧 Atendimento",
                "callback_data": "suporte"
            }
        ]
    ]
}

LINK_KEYBOARD = {
    "inline_keyboard": [
        [
            {
                "text": "🔗 Gerar código de vinculação",
                "callback_data": "vincular"
            }
        ],
        [
            {
                "text": "💬 Atendimento",
                "callback_data": "suporte"
            }
        ]
    ]
}


app = FastAPI(title="Brasvolt Account API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://brasvolt-conta.onrender.com"],
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class LinkRequest(BaseModel):
    code: str = Field(min_length=16, max_length=16)


class RegisteredRequest(BaseModel):
    signupToken: str = Field(min_length=20, max_length=200)


def admin_client():
    client = Client()
    client.set_endpoint(APPWRITE_ENDPOINT)
    client.set_project(APPWRITE_PROJECT_ID)
    client.set_key(APPWRITE_API_KEY)
    return client


def authenticated_user_id(jwt):
    if not jwt or len(jwt) > 4096:
        raise HTTPException(
            status_code=401,
            detail="Sessão inválida."
        )

    client = Client()
    client.set_endpoint(APPWRITE_ENDPOINT)
    client.set_project(APPWRITE_PROJECT_ID)
    client.set_jwt(jwt)

    try:
        user = Account(client).get()

        if hasattr(user, "model_dump"):
            user_data = user.model_dump(by_alias=True)
        elif isinstance(user, dict):
            user_data = user
        else:
            user_data = {}

        if not user_data.get("emailVerification"):
            raise HTTPException(
                status_code=403,
                detail="Confirme seu e-mail antes de continuar."
            )

        user_id = user_data.get("$id") or user_data.get("id")

        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Sessão inválida."
            )

        return str(user_id)

    except HTTPException:
        raise
    except Exception:
        logger.info(
            "Falha ao validar JWT Appwrite.",
            exc_info=True
        )
        raise HTTPException(
            status_code=401,
            detail="Sessão expirada. Entre novamente."
        )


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


def find_welcome_by_token(token_hash):
    tables = TablesDB(admin_client())

    result = tables.list_rows(
        database_id=APPWRITE_DATABASE_ID,
        table_id=APPWRITE_WELCOME_TABLE_ID,
        queries=[
            Query.equal("signupTokenHash", token_hash),
            Query.limit(2),
        ],
    )

    if len(result.rows) != 1:
        return None, None

    return row_to_dict(result.rows[0])


def find_welcome_by_telegram_id(telegram_user_id):
    tables = TablesDB(admin_client())

    result = tables.list_rows(
        database_id=APPWRITE_DATABASE_ID,
        table_id=APPWRITE_WELCOME_TABLE_ID,
        queries=[
            Query.equal(
                "telegramUserId",
                str(telegram_user_id)
            ),
            Query.limit(2),
        ],
    )

    if len(result.rows) != 1:
        return None, None

    return row_to_dict(result.rows[0])


def update_welcome(row_id, data):
    tables = TablesDB(admin_client())

    return tables.update_row(
        database_id=APPWRITE_DATABASE_ID,
        table_id=APPWRITE_WELCOME_TABLE_ID,
        row_id=row_id,
        data=data,
    )


def telegram_edit_message(chat_id, message_id, text, keyboard):
    url = (
        "https://api.telegram.org/bot"
        + TELEGRAM_BOT_TOKEN
        + "/editMessageText"
    )

    payload = {
        "chat_id": chat_id,
        "message_id": int(message_id),
        "text": text,
        "reply_markup": keyboard,
    }

    try:
        response = httpx.post(
            url,
            json=payload,
            timeout=20,
        )

        response.raise_for_status()
        result = response.json()

        if not result.get("ok"):
            raise RuntimeError(
                result.get("description", "Erro no Telegram.")
            )

        return True

    except Exception:
        logger.exception(
            "Não foi possível editar a mensagem no Telegram."
        )
        return False


def parse_expiration(value):
    if not value:
        return None

    expiration = datetime.fromisoformat(
        str(value).replace("Z", "+00:00")
    )

    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    return expiration


def get_bearer_token(authorization):
    match = re.fullmatch(
        r"Bearer\s+(.+)",
        authorization or "",
        flags=re.IGNORECASE
    )

    if not match:
        raise HTTPException(
            status_code=401,
            detail="Entre na sua conta novamente."
        )

    return match.group(1).strip()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/registered")
def registered(
    payload: RegisteredRequest,
    authorization: str = Header(default="")
):
    jwt = get_bearer_token(authorization)
    authenticated_user_id(jwt)

    token_hash = hashlib.sha256(
        payload.signupToken.encode("utf-8")
    ).hexdigest()

    try:
        row_id, data = find_welcome_by_token(token_hash)

        if not row_id:
            raise HTTPException(
                status_code=400,
                detail="Código de cadastro inválido ou expirado."
            )

        expiration = parse_expiration(
            data.get("signupTokenExpiresAt")
        )

        if not expiration or expiration <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=400,
                detail="O prazo deste cadastro expirou. "
                       "Inicie novamente pelo Telegram."
            )

        if data.get("status") == "linked":
            return {
                "success": True,
                "message": "Sua conta já está vinculada."
            }

        if data.get("status") == "awaiting_link":
            return {
                "success": True,
                "message": "Cadastro identificado. "
                           "Agora vincule sua conta pelo Telegram."
            }

        chat_id = data.get("chatId")
        message_id = data.get("messageId")

        if not chat_id or not message_id:
            raise HTTPException(
                status_code=500,
                detail="Não foi possível localizar a mensagem do Telegram."
            )

        update_welcome(
            row_id,
            {
                "status": "awaiting_link",
                "updatedAt": datetime.now(
                    timezone.utc
                ).isoformat(timespec="seconds").replace("+00:00", "Z"),
            },
        )

        telegram_edit_message(
            chat_id,
            message_id,
            LINK_TEXT,
            LINK_KEYBOARD,
        )

        return {
            "success": True,
            "message": "Cadastro identificado. "
                       "Agora vincule sua conta pelo Telegram."
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao atualizar etapa do cadastro.")

        raise HTTPException(
            status_code=500,
            detail="Não foi possível atualizar o Telegram agora."
        )


@app.post("/link")
def link_telegram(
    payload: LinkRequest,
    authorization: str = Header(default="")
):
    jwt = get_bearer_token(authorization)
    user_id = authenticated_user_id(jwt)

    code = payload.code.strip().upper()

    if not re.fullmatch(r"[A-F0-9]{16}", code):
        raise HTTPException(
            status_code=400,
            detail="Código inválido."
        )

    code_hash = hashlib.sha256(
        code.encode("utf-8")
    ).hexdigest()

    tables = TablesDB(admin_client())

    try:
        result = tables.list_rows(
            database_id=APPWRITE_DATABASE_ID,
            table_id=APPWRITE_LINK_TABLE_ID,
            queries=[
                Query.equal("codeHash", code_hash),
                Query.limit(2),
            ],
        )

        if len(result.rows) != 1:
            raise HTTPException(
                status_code=400,
                detail="Código inválido ou já utilizado."
            )

        link_row_id, link_data = row_to_dict(result.rows[0])

        if not link_row_id:
            raise HTTPException(
                status_code=500,
                detail="Não foi possível validar o código."
            )

        if link_data.get("used") is True:
            raise HTTPException(
                status_code=400,
                detail="Este código já foi utilizado."
            )

        if link_data.get("appwriteUserId"):
            raise HTTPException(
                status_code=400,
                detail="Este código já foi vinculado."
            )

        expiration = parse_expiration(
            link_data.get("expiresAt")
        )

        if not expiration or expiration <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=400,
                detail="Este código expirou. Gere outro no Telegram."
            )

        telegram_user_id = link_data.get("telegramUserId")

        if not telegram_user_id:
            raise HTTPException(
                status_code=400,
                detail="Código inválido."
            )

        welcome_row_id, welcome_data = find_welcome_by_telegram_id(
            telegram_user_id
        )

        if not welcome_row_id:
            raise HTTPException(
                status_code=400,
                detail="Não foi possível localizar seu cadastro no Telegram."
            )

        tables.update_row(
            database_id=APPWRITE_DATABASE_ID,
            table_id=APPWRITE_LINK_TABLE_ID,
            row_id=link_row_id,
            data={
                "used": True,
                "appwriteUserId": user_id,
            },
        )

        update_welcome(
            welcome_row_id,
            {
                "status": "linked",
                "updatedAt": datetime.now(
                    timezone.utc
                ).isoformat(timespec="seconds").replace("+00:00", "Z"),
                "signupTokenHash": "",
            },
        )

        chat_id = welcome_data.get("chatId")
        message_id = welcome_data.get("messageId")

        if chat_id and message_id:
            telegram_edit_message(
                chat_id,
                message_id,
                MENU_TEXT,
                MENU_KEYBOARD,
            )

        return {
            "success": True,
            "message": "Conta Brasvolt vinculada ao Telegram com sucesso."
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Erro ao vincular conta Telegram.")

        raise HTTPException(
            status_code=500,
            detail="Não foi possível concluir o vínculo agora."
        )
