# SoundWill (Tempo Real)

SoundWill e um assistente em tempo real para contrabaixista, exibindo:

- tom estimado
- BPM
- nota atual
- sugestao de proxima nota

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

## 4) Executar o projeto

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

## 5) Como encerrar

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

## Observacoes de compatibilidade

- O projeto usa `crepe`, que depende de TensorFlow em CPU.
- Em algumas maquinas (principalmente Apple Silicon), pode ser necessario ajuste especifico de TensorFlow (ex.: `tensorflow-macos`).

## Estrutura principal

- `main.py`: loop principal em tempo real
- `audio_input.py`: captura de audio e buffer circular
- `pitch_detection.py`: deteccao de pitch (CREPE), suavizacao e estabilizacao
- `key_detection.py`: estimativa de tom
- `beat_tracking.py`: batida/BPM
- `prediction.py`: sugestao da proxima nota
