
import hashlib
import logging
import os
import re
from datetime import datetime, timezone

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
APPWRITE_API_KEY = os.environ["APPWRITE_API_KEY"]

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


def admin_client():
    client = Client()
    client.set_endpoint(APPWRITE_ENDPOINT)
    client.set_project(APPWRITE_PROJECT_ID)
    client.set_key(APPWRITE_API_KEY)
    return client


def authenticated_user_id(jwt):
    if not jwt or len(jwt) > 4096:
        raise HTTPException(status_code=401, detail="Sessão inválida.")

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
                detail="Confirme seu e-mail antes de vincular o Telegram."
            )

        user_id = user_data.get("$id") or user_data.get("id")

        if not user_id:
            raise HTTPException(status_code=401, detail="Sessão inválida.")

        return str(user_id)

    except HTTPException:
        raise
    except Exception:
        logger.info("Falha ao validar JWT Appwrite.", exc_info=True)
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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/link")
def link_telegram(
    payload: LinkRequest,
    authorization: str = Header(default="")
):
    match = re.fullmatch(
        r"Bearer\s+(.+)",
        authorization,
        flags=re.IGNORECASE
    )

    if not match:
        raise HTTPException(
            status_code=401,
            detail="Entre na sua conta novamente."
        )

    user_id = authenticated_user_id(match.group(1).strip())

    code = payload.code.strip().upper()

    if not re.fullmatch(r"[A-F0-9]{16}", code):
        raise HTTPException(status_code=400, detail="Código inválido.")

    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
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

        rows = result.rows

        if len(rows) != 1:
            raise HTTPException(
                status_code=400,
                detail="Código inválido ou já utilizado."
            )

        row_id, data = row_to_dict(rows[0])

        if not row_id:
            raise HTTPException(
                status_code=500,
                detail="Não foi possível validar o código."
            )

        if data.get("used") is True:
            raise HTTPException(
                status_code=400,
                detail="Este código já foi utilizado."
            )

        if data.get("appwriteUserId"):
            raise HTTPException(
                status_code=400,
                detail="Este código já foi vinculado."
            )

        expires = data.get("expiresAt")

        if not expires:
            raise HTTPException(
                status_code=400,
                detail="Código inválido."
            )

        expires_at = datetime.fromisoformat(
            str(expires).replace("Z", "+00:00")
        )

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if expires_at <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=400,
                detail="Este código expirou. Gere outro no Telegram."
            )

        if not data.get("telegramUserId"):
            raise HTTPException(
                status_code=400,
                detail="Código inválido."
            )

        tables.update_row(
            database_id=APPWRITE_DATABASE_ID,
            table_id=APPWRITE_LINK_TABLE_ID,
            row_id=row_id,
            data={
                "used": True,
                "appwriteUserId": user_id,
            },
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
