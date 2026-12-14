"""API didática para movimentação de contas fictícias."""

import os
from contextlib import asynccontextmanager

import aiosqlite
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field


def conectar():
    return aiosqlite.connect(os.getenv("BANCO_DB", "banco.db"), timeout=10)


@asynccontextmanager
async def lifespan(app):
    async with conectar() as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS contas (
            id INTEGER PRIMARY KEY,
            titular TEXT NOT NULL,
            saldo INTEGER NOT NULL DEFAULT 0
                CHECK (saldo >= 0 AND typeof(saldo) = 'integer')
        );
        CREATE TABLE IF NOT EXISTS movimentos (
            id INTEGER PRIMARY KEY,
            conta INTEGER NOT NULL REFERENCES contas(id),
            tipo TEXT NOT NULL,
            valor_centavos INTEGER NOT NULL,
            outra_conta INTEGER REFERENCES contas(id),
            data_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS por_conta ON movimentos(conta, id);
        """)
    yield


app = FastAPI(title="Banco Escola", version="1.0.0", lifespan=lifespan,
              description="Simulação local sem autenticação. Use apenas dados fictícios e centavos.")


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NovaConta(Entrada):
    titular: str = Field(min_length=1, max_length=80)


class Valor(Entrada):
    valor_centavos: int = Field(gt=0, le=1_000_000_000, strict=True)


class Transferencia(Valor):
    destino: int = Field(gt=0, strict=True)


async def buscar(db, conta_id):
    async with db.execute("SELECT titular, saldo FROM contas WHERE id = ?", (conta_id,)) as cur:
        linha = await cur.fetchone()
    if linha is None:
        raise HTTPException(404, "Conta não encontrada")
    return {"id": conta_id, "titular": linha[0], "saldo_centavos": linha[1]}


@app.post("/contas", status_code=201)
async def criar_conta(dados: NovaConta):
    async with conectar() as db:
        cur = await db.execute("INSERT INTO contas(titular) VALUES (?)", (dados.titular,))
        conta = await buscar(db, cur.lastrowid)
        await db.commit()
        return conta


@app.get("/contas/{conta_id}")
async def consultar_conta(conta_id: int):
    async with conectar() as db:
        return await buscar(db, conta_id)


async def registrar(db, conta_id, tipo, valor, outra=None):
    conta = await buscar(db, conta_id)
    saldo = conta["saldo_centavos"] + valor
    if saldo < 0:
        raise HTTPException(409, "Saldo insuficiente")
    await db.execute("UPDATE contas SET saldo = ? WHERE id = ?", (saldo, conta_id))
    await db.execute(
        "INSERT INTO movimentos(conta, tipo, valor_centavos, outra_conta) VALUES (?, ?, ?, ?)",
        (conta_id, tipo, valor, outra),
    )
    return {"id": conta_id, "saldo_centavos": saldo}


async def movimentar(conta_id, tipo, valor, destino=None):
    async with conectar() as db:
        # Reserva a escrita antes de ler o saldo para evitar saques concorrentes indevidos.
        await db.execute("BEGIN IMMEDIATE")
        try:
            resultado = await registrar(db, conta_id, tipo, valor, destino)
            if destino is not None:
                await registrar(db, destino, "transferencia_recebida", -valor, conta_id)
            await db.commit()
            return resultado
        except Exception:
            await db.rollback()
            raise


@app.post("/contas/{conta_id}/depositos")
async def depositar(conta_id: int, dados: Valor):
    return await movimentar(conta_id, "deposito", dados.valor_centavos)


@app.post("/contas/{conta_id}/saques")
async def sacar(conta_id: int, dados: Valor):
    return await movimentar(conta_id, "saque", -dados.valor_centavos)


@app.post("/contas/{conta_id}/transferencias")
async def transferir(conta_id: int, dados: Transferencia):
    if conta_id == dados.destino:
        raise HTTPException(422, "Escolha outra conta de destino")
    return await movimentar(conta_id, "transferencia_enviada", -dados.valor_centavos, dados.destino)


@app.get("/contas/{conta_id}/extrato")
async def extrato(conta_id: int, limite: int = Query(20, ge=1, le=100),
                  deslocamento: int = Query(0, ge=0)):
    async with conectar() as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN")
        conta = await buscar(db, conta_id)
        async with db.execute(
            "SELECT id, tipo, valor_centavos, outra_conta, data_utc FROM movimentos "
            "WHERE conta = ? ORDER BY id DESC LIMIT ? OFFSET ?",
            (conta_id, limite, deslocamento),
        ) as cur:
            return {**conta, "movimentos": [dict(row) for row in await cur.fetchall()]}
