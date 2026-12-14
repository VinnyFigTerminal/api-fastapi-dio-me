import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from main import app


pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def api(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_DB", str(tmp_path / "teste.db"))
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as cliente:
        for nome in ("Ana", "Bia"):
            r = await cliente.post("/contas", json={"titular": nome})
            assert r.status_code == 201 and r.json()["saldo_centavos"] == 0
        yield cliente


async def test_fluxo(api):
    await api.post("/contas/1/depositos", json={"valor_centavos": 10000})
    await api.post("/contas/1/saques", json={"valor_centavos": 2000})
    r = await api.post("/contas/1/transferencias", json={"destino": 2, "valor_centavos": 3000})
    assert r.json()["saldo_centavos"] == 5000
    assert (await api.get("/contas/2")).json()["saldo_centavos"] == 3000
    itens = (await api.get("/contas/1/extrato")).json()["movimentos"]
    assert [m["valor_centavos"] for m in itens] == [-3000, -2000, 10000]
    assert (await api.get("/contas/2/extrato")).json()["movimentos"][0]["outra_conta"] == 1
    pagina = (await api.get("/contas/1/extrato?limite=1&deslocamento=1")).json()
    assert pagina["movimentos"] == itens[1:2]


@pytest.mark.parametrize("valor", [0, -1, 1.5, True, "10"])
async def test_valor_invalido(api, valor):
    assert (await api.post("/contas/1/depositos", json={"valor_centavos": valor})).status_code == 422


async def test_destino_inexistente_desfaz_debito(api):
    await api.post("/contas/1/depositos", json={"valor_centavos": 100})
    r = await api.post("/contas/1/transferencias", json={"destino": 99, "valor_centavos": 60})
    assert r.status_code == 404
    conta = (await api.get("/contas/1/extrato")).json()
    assert conta["saldo_centavos"] == 100 and len(conta["movimentos"]) == 1


async def test_mesma_conta(api):
    r = await api.post("/contas/1/transferencias", json={"destino": 1, "valor_centavos": 5})
    assert r.status_code == 422


async def test_saques_simultaneos(api):
    await api.post("/contas/1/depositos", json={"valor_centavos": 100})

    respostas = await asyncio.gather(*[
        api.post("/contas/1/saques", json={"valor_centavos": 80}) for _ in range(2)
    ])
    assert sorted(r.status_code for r in respostas) == [200, 409]
    assert (await api.get("/contas/1")).json()["saldo_centavos"] == 20


async def test_documentacao(api):
    assert (await api.get("/docs")).status_code == 200
    assert len((await api.get("/openapi.json")).json()["paths"]) == 6
