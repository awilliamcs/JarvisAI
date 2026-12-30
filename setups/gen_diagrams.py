#!/usr/bin/env python3
"""Generates the diagrams of the documentation as PNG, in English and in Portuguese.

    python setups/gen_diagrams.py                 # all diagrams, both languages, into documents/assets/
    python setups/gen_diagrams.py --only sdlc-card-flow --lang pt-BR
    python setups/gen_diagrams.py --out <dir>

The images are versioned; run this again after changing a flow and commit the result. It needs matplotlib
(`pip install matplotlib`), which nothing else in Jarvis depends on - so it is not part of the tests.
File names: `<name>.png` (English) and `<name>.pt-BR.png`.
"""
import argparse
import os
import sys
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

LANGUAGES = ("en", "pt-BR")
LANG = "en"

BLUE, GREEN, AMBER, PURPLE = "#2563eb", "#16a34a", "#d97706", "#7c3aed"
RED, SLATE, TEAL = "#dc2626", "#475569", "#0d9488"
INK, MUTED, EDGE = "#0f172a", "#475569", "#cbd5e1"


def T(en, pt):
    """The text in the language being generated."""
    return pt if LANG == "pt-BR" else en


def wrap(text, width, size, factor=0.76):
    """Breaks the text to fit `width` units (1 unit = 1/100 inch) at the font size."""
    chars = max(8, int(width / (size * factor)))
    return "\n".join(textwrap.wrap(text, chars))


class Canvas:
    """A drawing area measured in units of 1/100 inch, with y growing downwards."""

    def __init__(self, width, height, title, subtitle=None):
        self.fig = plt.figure(figsize=(width / 100, height / 100), dpi=200)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, width)
        self.ax.set_ylim(height, 0)
        self.ax.axis("off")
        self.fig.patch.set_facecolor("white")
        self.text(30, 32, title, size=15, weight="bold")
        if subtitle:
            self.text(30, 56, subtitle, size=9.5, color=MUTED)

    def text(self, x, y, value, size=9, color=INK, weight="normal", ha="left", va="center", box=False):
        bbox = dict(boxstyle="round,pad=0.25", fc="white", ec="none") if box else None
        self.ax.text(x, y, value, fontsize=size, color=color, fontweight=weight, ha=ha, va=va,
                     bbox=bbox, linespacing=1.3, zorder=5 if box else 4)

    def zone(self, x, y, w, h, label, color=SLATE):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=10",
                                         fc="#f8fafc", ec=color, lw=1, linestyle=(0, (4, 3)), zorder=1))
        self.text(x + 14, y + 16, label, size=9, color=color, weight="bold")

    def card(self, x, y, w, h, title, sub=None, color=BLUE, title_size=10.5, sub_size=8.5):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=8",
                                         fc="white", ec=EDGE, lw=1, zorder=2))
        self.ax.add_patch(Rectangle((x + 1, y + 7), 5, h - 14, fc=color, ec="none", zorder=3))
        if sub:
            self.text(x + 16, y + 19, title, size=title_size, weight="bold")
            self.text(x + 16, y + 34, wrap(sub, w - 28, sub_size), size=sub_size, color=MUTED, va="top")
        else:
            self.text(x + 16, y + h / 2, title, size=title_size, weight="bold")

    def arrow(self, x1, y1, x2, y2, label=None, color=SLATE, dashed=False, both=False, rad=0.0,
              at=0.5, dy=-10, dx=0, scale=11):
        self.ax.add_patch(FancyArrowPatch(
            (x1, y1), (x2, y2), arrowstyle="<|-|>" if both else "-|>", mutation_scale=scale, lw=1.3,
            color=color, linestyle=(0, (4, 3)) if dashed else "-", connectionstyle="arc3,rad=%s" % rad,
            shrinkA=0, shrinkB=0, zorder=3))
        if label:
            self.text(x1 + (x2 - x1) * at + dx, y1 + (y2 - y1) * at + dy, label, size=8.5, color=INK,
                      ha="center", box=True)

    def route(self, points, label=None, color=SLATE, dashed=False, segment=0, dy=-10):
        """An arrow made of straight segments; the head is at the last point."""
        style = (0, (4, 3)) if dashed else "-"
        for (x1, y1), (x2, y2) in zip(points[:-2], points[1:-1]):
            self.ax.plot([x1, x2], [y1, y2], color=color, lw=1.3, linestyle=style, zorder=3,
                         solid_capstyle="round")
        (x1, y1), (x2, y2) = points[-2], points[-1]
        self.arrow(x1, y1, x2, y2, color=color, dashed=dashed)
        if label:
            (x1, y1), (x2, y2) = points[segment], points[segment + 1]
            self.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, size=8.5, ha="center", box=True)

    def save(self, path):
        # Opaque white background with a thin frame: the page behind the image may be dark (GitHub's dark theme,
        # the editor's preview), and nothing in Markdown can change that.
        self.fig.patch.set_edgecolor(EDGE)
        self.fig.patch.set_linewidth(3)
        self.fig.savefig(path, dpi=200, facecolor="white", edgecolor=EDGE, transparent=False)
        plt.close(self.fig)


