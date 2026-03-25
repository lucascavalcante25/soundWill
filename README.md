# SoundWill (Tempo Real - CLI + Web Mobile)

SoundWill e um assistente em tempo real para musica, exibindo:

- tom estimado
- BPM
- nota atual detectada da voz/instrumento
- sugestao de proxima nota com antecipacao

## Requisitos

- Python 3.10 ou superior
- Microfone/dispositivo de entrada de audio funcionando
- Conexao com internet para instalar dependencias

## 1) Clonar ou baixar o projeto

Se usar Git:

```bash
git clone https://github.com/lucascavalcante25/soundWill.git
cd soundWill
```

Se baixar ZIP, extraia e abra a pasta `soundWill` no terminal.

## 2) Criar ambiente virtual

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Se `python` nao funcionar, use `py`:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

### Linux/macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 3) Instalar dependencias

Com o ambiente virtual ativado:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4) Modo web — visao geral

O servidor (`server.py`) entrega a interface em `web/` e recebe audio pelo WebSocket `/ws/audio`.

- **PC com microfone:** `http://localhost:8000` costuma bastar.
- **Celular (principalmente iPhone/Safari):** microfone em pagina `http://IP_DA_REDE:8000` costuma **nao** funcionar — o navegador exige **HTTPS** (ou `localhost`). Por isso usamos **Cloudflare Tunnel** (`trycloudflare.com`) para obter um `https://....trycloudflare.com` e liberar o microfone.

Dependencias do modo web no Docker estao em `requirements-web.txt` (inclui `websockets` para o FastAPI/Uvicorn aceitar WebSocket).

---

## 4.1) Proxima vez que abrir — fluxo recomendado (Docker + HTTPS no celular)

Use **dois** terminais PowerShell abertos.

### Terminal A — aplicacao (Docker)

```powershell
cd C:\Workspace\soundWill
docker compose up --build
```

Espere aparecer algo como: `Uvicorn running on http://0.0.0.0:8000`.

Confirme no PC: abra `http://localhost:8000` e veja a pagina do SoundWill.

Para parar: `Ctrl+C` no Terminal A (ou `docker compose down` em outro terminal na mesma pasta).

### Terminal B — tunel HTTPS (Cloudflare)

Com o Terminal A ainda rodando:

```powershell
cloudflared tunnel --url http://localhost:8000
```

O Cloudflare imprime uma URL publica temporaria, por exemplo:

```text
https://ALGO.trycloudflare.com
```

Abra **essa URL no celular**, toque em **Iniciar microfone** e permita o acesso.

Importante:

- Cada vez que voce rodar o comando acima, a URL pode **mudar**.
- Se fechar o Terminal B, o link **para de funcionar** ate subir o tunel de novo.
- O Terminal A (Docker) tambem precisa continuar rodando.

### Instalacao do cloudflared (uma vez)

