import sys
import os
import io
import json
import shutil

# Garante UTF-8 no Windows para evitar erros de encoding
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich import box
from config import GEMINI_API_KEY
from rag.indexer import build_all_indexes
from agents.customer_agent import CustomerAgent
from agents.comparison_agent import ComparisonAgent
from memory.conversation import list_sessions, format_session_preview

console = Console(force_terminal=True, highlight=False)

_BANNER_ART = [
    " ____  _           _    ___    _",
    "|  _ \\(_)_   ____ | |  |_ _| / \\",
    "| |_) | \\ \\ / / _`| |   | | / _ \\",
    "|  _ <| |\\ V / (_|| |   | |/ ___ \\",
    "|_| \\_\\_| \\_/ \\__,|_|  |_|/_/   \\_\\",
]


def check_api_key():
    if not GEMINI_API_KEY:
        console.print(
            Panel(
                "[red bold]GEMINI_API_KEY nao encontrada![/red bold]\n\n"
                "1. Crie um arquivo [cyan].env[/cyan] na raiz do projeto\n"
                "2. Adicione: [cyan]GEMINI_API_KEY=sua_chave_aqui[/cyan]\n"
                "3. Obtenha sua chave gratuita em: aistudio.google.com/apikey",
                title="[red]Configuracao necessaria[/red]",
                border_style="red",
            )
        )
        sys.exit(1)


def show_banner():
    console.print()
    for line in _BANNER_ART:
        console.print(line, style="bold blue")
    console.print("[dim]Assistente Inteligente de Comparacao de Veiculos[/dim]")
    console.print()


def menu_principal() -> str:
    console.print(Panel(
        "[bold]Escolha o modo de uso:[/bold]\n\n"
        "[cyan]1[/cyan] -> Assistente Cliente  [dim](respostas simples, foco no perfil)[/dim]\n"
        "[cyan]2[/cyan] -> Especialista Tecnico [dim](comparacoes detalhadas com tabelas)[/dim]\n"
        "[cyan]3[/cyan] -> Retomar conversa     [dim](continuar sessao anterior)[/dim]\n"
        "[cyan]4[/cyan] -> Reindexar dados       [dim](atualizar base de carros)[/dim]\n"
        "[cyan]5[/cyan] -> Importar arquivo JSON [dim](adicionar dados de carros ao store)[/dim]\n"
        "[cyan]0[/cyan] -> Sair",
        title="[bold blue]Ford AI[/bold blue]",
        border_style="blue",
        box=box.ROUNDED,
    ))
    return Prompt.ask("\n[bold]Opcao[/bold]", choices=["0", "1", "2", "3", "4", "5"])


def menu_retomar() -> str | None:
    sessions = list_sessions()
    if not sessions:
        console.print("[yellow]Nenhuma conversa salva encontrada.[/yellow]")
        return None

    console.print("\n[bold]Conversas salvas:[/bold]\n")
    for i, s in enumerate(sessions[:10], 1):
        console.print(f"  [cyan]{i}[/cyan]. {format_session_preview(s)}")

    console.print("\n  [dim]0. Voltar[/dim]")
    choices = ["0"] + [str(i) for i in range(1, len(sessions[:10]) + 1)]
    escolha = Prompt.ask("\n[bold]Escolha[/bold]", choices=choices)

    if escolha == "0":
        return None
    return sessions[int(escolha) - 1]["session_id"]


def run_agent(agent_class, session_id: str | None = None):
    tipo = "Cliente" if agent_class == CustomerAgent else "Especialista Tecnico"

    try:
        agent = agent_class(session_id=session_id)
    except ValueError as e:
        console.print(f"[red]Erro ao carregar sessao: {e}[/red]")
        return

    is_new = session_id is None
    action = "Nova conversa" if is_new else "Retomando conversa"
    console.print(Panel(
        f"[bold]{action}[/bold] -- Modo [cyan]{tipo}[/cyan]\n"
        f"[dim]Sessao ID: {agent.session_id}[/dim]\n\n"
        f"[dim]Digite [bold]sair[/bold] para voltar ao menu principal[/dim]\n"
        f"[dim]Digite [bold]limpar[/bold] para limpar a tela[/dim]",
        border_style="cyan",
        box=box.ROUNDED,
    ))

    if is_new and agent_class == CustomerAgent:
        console.print(
            "\n[dim italic]Dica: Conte sobre voce -- para que vai usar o carro, "
            "quantas pessoas viajam juntos, orcamento... Assim posso te ajudar melhor![/dim italic]\n"
        )
    elif is_new and agent_class == ComparisonAgent:
        console.print(
            "\n[dim italic]Dica: Voce pode pedir comparacoes como 'Compare Ranger vs Hilux', "
            "'Qual o melhor SUV eletrico?', 'Ford Territory vs Hyundai Creta' e muito mais.[/dim italic]\n"
        )

    while True:
        try:
            user_input = Prompt.ask("\n[bold cyan]Voce[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Voltando ao menu...[/dim]")
            break

        cmd = user_input.strip().lower()
        if cmd in ("sair", "exit", "voltar", "quit"):
            console.print("[dim]Voltando ao menu principal...[/dim]")
            break
        if cmd == "limpar":
            console.clear()
            continue
        if not user_input.strip():
            continue

        console.print("\n[bold blue]Ford AI:[/bold blue]")

        try:
            agent.chat_turn(user_input)
        except Exception as e:
            console.print(f"\n[red]Erro ao processar mensagem: {e}[/red]")
            console.print("[dim]Tente novamente ou reinicie o programa.[/dim]")