# --- jarvis-sdlc ---------------------------------------------------------------------------------------------------

def sdlc_card_flow():
    c = Canvas(1100, 900, T("jarvis-sdlc: a card from planning to pull request",
                            "jarvis-sdlc: um card do planejamento ao pull request"),
               T("People plan and approve in the Slack thread; the runner does the rest and stops at the pull request.",
                 "As pessoas planejam e aprovam na thread do Slack; o runner faz o resto e para no pull request."))
    people, runner, jira, github = 150, 480, 780, 990
    heads = (
        (people, 200, T("People", "Pessoas"), T("Slack thread of the card", "thread do card no Slack"), BLUE),
        (runner, 230, "Runner", T("GitHub Actions · sdlc_run.py", "GitHub Actions · sdlc_run.py"), GREEN),
        (jira, 170, "Card", T("Jira or GitHub issue", "Jira ou issue do GitHub"), AMBER),
        (github, 170, "GitHub", T("code repository", "repositório de código"), PURPLE),
    )
    for x, w, title, sub, color in heads:
        c.card(x - w / 2, 78, w, 56, title, sub, color)
        c.ax.plot([x, x], [134, 836], color=EDGE, lw=1, linestyle=(0, (3, 3)), zorder=1)

    def note(y, h, value):
        c.ax.add_patch(FancyBboxPatch((runner - 150, y), 300, h, boxstyle="round,pad=0,rounding_size=6",
                                      fc="#f0fdf4", ec=GREEN, lw=1, zorder=4))
        c.text(runner, y + h / 2, value, size=8.5, ha="center")

    c.arrow(people, 172, runner, 172, "@jarvis plan ABC-123")
    c.arrow(runner, 207, jira, 207, T("reads the card", "lê o card"))
    note(225, 34, "plan:  constitution → specify → plan")
    c.arrow(runner, 295, people, 295, T("questions, several at once (NEEDS_INPUT)",
                                        "perguntas, várias de uma vez (NEEDS_INPUT)"), dashed=True)
    c.arrow(people, 330, runner, 330, T("@jarvis <answer>", "@jarvis <resposta>"))
    c.arrow(runner, 365, people, 365, T("planning ready (AWAITING_APPROVAL)",
                                        "planejamento pronto (AWAITING_APPROVAL)"), dashed=True)
    c.arrow(people, 400, runner, 400, T("@jarvis ok (named approver)", "@jarvis ok (aprovador nomeado)"))
    c.arrow(runner, 435, jira, 435, T("approved → in progress", "aprovado → em andamento"))
    note(455, 48, T("run:  tasks → execute → validation\n→ tests → push → delivery",
                    "run:  tasks → execute → validation\n→ testes → push → entrega"))
    c.arrow(runner, 540, github, 540, T("opens the pull request + autonomous decisions",
                                        "abre o pull request + decisões autônomas"), at=0.3)
    c.arrow(runner, 575, jira, 575, T("in review", "em revisão"))
    note(595, 48, T("review:  agent review → fix → tests → push\n(rounds)",
                    "review:  revisão por agentes → correção → testes → push\n(rodadas)"))
    c.arrow(runner, 680, people, 680, T("pull request ready for review (DONE)",
                                        "pull request pronto para revisão (DONE)"), dashed=True)
    c.arrow(people, 715, github, 715, T("a person reviews and merges", "uma pessoa revisa e faz o merge"), at=0.2)
    c.arrow(github, 750, runner, 750, T("after the merge: close", "depois do merge: close"), dashed=True, at=0.22)
    c.arrow(runner, 785, jira, 785, T("done", "concluído"))
    c.arrow(runner, 820, people, 820, T("card closed", "card fechado"), dashed=True)
    c.text(30, 856, T("After the OK the development decides by itself and lists its decisions on the pull request and on the card.",
                      "Depois do OK o desenvolvimento decide sozinho e lista as decisões no pull request e no card."),
           size=9, color=MUTED)
    c.text(30, 880, T("Every run posts a start and an end message in the thread. The flow never merges.",
                      "Toda execução publica uma mensagem de início e de fim na thread. O fluxo nunca faz merge."),
           size=9, color=MUTED)
    return c