- Baixe o instalador **`.msi`** em [Releases do cloudflared](https://github.com/cloudflare/cloudflared/releases) (nao baixe o ZIP do codigo-fonte).
- Apos instalar, confira: `cloudflared --version`.

### Docker Desktop

- Antes de `docker compose`, abra o **Docker Desktop** e espere o engine ficar em execucao.
- Se aparecer erro de pipe/API, reinicie o Docker Desktop e tente de novo.

---

## 4.2) Executar o modo web sem Docker (Python local)

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
```

(Com venv ativo e dependencias de `requirements.txt` instaladas.)

No computador:

```text
http://localhost:8000
```

No celular pela rede local (pode falhar no microfone por falta de HTTPS):

```text
http://SEU_IP_LOCAL:8000
```

Para tunel HTTPS, use o mesmo comando do Terminal B apontando para `http://localhost:8000`.

---

## 4.3) Somente Docker (sem tunel)

```powershell
cd C:\Workspace\soundWill
docker compose up --build
```

- PC: `http://localhost:8000`
- Celular na mesma rede: `http://SEU_IP_LOCAL:8000` — util para testar se a pagina abre; microfone no iPhone costuma exigir o fluxo HTTPS da secao 4.1.

Parar:

```bash
docker compose down
```

Observacao: o microfone no modo web e sempre o do **navegador** (PC ou celular), nao do container.

## 5) Executar o modo terminal (legado)

```bash
python main.py
```

Para escolher dispositivo de audio especifico:

1. Liste os dispositivos:

```bash
python -m sounddevice
```

2. Rode com o indice desejado:

```bash
python main.py --device <INDICE>
```

Exemplo:

```bash
python main.py --device 1
```

## 6) Como encerrar

No terminal em execucao, pressione `Ctrl + C`.

## Problemas comuns

### `python` nao encontrado

- Reinstale o Python e marque "Add Python to PATH" durante a instalacao.
- No Windows, pode ser necessario desabilitar o alias da Microsoft Store para Python:
  - Configuracoes -> Aplicativos -> Configuracoes avancadas de aplicativos -> Aliases de execucao de aplicativo.

### `pip` nao encontrado

Use:

```bash
python -m pip install -r requirements.txt
```

### Erro de dispositivo de audio

- Verifique se o microfone esta conectado e permitido no sistema.
- Liste dispositivos com `python -m sounddevice`.
- Passe manualmente o indice com `--device`.

### Nao abre no celular

- Verifique se computador e celular estao na mesma rede.
- Use o IP local correto do computador.
- Libere a porta `8000` no firewall do Windows, se necessario.
- Se estiver em HTTPS forcado no celular, tente em navegador padrao sem VPN/proxy.

### Microfone no celular nao funciona em `http://192.168.x.x`

Comportamento esperado em Safari/iOS e em varios navegadores: `getUserMedia` exige **contexto seguro** (HTTPS ou `localhost`). Solucao: use **Cloudflare Tunnel** (secao 4.1) e abra a URL `https://....trycloudflare.com`.

### `docker compose` nao existe ou erro estranho

- Atualize o Docker Desktop e reinicie o PC se necessario.
- Alternativa sem Compose: `docker build -t soundwill-web .` e `docker run --rm -p 8000:8000 soundwill-web`.

### WebSocket `/ws/audio` com 404 ou aviso "No supported WebSocket library"

A imagem Docker deve instalar `websockets` (ja esta em `requirements-web.txt`). Reconstrua: `docker compose up --build`.

### `cloudflared` fica em "Requesting new quick Tunnel"

- Confirme que `http://localhost:8000` abre no PC.
- Tente `cloudflared tunnel --url http://127.0.0.1:8000`.
- Verifique firewall/antivirus.

### PC sem microfone fisico

No navegador do PC pode aparecer `NotFoundError`. Teste no celular com HTTPS ou conecte um microfone/headset no PC.

### Aliases da Microsoft Store para `python.exe`

Se `python` abrir a Loja ou nao existir: Configuracoes → Aplicativos → Aliases de execucao de aplicativo → desative aliases de Python. Reinstale o Python oficial marcando **Add Python to PATH**.

## Observacoes de compatibilidade

- O projeto funciona sem `crepe` usando fallback de pitch com `librosa.yin`.
- Se quiser maior robustez de pitch, voce pode instalar `crepe` + TensorFlow separadamente.

## Cola rapida (copiar e colar)

```powershell
# Terminal 1 — app
cd C:\Workspace\soundWill
docker compose up --build

# Terminal 2 — HTTPS para o celular (deixe aberto)
cloudflared tunnel --url http://localhost:8000
```

Depois:

1. No PC: `http://localhost:8000`
2. No celular: use a URL `https://....trycloudflare.com` que o Terminal 2 mostrar

## Estrutura principal

- `main.py`: loop principal em tempo real
- `server.py`: servidor FastAPI + WebSocket para interface web/mobile
- `Dockerfile`: imagem para executar modo web
- `docker-compose.yml`: orquestracao local do container web
- `web/index.html`: interface grafica
- `web/app.js`: captura de microfone e streaming de audio para o backend
- `web/style.css`: estilos da interface
- `audio_input.py`: captura de audio e buffer circular
- `pitch_detection.py`: deteccao de pitch (CREPE), suavizacao e estabilizacao
- `key_detection.py`: estimativa de tom
- `beat_tracking.py`: batida/BPM
- `prediction.py`: sugestao da proxima nota
