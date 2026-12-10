
from __future__ import annotations

import os
import sys
import json
import time
import shutil
import hashlib
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime
from getpass import getpass

try:
    import requests
except ImportError:
    print("Execute: python -m pip install -r requirements.txt")
    input("ENTER para sair...")
    raise SystemExit(1)


# ============================================================
# BLOOD CODEX 2.0
# ============================================================

APP = "BLOOD CODEX"
VERSION = "2.0.0"
MODEL = "claude-opus-5"

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "blood_data"
BACKUPS = DATA / "backups"
UPDATES = DATA / "updates"

CONFIG = DATA / "config.json"
HISTORY = DATA / "history.json"

for folder in (DATA, BACKUPS, UPDATES):
    folder.mkdir(parents=True, exist_ok=True)

API_URL_DEFAULT = "https://api.qronos.me/v1/messages"

# Configure estas URLs quando publicar seu atualizador.
UPDATE_MANIFEST_URL = os.getenv("BLOOD_UPDATE_MANIFEST", "")

MAX_HISTORY = 20
MAX_FILE_SIZE = 1_000_000
MAX_CONTEXT = 35000
TIMEOUT = (15, 180)


# ============================================================
# TEMA DARK BLOOD
# ============================================================

RESET = "\033[0m"
BOLD = "\033[1m"

BLACK = "\033[38;5;16m"
RED = "\033[38;5;124m"
DARK_RED = "\033[38;5;52m"
LIGHT_RED = "\033[38;5;160m"
WHITE = "\033[38;5;250m"
GRAY = "\033[38;5;240m"
GREEN = "\033[38;5;108m"
YELLOW = "\033[38;5;137m"


def paint(text, color=WHITE):
    return f"{color}{text}{RESET}"


def clear():
    os.system("cls" if os.name == "nt" else "clear")


def banner():
    clear()
    print(DARK_RED + BOLD + r"""
██████╗ ██╗      ██████╗  ██████╗ ██████╗
██╔══██╗██║     ██╔═══██╗██╔═══██╗██╔══██╗
██████╔╝██║     ██║   ██║██║   ██║██║  ██║
██╔══██╗██║     ██║   ██║██║   ██║██║  ██║
██████╔╝███████╗╚██████╔╝╚██████╔╝██████╔╝
╚═════╝ ╚══════╝ ╚═════╝  ╚═════╝ ╚═════╝
                 C O D E X
""" + RESET)

    print(DARK_RED + "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" + RESET)
    print(RED + BOLD + "          BLOOD CODEX // ENGINEERING CORE" + RESET)
    print(DARK_RED + "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" + RESET)
    print(GRAY + f" VERSION {VERSION} | MODEL {MODEL}" + RESET)
    print()


# ============================================================
# PERFIS
# ============================================================

PROFILES = {
    "DRY": "Diretor técnico. Coordene o desenvolvimento e tome decisões.",
    "LUCID": "Executor técnico. Implemente tarefas com precisão.",
    "ALICE": "Engenheira de sistemas. Priorize estabilidade e arquitetura.",
    "COMBO2X": "Especialista em debugging e análise de código.",
    "SOLSTICE": "Especialista em C++20, Windows x64 e DirectX.",
    "MC1H": "Especialista em Minecraft Java, Fabric e Gradle.",
    "ZYON": "Engenheiro de software modular e eficiente.",
    "ATLAS": "Arquiteto de projetos e sistemas.",
    "ARCHITECT": "Especialista em arquitetura e escalabilidade.",
    "DEBUGGER": "Investigue erros e apresente correções.",
    "AUDITOR": "Revise código, segurança e desempenho.",
    "BUILDER": "Transforme especificações em implementações completas."
}


# ============================================================
# ESTADO
# ============================================================

def load_json(path, default):
    try:
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            return value
    except (OSError, json.JSONDecodeError):
        pass
    return default