def sdlc_integrations():
    c = Canvas(1100, 620, T("jarvis-sdlc: what talks to what", "jarvis-sdlc: o que conversa com o quê"),
               T("One set of these per company: its own Slack app, cards (Jira or GitHub Issues), repositories and credentials.",
                 "Um conjunto destes por empresa: o seu app do Slack, cards (Jira ou GitHub Issues), repositórios e credenciais."))
    c.card(40, 100, 180, 70, "Slack", T("thread of the card (people)", "thread do card (pessoas)"), BLUE)
    c.card(430, 100, 210, 70, T("Slack bridge", "Ponte do Slack"), "setups/slack/bridge.py", TEAL)
    c.zone(790, 88, 280, 357, "GitHub Actions · workflow jarvis-sdlc", GREEN)
    c.card(808, 118, 244, 56, "sdlc_ci.py", T("entry of the job", "entrada do job"), GREEN)
    c.card(808, 186, 244, 72, "sdlc_run.py",
           T("orchestrator: stages, questions, approval, review", "orquestrador: etapas, perguntas, aprovação, revisão"),
           GREEN)
    c.card(808, 270, 244, 72, T("LLM providers", "Provedores de LLM"),
           T("Claude Code · Codex · Copilot · Antigravity; one session per stage",
             "Claude Code · Codex · Copilot · Antigravity; uma sessão por etapa"), PURPLE)
    c.card(808, 354, 244, 72, T("Deterministic gates", "Gates determinísticos"),
           T("the same Python gates of jarvis-dev, between stages",
             "os mesmos gates em Python do jarvis-dev, entre as etapas"), SLATE)
    c.card(40, 268, 180, 64, "Jira · GitHub Issues", T("the card and its status", "o card e o seu status"), AMBER)
    c.card(40, 386, 240, 70, T("Artifacts repository", "Repositório de artefatos"),
           T("state and diary of each card, lessons, decisions", "estado e diário de cada card, lições, decisões"), SLATE)
    c.card(430, 330, 210, 62, T("ai-memory server", "Servidor ai-memory"),
           T("optional · one per company", "opcional · um por empresa"), TEAL)
    c.card(470, 520, 290, 72, T("Code repository", "Repositório de código"),
           T("branch, commits and pull request; the flow never merges",
             "branch, commits e pull request; o fluxo nunca faz merge"), PURPLE)
    c.card(850, 520, 220, 72, T("Central dashboard", "Painel central"),
           T("optional · sdlc_dashboard.py", "opcional · sdlc_dashboard.py"), TEAL)

    c.arrow(220, 135, 430, 135, T("@jarvis plan · <answer> · ok", "@jarvis plan · <resposta> · ok"))
    c.arrow(640, 135, 790, 135, "repository_dispatch")
    c.route([(790, 215), (130, 215), (130, 170)],
            T("start · question · end of every run", "início · pergunta · fim de toda execução"), dashed=True)
    c.arrow(790, 300, 220, 300, T("reads the card, comments, moves the status",
                                  "lê o card, comenta, move o status"), both=True)
    c.arrow(790, 420, 280, 420, T("pulls at the start, pushes at the end", "baixa no início, envia no fim"),
            both=True)
    c.arrow(790, 361, 640, 361, T("query · publish", "consulta · publica"), dashed=True, both=True)
    c.route([(830, 445), (830, 485), (615, 485), (615, 520)], "git push · pull request", segment=1)
    c.arrow(960, 445, 960, 520, T("snapshots", "retratos"), dashed=True, dy=-2)
    return c


