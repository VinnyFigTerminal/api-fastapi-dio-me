# Banco Escola · API bancária assíncrona

API de estudos em Python para abrir contas fictícias, movimentar saldos e consultar extratos. O FastAPI recebe as requisições, o Pydantic valida os dados e o aiosqlite acessa um banco SQLite local.

> Projeto didático sem autenticação ou autorização. Qualquer cliente com acesso à API pode movimentar qualquer conta. Execute apenas localmente e use dados fictícios.

## Executar no Windows

Com Python 3.13 instalado, abra o PowerShell na pasta do projeto e execute:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

No Linux ou macOS, use `python3 -m venv .venv` e substitua o caminho do executável por `.venv/bin/python`.

Abra o [Swagger UI](http://127.0.0.1:8000/docs), escolha uma operação e clique em **Try it out** e **Execute**. O banco `banco.db` é criado na primeira inicialização e persiste entre execuções. A variável `BANCO_DB` permite escolher outro arquivo.

## Roteiro de teste

Os valores são inteiros em centavos de real. Em um banco novo, crie duas contas antes de iniciar as movimentações. Se já houver contas, use os IDs devolvidos pela API.

| Método | Caminho de exemplo | Corpo JSON |
| --- | --- | --- |
| POST | `/contas` | `{"titular":"Ana"}` e depois `{"titular":"Bia"}` em outro pedido |
| POST | `/contas/1/depositos` | `{"valor_centavos":10000}` |
| POST | `/contas/1/saques` | `{"valor_centavos":2000}` |
| POST | `/contas/1/transferencias` | `{"destino":2,"valor_centavos":3000}` |
| GET | `/contas/2` | Sem corpo |
| GET | `/contas/1/extrato?limite=20&deslocamento=0` | Sem corpo |

Ana termina com **R$ 50,00** e Bia com **R$ 30,00**. O extrato apresenta os movimentos mais recentes primeiro, com horários em UTC. Valores negativos indicam saídas. O limite de cada página varia de 1 a 100.

## Regras e consistência

- A abertura retorna HTTP 201 e saldo zero. Consultas e movimentações bem-sucedidas retornam 200.
- Uma conta inexistente retorna 404. Saldo insuficiente retorna 409. Valores inválidos e transferências para a própria conta retornam 422.
- O valor de cada operação deve ficar entre 1 e 1.000.000.000 de centavos. Usar inteiros evita arredondamentos de ponto flutuante.
- Cada escrita inicia uma transação antes de ler o saldo. O SQLite permite uma escrita por vez. Se o destino falhar, a API desfaz o débito e seu lançamento no extrato.
- Cada envio de uma movimentação válida gera uma nova operação. A API não elimina pedidos repetidos.

## Testes

Na pasta do projeto, execute `.\.venv\Scripts\python.exe -m pytest -q` no Windows ou `.venv/bin/python -m pytest -q` no Linux ou macOS.

Os [testes assíncronos](test_main.py) usam um arquivo temporário por caso. Em um deles, duas requisições tentam sacar 80 centavos de uma conta com 100 centavos. Apenas uma deve passar e o saldo final deve ser 20 centavos.

Consulte o [código da API](main.py) e as [dependências](requirements.txt).