def save_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(value, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    temp.replace(path)


config = load_json(CONFIG, {})
history = load_json(HISTORY, [])

if not isinstance(config, dict):
    config = {}

if not isinstance(history, list):
    history = []

PROFILE = config.get("profile", "DRY")
if PROFILE not in PROFILES:
    PROFILE = "DRY"

PROJECT = None
LAST_USAGE = {}
LAST_EDIT = None

API_URL = config.get("api_url", API_URL_DEFAULT)
API_KEY = os.getenv("QRONOS_API_KEY", "")

session = requests.Session()
session.headers.update({
    "User-Agent": "BLOOD-CODEX/2.0"
})


def save_state():
    save_json(CONFIG, {
        "profile": PROFILE,
        "api_url": API_URL,
        "project": str(PROJECT) if PROJECT else None
    })
    save_json(HISTORY, history)


# ============================================================
# SISTEMA DE API
# ============================================================

def get_system_prompt():
    return f"""
Você é BLOOD CODEX, um assistente avançado de engenharia de software.

PERFIL:
{PROFILE}

DESCRIÇÃO:
{PROFILES[PROFILE]}

IDENTIDADE:
BLOOD CODEX ENGINEERING CORE

REGRAS:
- Responda em português brasileiro.
- Seja técnico, objetivo e organizado.
- Gere código completo quando solicitado.
- Não invente testes executados.
- Preserve funcionalidades existentes.
- Explique dependências e comandos de instalação.
- Analise erros antes de propor correções.
- Não invente APIs ou métodos.
- Se faltar informação, pergunte.
- Nunca afirme que salvou arquivos: o programa controla isso.
- Priorize estabilidade, segurança e manutenção.
"""


def extract_answer(data):
    content = data.get("content", [])

    if isinstance(content, str):
        return content.strip()

    if not isinstance(content, list):
        return ""

    output = []

    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            output.append(block.get("text", ""))

    return "\n".join(output).strip()


def api_request(prompt):
    global LAST_USAGE

    if not API_KEY:
        return "API KEY ausente. Use /key."

    messages = []

    for item in history[-MAX_HISTORY:]:
        role = item.get("role")
        content = item.get("content")

        if role in ("user", "assistant") and isinstance(content, str):
            messages.append({
                "role": role,
                "content": content
            })

    messages.append({
        "role": "user",
        "content": prompt
    })

    payload = {
        "model": MODEL,
        "max_tokens": 10000,
        "system": get_system_prompt(),
        "messages": messages
    }

    headers = {
        "x-api-key": API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }

    # Tentativas para erros temporários de conexão.
    for attempt in range(3):
        try:
            response = session.post(
                API_URL,
                headers=headers,
                json=payload,
                timeout=TIMEOUT
            )

            if response.status_code != 200:
                try:
                    detail = response.json()
                except ValueError:
                    detail = response.text[:2000]

                return (
                    f"ERRO HTTP {response.status_code}\n"
                    f"{json.dumps(detail, ensure_ascii=False, indent=2)}"
                )

            data = response.json()
            answer = extract_answer(data)

            LAST_USAGE = data.get("usage", {})

            if not answer:
                return "A API respondeu sem conteúdo de texto."

            history.append({
                "role": "user",
                "content": prompt
            })

            history.append({
                "role": "assistant",
                "content": answer
            })

            del history[:-MAX_HISTORY]
            save_json(HISTORY, history)

            return answer

        except (requests.ConnectionError, requests.Timeout) as exc:
            if attempt == 2:
                return (
                    "FALHA DE CONEXÃO APÓS 3 TENTATIVAS.\n"
                    f"Detalhes: {exc}\n"
                    "Verifique a internet, endpoint e disponibilidade da Qronos."
                )

            time.sleep(2 ** attempt)

        except requests.RequestException as exc:
            return f"ERRO DE REQUISIÇÃO: {exc}"

        except ValueError:
            return "A resposta da API não é um JSON válido."

    return "Não foi possível concluir a requisição."


# ============================================================
# HISTÓRICO
# ============================================================

def compact():
    global history

    if not history:
        print("Histórico vazio.")
        return

    print(paint("Compactando histórico...", YELLOW))

    transcript = "\n".join(
        f"{item['role']}: {item['content']}"
        for item in history[-MAX_HISTORY:]
    )

    summary = api_request(
        "Crie um resumo técnico compacto deste histórico. "
        "Preserve decisões, tarefas pendentes, nomes de arquivos "
        "e detalhes importantes:\n\n" + transcript
    )

    if summary.startswith("ERRO") or summary.startswith("FALHA"):
        print(paint(summary, RED))
        return

    history = [
        {"role": "user", "content": "Resumo da conversa anterior:\n" + summary}
    ]

    save_json(HISTORY, history)
    print(paint("Histórico compactado.", GREEN))


# ============================================================
# PROJETO
# ============================================================

IGNORED = {
    ".git", ".gradle", ".idea", ".venv", "venv",
    "__pycache__", "node_modules", "build", "dist",
    "target", ".pytest_cache"
}


def choose_project():
    global PROJECT

    value = input("Caminho do projeto: ").strip().strip('"')

    if not value:
        return

    path = Path(value).expanduser()

    if not path.is_dir():
        print(paint("Pasta inválida.", RED))
        return

    PROJECT = path.resolve()
    save_state()

    print(paint(f"Projeto: {PROJECT}", GREEN))


def project_files():
    if not PROJECT:
        return []

    found = []

    for root, dirs, files in os.walk(PROJECT):
        dirs[:] = [d for d in dirs if d not in IGNORED]

        for name in files:
            path = Path(root) / name

            try:
                if path.stat().st_size > MAX_FILE_SIZE:
                    continue
            except OSError:
                continue

            found.append(path)

            if len(found) >= 40:
                return found

    return found


def safe_path(relative):
    if not PROJECT:
        raise ValueError("Selecione um projeto.")

    root = PROJECT.resolve()
    target = (root / relative).resolve()

    if target != root and root not in target.parents:
        raise ValueError("Caminho fora do projeto.")

    return target


def read_file(relative):
    path = safe_path(relative)

    if not path.is_file():
        raise FileNotFoundError("Arquivo não encontrado.")

    if path.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("Arquivo excede o limite de leitura.")

    return path.read_text(encoding="utf-8")


def show_files():
    files = project_files()

    if not files:
        print("Nenhum arquivo encontrado.")
        return

    print(paint("\nARQUIVOS DO PROJETO", RED))

    for path in files:
        print("  " + str(path.relative_to(PROJECT)))


def analyze_project():
    files = project_files()

    if not files:
        print("Selecione um projeto com /project.")
        return

    chunks = []
    total = 0

    for path in files:
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        relative = path.relative_to(PROJECT)
        block = f"\n\n### {relative}\n{content[:12000]}"

        if total + len(block) > MAX_CONTEXT:
            break

        chunks.append(block)
        total += len(block)

    prompt = f"""
Analise este projeto de software.

Diretório: {PROJECT}

{''.join(chunks)}

Entregue:
1. Arquitetura.
2. Tecnologias.
3. Problemas encontrados.
4. Possíveis erros.
5. Melhorias.
6. Plano de desenvolvimento.

Não invente arquivos ou conteúdo que não foi fornecido.
"""

    print(paint("Analisando projeto...", YELLOW))
    print(api_request(prompt))


# ============================================================
# EDIÇÃO E BACKUP
# ============================================================

def extract_code(answer):
    answer = answer.strip()

    if answer.startswith("```") and answer.endswith("```"):
        lines = answer.splitlines()
        return "\n".join(lines[1:-1])

    return answer


def edit_file(relative, instruction):
    global LAST_EDIT

    try:
        old = read_file(relative)
    except (OSError, ValueError) as exc:
        print(paint(str(exc), RED))
        return

    prompt = f"""
Modifique o arquivo abaixo.

CAMINHO: {relative}

CONTEÚDO ATUAL:
{old}

INSTRUÇÃO:
{instruction}

Retorne somente o conteúdo COMPLETO do arquivo.
Não omita partes necessárias.
Não use reticências.
"""

    print(paint("Gerando código...", YELLOW))
    answer = api_request(prompt)

    if answer.startswith(("ERRO", "FALHA", "API KEY")):
        print(paint(answer, RED))
        return

    new_content = extract_code(answer)

    if not new_content.strip():
        print(paint("Resposta vazia. Alteração cancelada.", RED))
        return

    LAST_EDIT = {
        "path": relative,
        "old": old,
        "new": new_content,
        "created": False
    }

    print(paint("\nPRÉVIA DO NOVO ARQUIVO", RED))
    print("=" * 60)
    print(new_content)
    print("=" * 60)

    if input("Salvar? (s/N): ").strip().lower() == "s":
        save_edit()


def create_file(relative, instruction):
    global LAST_EDIT

    try:
        target = safe_path(relative)
    except ValueError as exc:
        print(paint(str(exc), RED))
        return

    if target.exists():
        print("Arquivo já existe. Use /edit.")
        return

    answer = api_request(
        f"Crie o arquivo {relative} para este projeto.\n"
        f"Instrução: {instruction}\n"
        "Retorne somente o conteúdo integral."
    )

    if answer.startswith(("ERRO", "FALHA", "API KEY")):
        print(paint(answer, RED))
        return

    LAST_EDIT = {
        "path": relative,
        "old": "",
        "new": extract_code(answer),
        "created": True
    }

    print(LAST_EDIT["new"])

    if input("Criar arquivo? (s/N): ").strip().lower() == "s":
        save_edit()


def save_edit():
    global LAST_EDIT

    if not LAST_EDIT:
        print("Nenhuma alteração pendente.")
        return

    target = safe_path(LAST_EDIT["path"])
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup = BACKUPS / f"{stamp}_{target.name}.bak"
        shutil.copy2(target, backup)

    temp = target.with_name(target.name + ".bloodtmp")

    try:
        temp.write_text(LAST_EDIT["new"], encoding="utf-8")
        temp.replace(target)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        print(paint(f"Erro ao salvar: {exc}", RED))
        return

    LAST_EDIT = None
    print(paint(f"Salvo: {target}", GREEN))


# ============================================================
# ATUALIZADOR
# ============================================================

def version_tuple(value):
    try:
        return tuple(int(part) for part in value.split("."))
    except (ValueError, AttributeError):
        return (0,)


def check_update():
    if not UPDATE_MANIFEST_URL:
        print(paint(
            "Atualizador não configurado. Defina BLOOD_UPDATE_MANIFEST.",
            YELLOW
        ))
        return None

    try:
        response = session.get(
            UPDATE_MANIFEST_URL,
            timeout=20
        )
        response.raise_for_status()

        manifest = response.json()

        required = {"version", "url", "sha256"}

        if not required.issubset(manifest):
            print(paint("Manifesto inválido.", RED))
            return None

        latest = str(manifest["version"])

        if version_tuple(latest) <= version_tuple(VERSION):
            print(paint("BLOOD CODEX já está atualizado.", GREEN))
            return None

        print(paint(f"Nova versão disponível: {latest}", GREEN))
        return manifest

    except (requests.RequestException, ValueError, KeyError) as exc:
        print(paint(f"Falha ao verificar atualização: {exc}", RED))
        return None


def update_app():
    manifest = check_update()

    if not manifest:
        return

    if input("Instalar atualização? (s/N): ").strip().lower() != "s":
        return

    try:
        response = session.get(
            manifest["url"],
            timeout=60
        )
        response.raise_for_status()

        content = response.content
        digest = hashlib.sha256(content).hexdigest()

        expected = str(manifest["sha256"]).lower().strip()

        if digest != expected:
            print(paint(
                "ATUALIZAÇÃO REJEITADA: SHA-256 não corresponde.",
                RED
            ))
            return

        new_file = UPDATES / "main.new.py"
        new_file.write_bytes(content)

        # Backup da versão instalada.
        current = Path(__file__).resolve()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = BACKUPS / f"main_{stamp}.py"
        shutil.copy2(current, backup)

        # Valida sintaxe antes de substituir.
        compile(content.decode("utf-8"), str(new_file), "exec")

        updater = UPDATES / "apply_update.py"

        updater.write_text(
            """
import os
import sys
import time
import shutil
from pathlib import Path

source = Path(sys.argv[1])
target = Path(sys.argv[2])
temp = target.with_suffix(".update.tmp")

for _ in range(30):
    try:
        shutil.copy2(source, temp)
        os.replace(temp, target)
        os.startfile(target)
        break
    except OSError:
        time.sleep(1)
else:
    print("Não foi possível aplicar a atualização.")
    input("ENTER...")
""".strip(),
            encoding="utf-8"
        )

        subprocess.Popen([
            sys.executable,
            str(updater),
            str(new_file),
            str(current)
        ], cwd=str(ROOT))

        print(paint("Atualização preparada. Reiniciando...", GREEN))
        raise SystemExit(0)

    except (
        requests.RequestException,
        OSError,
        UnicodeDecodeError,
        SyntaxError,
        KeyError
    ) as exc:
        print(paint(f"Falha na atualização: {exc}", RED))


# ============================================================
# CONFIGURAÇÕES
# ============================================================

def configure_key():
    global API_KEY

    value = getpass("Nova API KEY: ").strip()

    if not value:
        print("Chave vazia.")
        return

    API_KEY = value
    print(paint("Chave configurada nesta sessão.", GREEN))
    print("Para persistir, use QRONOS_API_KEY no ambiente do Windows.")


def configure_endpoint():
    global API_URL

    value = input("Endpoint HTTPS: ").strip()

    if not value.startswith("https://"):
        print("Endpoint HTTPS obrigatório.")
        return

    API_URL = value
    save_state()
    print(paint("Endpoint atualizado.", GREEN))


def change_profile(name):
    global PROFILE

    name = name.upper()

    if name not in PROFILES:
        print("Perfil não encontrado.")
        return

    PROFILE = name
    save_state()
    print(paint(f"Perfil ativo: {PROFILE}", GREEN))


def show_profiles():
    for name, description in PROFILES.items():
        print(paint(name, RED) + " — " + description)


# ============================================================
# COMANDOS
# ============================================================

HELP = """
/help                  Ajuda
/project               Selecionar projeto
/files                 Listar arquivos
/read ARQUIVO          Ler arquivo
/analyze               Analisar projeto
/edit ARQUIVO | TAREFA Editar arquivo
/new ARQUIVO | TAREFA  Criar arquivo
/save                  Salvar alteração pendente
/discard               Descartar alteração
/profiles              Listar perfis
/profile NOME          Alterar perfil
/key                   Configurar API KEY
/endpoint              Configurar endpoint
/update                Procurar e instalar atualização
/version               Mostrar versão
/tokens                Mostrar uso informado pela API
/compact               Compactar histórico
/context               Mostrar contexto
/clear                 Limpar terminal
/fullscreen            Maximizar terminal
/windowed              Modo janela
/exit                  Encerrar
"""


def show_context():
    print("Versão:", VERSION)
    print("Modelo:", MODEL)
    print("Perfil:", PROFILE)
    print("Histórico:", len(history))
    print("Projeto:", PROJECT or "Nenhum")
    print("Endpoint:", API_URL)


def show_tokens():
    print(json.dumps(LAST_USAGE, indent=2, ensure_ascii=False)
          if LAST_USAGE else "Uso de tokens não informado pela API.")


def handle_command(raw):
    global LAST_EDIT

    command, _, argument = raw.partition(" ")
    command = command.lower()
    argument = argument.strip()

    if command == "/exit":
        save_state()
        print(paint("BLOOD CODEX encerrado.", RED))
        return False

    elif command == "/help":
        print(paint(HELP, WHITE))

    elif command == "/project":
        choose_project()

    elif command == "/files":
        show_files()

    elif command == "/read":
        try:
            print(read_file(argument))
        except (OSError, ValueError) as exc:
            print(paint(str(exc), RED))

    elif command == "/analyze":
        analyze_project()

    elif command in ("/edit", "/new"):
        filename, separator, instruction = argument.partition("|")

        if not separator:
            print("Use: /edit arquivo.py | instrução")
        elif command == "/edit":
            edit_file(filename.strip(), instruction.strip())
        else:
            create_file(filename.strip(), instruction.strip())

    elif command == "/save":
        save_edit()

    elif command == "/discard":
        LAST_EDIT = None
        print("Alteração descartada.")

    elif command == "/profiles":
        show_profiles()

    elif command == "/profile":
        change_profile(argument)

    elif command == "/key":
        configure_key()

    elif command == "/endpoint":
        configure_endpoint()

    elif command == "/update":
        update_app()

    elif command == "/version":
        print(f"{APP} {VERSION}")

    elif command == "/tokens":
        show_tokens()

    elif command == "/compact":
        compact()

    elif command == "/context":
        show_context()

    elif command == "/clear":
        banner()

    elif command == "/fullscreen":
        if os.name == "nt":
            os.system(
                'powershell -NoProfile -Command '
                '"$w=Add-Type -MemberDefinition '
                '\'[DllImport(\\"user32.dll\\")] public static extern '
                'bool ShowWindow(IntPtr hWnd,int nCmdShow);\' '
                '-Name Win -Namespace Native -PassThru; '
                '$w::ShowWindow((Get-Process -Id $PID).MainWindowHandle,3)"'
            )
        else:
            print("Maximize a janela manualmente.")

    elif command == "/windowed":
        print("Redimensione a janela do terminal manualmente.")

    else:
        print(paint("Comando desconhecido. Use /help.", YELLOW))

    return True


# ============================================================
# INICIALIZAÇÃO
# ============================================================

def main():
    global PROJECT

    saved = config.get("project")

    if saved and Path(saved).is_dir():
        PROJECT = Path(saved).resolve()

    banner()

    print("Perfil:", paint(PROFILE, RED))
    print("Modelo:", MODEL)
    print("Projeto:", PROJECT or "Não selecionado")
    print()

    if not API_KEY:
        print(paint("API KEY ausente. Use /key.", YELLOW))

    print(paint("Digite /help para ver os comandos.", GRAY))
    print()

    while True:
        try:
            raw = input(
                paint("BLOOD", RED) + " " +
                paint(">", DARK_RED) + " "
            ).strip()

            if not raw:
                continue

            if raw.startswith("/"):
                if not handle_command(raw):
                    break
                continue

            print()
            print(paint("BLOOD CODEX está pensando...", DARK_RED))
            print()

            answer = api_request(raw)

            print(paint("BLOOD CODEX", RED))
            print(answer)
            print()

        except KeyboardInterrupt:
            print("\nUse /exit para encerrar.")

        except EOFError:
            break

        except Exception as exc:
            print(paint(f"ERRO INTERNO: {exc}", RED))


if __name__ == "__main__":
    main()