def sdlc_card_states():
    c = Canvas(1100, 494, T("jarvis-sdlc: the states of a card", "jarvis-sdlc: os estados de um card"),
               T("Each command ends in one status and one exit code; the state lives in files, so any job resumes it.",
                 "Cada comando termina num status e num código de saída; o estado fica em arquivos e qualquer job retoma."))
    names = (
        (T("Planning", "Planejamento"), T("plan: constitution, specify, plan", "plan: constitution, specify, plan"), BLUE),
        (T("Awaiting approval", "Aguardando OK"),
         T("AWAITING_APPROVAL · exit 11 · until @jarvis ok", "AWAITING_APPROVAL · código 11 · até o @jarvis ok"), AMBER),
        (T("Running", "Executando"), T("run: tasks … pull request", "run: tasks … pull request"), GREEN),
        (T("Reviewing", "Revisando"), T("review: agent review, fix, push", "review: revisão, correção, push"), PURPLE),
        (T("Done", "Concluído"), T("DONE · exit 0 · pull request open (a draft if left open)",
                                   "DONE · código 0 · PR aberto (rascunho se algo ficou aberto)"), TEAL),
        (T("Closed", "Fechado"), T("close, after the merge: card done or issue closed",
                                    "close, depois do merge: card concluído ou issue fechada"), SLATE),
    )
    for i, (title, sub, color) in enumerate(names):
        x = 40 + i * 176
        c.card(x, 200, 158, 86, title, sub, color, title_size=9.5, sub_size=8)
        if i:
            c.arrow(x - 18, 243, x, 243, scale=8)
    c.card(130, 76, 900, 72, T("Needs input", "Precisa de resposta"),
           T("NEEDS_INPUT · exit 10 · the planning's questions, several at once; after the OK only a refused push or a "
             "missing required CI - the development decides the rest (run_decisions: ask stops at each decision)",
             "NEEDS_INPUT · código 10 · as perguntas do planejamento, várias de uma vez; depois do OK só um push recusado "
             "ou o CI exigido ausente - o resto o desenvolvimento decide (run_decisions: ask para em cada decisão)"), AMBER)
    for x in (160, 467, 643):
        c.arrow(x, 200, x, 148, both=True, color=AMBER)
    c.card(350, 340, 350, 92, T("Usage limit", "Limite de uso"),
           T("FAILED with limit=true · exit 12 · every subscription and API key at its limit; retried on schedule",
             "FAILED com limit=true · código 12 · toda assinatura e chave de API no limite; retomado por agendamento"), AMBER)
    for x in (467, 643):
        c.arrow(x, 286, x, 340, both=True, color=AMBER)
    c.card(740, 340, 320, 92, T("Failed", "Falhou"),
           T("FAILED · exit 1 · any stage: it failed after its attempts, or a gate stayed red",
             "FAILED · código 1 · qualquer etapa: falhou depois das tentativas, ou um gate ficou vermelho"), RED)
    c.arrow(700, 286, 800, 340, color=RED)
    c.text(30, 466, T("Exit code 2: missing or invalid configuration, before any stage runs.",
                      "Código 2: configuração ausente ou inválida, antes de qualquer etapa rodar."),
           size=9, color=MUTED)
    return c