def run_reindex():
    console.print(
        Panel(
            "[yellow]Isso ira reindexar todos os dados de carros no banco vetorial.[/yellow]\n"
            "Use isso quando adicionar novos carros ao dataset.",
            title="Reindexar Dados",
            border_style="yellow",
        )
    )
    if Confirm.ask("Confirmar reindexacao?"):
        console.print("\n[cyan]Iniciando indexacao...[/cyan]\n")
        total = build_all_indexes(force=True)
        console.print(f"\n[green bold]OK! Reindexacao concluida: {total} modelos processados.[/green bold]")
    else:
        console.print("[dim]Operacao cancelada.[/dim]")


def run_import():
    from config import DATA_DIR, _load_car_types

    current_types = _load_car_types()

    console.print(Panel(
        "[bold]Importar arquivo JSON de carros[/bold]\n\n"
        "Cole o caminho completo do arquivo JSON que deseja importar.\n"
        "[dim]Exemplo: C:\\Users\\voce\\Downloads\\novos_carros.json[/dim]\n\n"
        "O arquivo deve conter uma lista de carros no formato padrao.\n"
        f"[dim]Pasta de destino: {DATA_DIR}[/dim]\n"
        f"[dim]Colecoes ativas no store: {', '.join(current_types)}[/dim]",
        title="Importar Dados",
        border_style="yellow",
    ))

    src_path = Prompt.ask("\n[bold]Caminho do arquivo[/bold]").strip().strip('"').strip("'")

    if not os.path.isfile(src_path):
        console.print(f"[red]Arquivo nao encontrado: {src_path}[/red]")
        return

    try:
        with open(src_path, "r", encoding="utf-8") as f:
            dados = json.load(f)
        if not isinstance(dados, list) or len(dados) == 0:
            console.print("[red]O arquivo deve conter uma lista JSON com pelo menos um carro.[/red]")
            return
        campos_obrigatorios = {"marca", "modelo", "tipo", "ano", "preco_base"}
        faltando = campos_obrigatorios - dados[0].keys()
        if faltando:
            console.print(f"[red]Campos obrigatorios ausentes no primeiro item: {faltando}[/red]")
            return
    except json.JSONDecodeError as e:
        console.print(f"[red]JSON invalido: {e}[/red]")
        return

    console.print(f"\n[green]Arquivo valido: {len(dados)} carros encontrados.[/green]")

    console.print(
        "\n[bold]Nome da colecao no store[/bold] [dim](ex: suv, sedan, pickup, eletrico, vans...)[/dim]"
    )
    console.print(f"[dim]Existentes: {', '.join(current_types)}[/dim]")
    car_type = Prompt.ask("[bold]Tipo[/bold]").strip().lower().replace(" ", "_")
    if not car_type:
        console.print("[red]Nome invalido.[/red]")
        return

    dest_path = os.path.join(DATA_DIR, f"{car_type}.json")

    if os.path.exists(dest_path):
        if not Confirm.ask(f"[yellow]Ja existe '{car_type}.json' em data/. Substituir?[/yellow]"):
            console.print("[dim]Importacao cancelada.[/dim]")
            return

    shutil.copy2(src_path, dest_path)
    console.print(f"\n[green bold]Arquivo copiado para {dest_path}[/green bold]")

    if car_type not in current_types:
        console.print(
            f"[cyan]Novo tipo '[bold]{car_type}[/bold]' sera incluido automaticamente nas buscas dos agentes.[/cyan]"
        )

    if Confirm.ask("Reindexar agora para ativar os novos dados?"):
        from rag.indexer import index_car_type
        console.print(f"\n[cyan]Indexando {car_type.upper()}...[/cyan]")
        count = index_car_type(car_type, force=True)
        console.print(f"[green bold]OK! {count} modelos indexados.[/green bold]")
    else:
        console.print("[dim]Use a opcao 4 para reindexar depois.[/dim]")


def ensure_indexes():
    from config import CAR_TYPES
    from rag.store import collection_exists_and_populated

    precisa_indexar = any(not collection_exists_and_populated(t) for t in CAR_TYPES)
    if precisa_indexar:
        console.print(
            Panel(
                "[cyan]Primeira execucao detectada.[/cyan]\n"
                "Construindo base de conhecimento de veiculos...\n"
                "[dim](isso pode levar 1-2 minutos na primeira vez)[/dim]",
                border_style="cyan",
            )
        )
        console.print()
        build_all_indexes(force=False)
        console.print()
        console.print("[green bold]OK! Base de conhecimento pronta![/green bold]\n")


def main():
    show_banner()
    check_api_key()
    ensure_indexes()

    while True:
        opcao = menu_principal()

        if opcao == "0":
            console.print("\n[bold blue]Ate logo![/bold blue]\n")
            break

        elif opcao == "1":
            run_agent(CustomerAgent)

        elif opcao == "2":
            run_agent(ComparisonAgent)

        elif opcao == "3":
            session_id = menu_retomar()
            if session_id:
                from memory.conversation import load_session
                session = load_session(session_id)
                agent_type = session.get("agent_type", "cliente")
                agent_class = CustomerAgent if agent_type == "cliente" else ComparisonAgent
                run_agent(agent_class, session_id=session_id)

        elif opcao == "4":
            run_reindex()

        elif opcao == "5":
            run_import()

        console.print()


if __name__ == "__main__":
    main()