# --- the other skills ----------------------------------------------------------------------------------------------

def overview():
    c = Canvas(1100, 595, T("Jarvis IA: the four skills and what they share",
                            "Jarvis IA: as quatro skills e o que elas compartilham"))
    c.zone(25, 62, 1050, 168, "Skills", BLUE)
    skills = (
        ("jarvis", T("Router: picks the specialist agents for the request, or triages a code change",
                     "Roteador: escolhe os agentes especialistas do pedido, ou faz a triagem de uma alteração de código"),
         BLUE),
        ("jarvis-dev", T("Spec-driven flow of one feature, with one confirmation per stage",
                         "Fluxo orientado a spec de uma feature, com uma confirmação por etapa"), GREEN),
        ("jarvis-docs", T("Documentation of a whole system: As-Is, To-Be, sync, publish",
                          "Documentação de um sistema inteiro: As-Is, To-Be, sync, publish"), PURPLE),
        ("jarvis-sdlc", T("A card (Jira or GitHub issue) from planning to pull request, with nobody at the keyboard",
                          "Um card (Jira ou issue do GitHub) do planejamento ao pull request, sem ninguém no teclado"), TEAL),
    )
    for i, (title, sub, color) in enumerate(skills):
        c.card(40 + i * 260, 92, 240, 122, title, sub, color)
    c.zone(25, 265, 1050, 135, T("What they use", "O que elas usam"), SLATE)
    c.zone(25, 435, 1050, 135, T("Outside the code repository", "Fora do repositório de código"), AMBER)
    rows = (
        (295, SLATE, (
            (T("59 specialist agents", "59 agentes especialistas"),
             T("development · infrastructure · database · business · design · tools",
               "desenvolvimento · infraestrutura · banco de dados · negócio · design · ferramentas")),
            (T("Deterministic gates", "Gates determinísticos"),
             T("Python scripts chained between the stages: state, tasks, tests, commits",
               "scripts Python encadeados entre as etapas: estado, tarefas, testes, commits")),
            (T("Dashboard and statistics", "Painel e estatísticas"),
             T("time, tokens and cost per stage; local, or central for jarvis-sdlc",
               "tempo, tokens e custo por etapa; local, ou central para o jarvis-sdlc")))),
        (465, AMBER, (
            (T("Artifacts directory", "Diretório dos artefatos"),
             T("Constitution, specs, tasks, validation and delivery documents, per company",
               "Constitution, specs, tarefas, validação e documentos de entrega, por empresa")),
            (T("Documentation directory", "Diretório da documentação"),
             T("As-Is and To-Be packages, versioned per run", "pacotes As-Is e To-Be, versionados por execução")),
            (T("Integrations", "Integrações"),
             T("Jira or GitHub Issues · Confluence · Slack · GitHub, with each company's own credentials",
               "Jira ou GitHub Issues · Confluence · Slack · GitHub, com as credenciais de cada empresa")))),
    )
    for y, color, cards in rows:
        for i, (title, sub) in enumerate(cards):
            c.card(40 + i * 345, y, 330, 90, title, sub, color)
    for x in (205, 550, 895):
        c.arrow(x, 230, x, 265)
        c.arrow(x, 400, x, 435)
    return c


def dev_flow():
    c = Canvas(1100, 520, T("jarvis-dev: the stages of a feature", "jarvis-dev: as etapas de uma feature"))
    first = (
        ("Constitution", T("guidelines, business and architecture of the project; optional card (Jira or GitHub issue)",
                           "diretrizes, negócio e arquitetura do projeto; card opcional (Jira ou issue do GitHub)"), SLATE),
        ("Specify", T("spec with EARS requirements and acceptance criteria",
                      "spec com requisitos EARS e critérios de aceite"), BLUE),
        (T("Plan (optional)", "Plan (opcional)"), T("technical design and recorded decisions",
                                                    "desenho técnico e decisões registradas"), BLUE),
        ("Tasks", T("tasks.md, always: atomic tasks, each linked to a requirement",
                    "tasks.md, sempre: tarefas atômicas, cada uma ligada a um requisito"), BLUE),
    )
    for i, (title, sub, color) in enumerate(first):
        x = 40 + i * 260
        c.card(x, 70, 235, 104, title, sub, color)
        if i:
            c.arrow(x - 25, 122, x, 122, scale=9)
    second = (
        ("Execute", T("test first: red → green → refactor per task, gate by run_gate.py, one commit per task",
                      "teste primeiro: red → green → refactor por tarefa, gate pelo run_gate.py, um commit por tarefa"), GREEN),
        ("Verifier", T("independent: evidence-or-zero and discrimination sensor",
                       "independente: evidência-ou-zero e sensor de discriminação"), AMBER),
        ("Validation", T("business validation + code review of the feature; fixes in up to 5 rounds",
                         "validação de negócio + code review da feature; correção em até 5 rodadas"), AMBER),
        (T("Acceptance tests", "Testes de aceitação"),
         T("with a tests file: the project runs, the scenarios are executed, the evidence goes to the card",
           "com arquivo de testes: o projeto sobe, os cenários rodam, a evidência vai para o card"), AMBER),
        ("Push", T("the commits go to the remote after the Validation and the acceptance tests",
                   "os commits vão para o remoto depois da Validation e dos testes de aceitação"), PURPLE),
        (T("Delivery", "Entrega"), T("pull-request.md, decisions.md: you select",
                                     "pull-request.md, decisions.md: você seleciona"), PURPLE),
    )
    for i, (title, sub, color) in enumerate(second):
        x = 40 + i * 173
        c.card(x, 240, 160, 136, title, sub, color, title_size=9, sub_size=8)
        if i:
            c.arrow(x - 13, 308, x, 308, scale=9)
    c.route([(937, 174), (937, 207), (119, 207), (119, 240)])
    c.zone(25, 400, 1050, 96, T("In every stage", "Em toda etapa"), SLATE)
    c.text(40, 446, T("• Chained deterministic gates (Python): a gate calls the previous one, and the stage only ends green.",
                      "• Gates determinísticos encadeados (Python): um gate chama o anterior, e a etapa só termina verde."),
           size=9)
    c.text(40, 466, T("• One confirmation per stage, or automatic advance when the prompt asks for it.",
                      "• Uma confirmação por etapa, ou avanço automático quando o prompt pede."), size=9)
    c.text(40, 486, T("• Artifacts outside the repository; time, tokens and cost on the dashboard.",
                      "• Artefatos fora do repositório; tempo, tokens e custo no painel."), size=9)
    return c


def triage():
    c = Canvas(1100, 450, T("jarvis: the three lanes of a request", "jarvis: as três raias de um pedido"))
    c.card(40, 190, 180, 80, T("Your request", "Seu pedido"), "/jarvis …", SLATE)
    c.card(290, 190, 210, 80, "jarvis", T("router: triage of the request", "roteador: triagem do pedido"), BLUE)
    c.arrow(220, 230, 290, 230)
    lanes = (
        (70, 90, T("Direct", "Direta"),
         T("One or more specialist agents answer. Used when no code of the repository changes.",
           "Um ou mais agentes especialistas respondem. Usada quando nenhum código do repositório muda."), SLATE),
        (185, 104, T("Compact flow · /jarvis quick", "Fluxo compacto · /jarvis quick"),
         T("Small change, up to three files: Specify (inline) → Tasks → Execute → Validation → push, "
           "with one question.",
           "Alteração pequena, até três arquivos: Specify (inline) → Tasks → Execute → Validation → push, "
           "com uma única pergunta."), GREEN),
        (330, 90, T("Full flow · jarvis-dev", "Fluxo completo · jarvis-dev"),
         T("Feature with spec, tasks and independent verification: Constitution → … → Delivery.",
           "Feature com spec, tarefas e verificação independente: Constitution → … → Entrega."), PURPLE),
    )
    for y, h, title, sub, color in lanes:
        c.card(610, y, 450, h, title, sub, color)
        c.arrow(500, 230, 610, y + h / 2, rad=0.0)
    c.arrow(835, 289, 835, 330, T("grows during the run: escalated", "cresce na execução: é escalada"),
            dashed=True, dx=130, dy=0)
    return c


def docs_flow():
    c = Canvas(1100, 500, T("jarvis-docs: modes and stages of a run", "jarvis-docs: modos e etapas de uma execução"))
    c.zone(25, 62, 1050, 138, T("Modes", "Modos"), PURPLE)
    modes = (
        ("as-is", T("what exists today, from the code, with path:line evidence",
                    "o que existe hoje, a partir do código, com evidência caminho:linha")),
        ("to-be", T("the target design and its traceability to the As-Is",
                    "o desenho alvo e a rastreabilidade para o As-Is")),
        ("sync", T("updates only the packages the changed code affects",
                   "atualiza só os pacotes que o código alterado afeta")),
        ("publish", T("publishes the approved documents", "publica os documentos aprovados")),
    )
    for i, (title, sub) in enumerate(modes):
        c.card(40 + i * 260, 92, 240, 92, title, sub, PURPLE)
    c.zone(25, 222, 1050, 178, T("Stages", "Etapas"), BLUE)
    stages = (
        (T("Company", "Empresa"), T("language and credentials", "idioma e credenciais"), SLATE),
        (T("Scope", "Escopo"), T("mode and packages", "modo e pacotes"), BLUE),
        ("Tasks", T("one task per document", "uma task por documento"), BLUE),
        (T("Generation", "Geração"), T("specialist agents per package; PNG diagrams",
                                       "agentes por pacote; diagramas em PNG"), GREEN),
        (T("Verification", "Verificação"), T("gate + independent verifier", "gate + verificador independente"), AMBER),
        (T("Approval", "Aprovação"), T("your OK on the documents", "o seu OK nos documentos"), AMBER),
        (T("Publication", "Publicação"), T("always asked: Local or Confluence",
                                           "sempre pergunta: Local ou Confluence"), PURPLE),
    )
    for i, (title, sub, color) in enumerate(stages):
        x = 40 + i * 148
        c.card(x, 254, 126, 128, title, sub, color, title_size=9.5, sub_size=8)
        if i:
            c.arrow(x - 22, 318, x, 318, scale=9)
    c.text(40, 436, T("• One confirmation per stage. Documents outside the repository, versioned per run (_vN).",
                      "• Uma confirmação por etapa. Documentos fora do repositório, versionados por execução (_vN)."),
           size=9)
    c.text(40, 458, T("• Written in the configured language (English by default); publication is only a copy of them.",
                      "• Escritos no idioma configurado (inglês por padrão); a publicação é só uma cópia deles."),
           size=9)
    return c


DIAGRAMS = {
    "overview": overview,
    "dev-flow": dev_flow,
    "triage": triage,
    "docs-flow": docs_flow,
    "sdlc-card-flow": sdlc_card_flow,
    "sdlc-integrations": sdlc_integrations,
    "sdlc-card-states": sdlc_card_states,
}


def file_name(name, language):
    return "%s.png" % name if language == "en" else "%s.%s.png" % (name, language)


def main(argv=None):
    global LANG
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Generates the diagrams of the documentation as PNG.")
    parser.add_argument("--out", default=os.path.join(os.path.dirname(here), "documents", "assets"))
    parser.add_argument("--only", choices=sorted(DIAGRAMS), action="append")
    parser.add_argument("--lang", choices=LANGUAGES, action="append")
    args = parser.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    for language in args.lang or LANGUAGES:
        LANG = language
        for name in args.only or sorted(DIAGRAMS):
            path = os.path.join(args.out, file_name(name, language))
            DIAGRAMS[name]().save(path)
            print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
