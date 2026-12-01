"""Locale selection and presentation-only translations, without changing process locale."""

from __future__ import annotations

import argparse
import os
import re
from string import Formatter


def language(environ=None):
    """Honor the first nonempty message locale; unsupported locales use English."""
    environ = os.environ if environ is None else environ
    value = next((environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG")
                  if environ.get(key, "")), "")
    return "pt" if re.split(r"[_\-.@]", value.lower(), maxsplit=1)[0] == "pt" else "en"


MESSAGES = {
    "session": "sessão",
    "project": "projeto",
    "Agents: data unavailable": "Agentes: dados indisponíveis",
    "Agents: unavailable": "Agentes: indisponíveis",
    "Unavailable": "Indisponível",
    "unavailable": "indisponível",
    "Running: {count}": "Rodando: {count}",
    "waiting: {count}": "aguardando: {count}",
    "W:{count}": "A:{count}",
    "model not reported": "modelo não informado",
    "+{count} models": "+{count} modelos",
    "Telemetry disabled": "Telemetria desativada",
    "Disabled": "Desativada",
    "--session must be a session UUID": "--session deve ser um UUID de sessão",
    "Codex executable unavailable; set CODEX_STATUS_CODEX to the original CLI path": "Executável Codex indisponível; defina CODEX_STATUS_CODEX com o caminho da CLI original",
    "Status bar requires tmux (PATH or ~/.local/bin/tmux); disable telemetry for direct Codex": "A barra de status exige tmux (PATH ou ~/.local/bin/tmux); desative a telemetria para usar Codex diretamente",
    "Statusbar installation: {error}": "Instalação da barra: {error}",
    "Install/remove the isolated Codex status bar without modifying Codex itself.": "Instale/remova a barra de status isolada sem modificar o próprio Codex.",
    "Generate an offline usage snapshot from published JSON": "Gere um snapshot de uso offline a partir do JSON publicado",
    "Collect and inspect local Codex telemetry without exposing conversation contents.": "Colete e consulte telemetria local do Codex sem expor o conteúdo das conversas.",
    "Explicitly enable or disable local telemetry": "Ative ou desative explicitamente a telemetria local",
    "Explicitly regenerate exports when changing timezone": "Regenere explicitamente as exportações ao alterar o fuso horário",
    "Must be a finite nonnegative number": "Deve ser um número finito não negativo",
    "Telemetry error: {error}": "Erro de telemetria: {error}",
    "Timezone change requires sync --regenerate --timezone ZONE": "Alterar o fuso exige sync --regenerate --timezone ZONE",
    "Settings must be a JSON object": "As configurações devem ser um objeto JSON",
    "telemetry must be a JSON object": "telemetry deve ser um objeto JSON",
    "telemetry.enabled must be true or false": "telemetry.enabled deve ser true ou false",
    "enabled must be a boolean": "enabled deve ser um booleano",
    "scope must be global or project": "scope deve ser global ou project",
    "Project scope requires a project directory": "O escopo de projeto exige um diretório de projeto",
    "Telemetry disabled: explicit opt-in required": "Telemetria desativada: ativação explícita necessária",
    "Telemetry disabled: invalid {scope} settings ({error})": "Telemetria desativada: configuração {scope} inválida ({error})",
    "Telemetry disabled by {scopes} settings": "Telemetria desativada pela configuração {scopes}",
    "Telemetry explicitly enabled": "Telemetria explicitamente ativada",
    "Malformed statusbar managed block; preserve and repair Bash configuration first": "Bloco gerenciado da barra inválido; preserve e repare primeiro a configuração Bash",
    "Malformed statusbar managed block": "Bloco gerenciado da barra inválido",
    "Existing statusbar Bash block belongs to another prefix or has unknown contents; preserved": "Bloco Bash existente da barra pertence a outro prefixo ou tem conteúdo desconhecido; preservado",
    "Existing codex Bash alias/function conflicts with statusbar activation; preserved": "Alias/função Bash codex existente conflita com a ativação da barra; preservado",
    "Unmanaged entrypoint preserved: {path}": "Executável não gerenciado preservado: {path}",
    "Unmanaged bundle preserved: {path}": "Bundle não gerenciado preservado: {path}",
    "Symlink preserved without replacement: {path}": "Link simbólico preservado sem substituição: {path}",
    "Statusbar requires Python 3.11 or newer": "A barra exige Python 3.11 ou mais recente",
    "Bash configuration is a symlink; preserved without replacement": "A configuração Bash é um link simbólico; preservada sem substituição",
    "Invalid date": "Data inválida",
    "Period must be daily, weekly or cumulative": "O período deve ser daily, weekly ou cumulative",
    "Error: install Python 3.11+ and make python3 available on PATH.": "Erro: instale Python 3.11+ e disponibilize python3 no PATH.",
    "Error: Python 3.11+ is required to install and use model-router.": "Erro: Python 3.11+ é necessário para instalar e usar model-router.",
    "Error: Python 3.11+ is required to update model-router.": "Erro: Python 3.11+ é necessário para atualizar model-router.",
    "Install the local model-router skill without overwriting existing files.": "Instala a skill local model-router sem sobrescrever arquivos existentes.",
    "Examples: sh install.sh | sh install.sh --dest '/path with spaces/model-router'": "Exemplos: sh install.sh | sh install.sh --dest '/caminho com espaços/model-router'",
    "Final skill path (default: ~/.agents/skills/model-router). Must not exist.": "Caminho final da skill (padrão: ~/.agents/skills/model-router). Deve não existir.",
    "Destination already exists: {path}. No files were replaced. Choose another --dest or back up and move the existing installation manually.": "Destino já existe: {path}. Nenhum arquivo foi substituído. Escolha outro --dest ou faça backup e mova a instalação existente manualmente.",
    "Destination must be outside the model-router source directory.": "Destino deve ficar fora da pasta-fonte model-router.",
    "Skill installed at: {path}": "Skill instalada em: {path}",
    "Open a new session and invoke $model-router. See references/integration.md for recurring activation.": "Abra uma nova sessão e invoque $model-router. Consulte references/integration.md para ativação recorrente.",
    "Installation error: {error}": "Erro na instalação: {error}",
    "Update an existing model-router skill installation.": "Atualiza uma instalação existente da skill model-router.",
    "Example: sh update.sh --dest '/path with spaces/model-router'": "Exemplo: sh update.sh --dest '/caminho com espaços/model-router'",
    "Existing installation (default: ~/.agents/skills/model-router).": "Instalação existente (padrão: ~/.agents/skills/model-router).",
    "Incomplete package: missing file {path}": "Pacote incompleto: arquivo ausente {path}",
    "Missing or invalid installation: {path}": "Instalação inexistente ou inválida: {path}",
    "Skill updated at: {path}": "Skill atualizada em: {path}",
    "Error restoring backup {path}: {error}": "Erro ao restaurar backup {path}: {error}",
    "Update error: {error}": "Erro na atualização: {error}",
    "Router error: {error}": "Erro no roteador: {error}",
    "Codex CLI unavailable": "Codex CLI indisponível",
    "Codex CLI unavailable: {error}": "Codex CLI indisponível: {error}",
}


def tr(message, **values):
    """Translate only known application text; interpolate user data afterwards."""
    template = MESSAGES.get(message, message) if language() == "pt" else message
    return template.format(**values) if values else template


def display_message(message):
    """Translate stored diagnostic text at the display boundary, preserving JSON."""
    message = str(message)
    if language() != "pt":
        return message
    if message in MESSAGES:
        return MESSAGES[message]
    for template, translated in MESSAGES.items():
        parts = list(Formatter().parse(template))
        fields = [field for _, field, _, _ in parts if field is not None]
        if not fields:
            continue
        pattern = "".join(re.escape(literal) + ("(.*?)" if field is not None else "")
                          for literal, field, _, _ in parts)
        match = re.fullmatch(pattern, message, flags=re.DOTALL)
        if match:
            return translated.format(**dict(zip(fields, match.groups())))
    return message


# argparse's labels/errors are presentation only; keep option names and choices intact.
_ARGPARSE_PT = {
    "usage: ": "uso: ", "positional arguments": "argumentos posicionais",
    "options": "opções", "optional arguments": "argumentos opcionais",
    "show this help message and exit": "mostra esta ajuda e encerra",
    "%(prog)s: error: %(message)s\n": "%(prog)s: erro: %(message)s\n",
    "ambiguous option: %(option)s could match %(matches)s": "opção ambígua: %(option)s pode corresponder a %(matches)s",
    "unrecognized arguments: %s": "argumentos não reconhecidos: %s",
    "the following arguments are required: %s": "os seguintes argumentos são obrigatórios: %s",
    "expected one argument": "esperado um argumento",
    "ignored explicit argument %r": "argumento explícito %r ignorado",
    "invalid %(type)s value: %(value)r": "valor %(type)s inválido: %(value)r",
    "argument %(argument_name)s: %(message)s": "argumento %(argument_name)s: %(message)s",
    "invalid choice: %(value)r (choose from %(choices)s)": "opção inválida: %(value)r (escolha entre %(choices)s)",
    "not allowed with argument %s": "não permitido com o argumento %s",
    "one of the arguments %s is required": "um dos argumentos %s é obrigatório",
}


def configure_parser():
    """Use deterministic application locale instead of installed gettext catalogs."""
    argparse._ = lambda message: _ARGPARSE_PT.get(message, message) if language() == "pt" else message


# Router diagnostics; structured contracts and worker prompts stay canonical English.
MESSAGES.update({
    'Resolve tasks using local policy and execute a single Codex CLI call.': 'Resolve tarefas por política local e executa uma única chamada ao Codex CLI.',
    'Policy must be a TOML object.': 'Política deve ser um objeto TOML.',
    'Policy requires cost_order, complexity_profiles and profiles; strategy is optional (decisions is a legacy alias).': 'Política exige cost_order, complexity_profiles e profiles; strategy é opcional (decisions é alias legado).',
    'Cost order requires a nonempty list of unique models.': 'Ordem de custo exige lista não vazia de modelos únicos.',
    'Required profiles: economy, standard and strong.': 'Perfis exigidos: economy, standard e strong.',
    'Each profile must have a valid name and table.': 'Cada perfil deve ter nome e tabela válidos.',
    'Profile {name}: requires model, reasoning_effort and allowed_efforts.': 'Perfil {name}: exige model, reasoning_effort e allowed_efforts.',
    'Profile {name}: model must appear in cost order.': 'Perfil {name}: modelo deve constar na ordem de custo.',
    'Profile {name}: allowed efforts must be low, medium or high, without duplicates.': 'Perfil {name}: esforços permitidos devem ser low, medium ou high, sem duplicatas.',
    'Profile {name}: default effort must be supported by allowed_efforts.': 'Perfil {name}: esforço padrão deve ser suportado por allowed_efforts.',
    'Economy model must be first in cost order.': 'Modelo econômico deve ser primeiro na ordem de custo.',
    'Economy profile must support low effort for mandatory task types.': 'Perfil econômico deve suportar esforço low para tarefas obrigatórias.',
    'Complexity profiles must map low, medium and high.': 'Perfis de complexidade devem mapear low, medium e high.',
    'Complexity {complexity}: configured profile does not exist.': 'Complexidade {complexity}: perfil configurado inexistente.',
    'Could not read TOML policy {path}: {exc}': 'Não foi possível ler política TOML {path}: {exc}',
    'Task must be a JSON object.': 'Tarefa deve ser um objeto JSON.',
    'Task missing required fields: {missing}.': 'Tarefa sem campos obrigatórios: {missing}.',
    'Task contains unknown fields.': 'Tarefa contém campos desconhecidos.',
    'Field {field} must be nonempty text.': 'Campo {field} deve ser texto não vazio.',
    'acceptance_criteria must be a nonempty list of nonempty strings.': 'acceptance_criteria deve ser lista não vazia de textos não vazios.',
    'Invalid task type.': 'Tipo de tarefa inválido.',
    'Complexity must be low, medium or high.': 'Complexidade deve ser low, medium ou high.',
    'Effort must be low, medium or high.': 'Esforço deve ser low, medium ou high.',
    'context_mode must be all, relevant or none.': 'context_mode deve ser all, relevant ou none.',
    'context must be a list of nonempty strings.': 'context deve ser lista de textos não vazios.',
    'context_mode {mode} does not accept explicit context entries.': 'context_mode {mode} não aceita entradas explícitas em context.',
    'Field {field} is incompatible with the route for profile {profile_name}.': 'Campo {field} incompatível com rota do perfil {profile_name}.',
    'Forced economy route requires low effort.': 'Rota econômica forçada exige esforço low.',
    'Effort {effort} is incompatible with profile {profile_name}.': 'Esforço {effort} incompatível com perfil {profile_name}.',
    'Execution requires a resolved task with profile, model, effort and reason.': 'Execução exige tarefa resolvida com perfil, modelo, esforço e motivo.',
    'Missing or invalid working directory: {directory}': 'Diretório de execução inexistente ou inválido: {directory}',
    'Timeout must be a positive integer in seconds.': 'Timeout deve ser inteiro positivo em segundos.',
    'Timeout must be a positive integer.': 'Timeout deve ser inteiro positivo.',
    'Workflow requires explicit --state.': 'Workflow exige --state explícito.',
})


# Apply only to the trusted template, before embedding any user-supplied data.
DASHBOARD_PT = {
    '<html lang="en">': '<html lang="pt-BR">',
    'Local project usage': 'Uso local do projeto',
    'Period <select': 'Período <select',
    '>Daily<': '>Diário<',
    '>Weekly<': '>Semanal<',
    '>Cumulative<': '>Acumulado<',
    '>Date <input': '>Data <input',
    'Known total': 'Total conhecido',
    'Cached input': 'Entrada em cache',
    'Input': 'Entrada',
    'Output': 'Saída',
    'Reported model': 'Modelo reportado',
    'Model': 'Modelo',
    'Session': 'Sessão',
    'Values are local records. Cache is part of input; reasoning is part of output. Known totals may be partial. A reported model does not verify the backend. A snapshot does not sync sources; regenerate after sync or watch to update it.': 'Valores são registros locais. Cache integra entrada; raciocínio integra saída. Totais conhecidos podem ser parciais. Modelo reportado não comprova backend. Snapshot não sincroniza fontes; gere novamente após sync ou watch para atualizar.',
    '"Unavailable"': '"Indisponível"',
    'toLocaleString("en")': 'toLocaleString("pt-BR")',
    '"No data published in this period"': '"Sem dados publicados neste período"',
    '"Coverage: "': '"Cobertura: "',
    '"unavailable"': '"indisponível"',
    '"complete"': '"completa"',
    '"partial"': '"parcial"',
    '" · days without publication"': '" · dias sem publicação"',
    '" · unavailable/invalid publications"': '" · publicações indisponíveis/inválidas"',
    '"Last published collection: "': '"Última coleta publicada: "',
    '" · Timezone: "': '" · Fuso: "',
    '"Snapshot generated: "': '"Snapshot gerado: "',
    '"Collection "': '"Coleta "',
    '"enabled"': '"ativada"',
    '"disabled"': '"desativada"',
}

def localize_dashboard(template):
    if language() == "pt":
        pattern = "|".join(re.escape(text) for text in sorted(DASHBOARD_PT, key=len, reverse=True))
        template = re.sub(pattern, lambda match: DASHBOARD_PT[match.group()], template)
    return template

MESSAGES.update({
    'unknown': 'desconhecido',
    'Revision {revision} | last sync {sync} | zone {zone}': 'Revisão {revision} | última coleta {sync} | fuso {zone}',
    'Agents {agents} | workers {workers} | coordinators {coordinators} | reported models {models} | requested models {models_requested}': 'Agentes {agents} | trabalhadores {workers} | coordenadores {coordinators} | modelos reportados {models} | modelos solicitados {models_requested}',
    'Workers observed running={workers} | coordinators observed running={coordinators}': 'Trabalhadores observados em execução={workers} | coordenadores observados em execução={coordinators}',
    '{thread} session={session} {role}/{origin} {status} model={model} requested={requested} effort={effort} last={last}': '{thread} sessão={session} {role}/{origin} {status} modelo={model} solicitado={requested} esforço={effort} último={last}',
    '{model}: known token subtotal={total}': '{model}: subtotal conhecido de tokens={total}',
    'Coordinator known token subtotal={total}': 'Subtotal conhecido de tokens do coordenador={total}',
    'Coverage notes: {coverage}; diagnostics: {diagnostics}; publication lag: {lag}': 'Notas de cobertura: {coverage}; diagnósticos: {diagnostics}; publicação atrasada: {lag}',
    'Reported models are unverified. Observed running/stale does not establish process liveness.': 'Modelos reportados não são verificados. Observações running/stale não comprovam processo vivo.',
    '{date} ({zone}) revision {revision} | total known subtotal={total} | complete={complete}': '{date} ({zone}) revisão {revision} | subtotal total conhecido={total} | completo={complete}',
    'Last sync={sync} | published revision={revision} | publication lag={lag} | logs={logs}': 'Última coleta={sync} | revisão publicada={revision} | publicação atrasada={lag} | logs={logs}',
    'Baseline records: {baseline}; non-additive/unallocated: {non_additive}': 'Registros de baseline: {baseline}; não aditivos/não alocados: {non_additive}',
})

MESSAGES.update({
    "Observe local Codex agents and conservative token subtotals.": "Observe agentes locais do Codex e subtotais conservadores de tokens.",
    "Project must be an existing directory": "O projeto deve ser um diretório existente",
    "Timezone differs from stored snapshot; regenerate exports explicitly": "O fuso difere do snapshot armazenado; regenere as exportações explicitamente",
    "Ambiguous session/thread identity": "Identidade de sessão/thread ambígua",
    "Unknown session/thread identity": "Identidade de sessão/thread desconhecida",
    "stale_after must be nonnegative": "stale_after deve ser não negativo",
    "context_mode all requires native dispatch with fork_turns=all; CLI run, including dry-run, cannot retrieve the parent session history.": "context_mode all exige despacho nativo com fork_turns=all; a CLI run, inclusive dry-run, não recupera o histórico da sessão pai.",
})

MESSAGES.update({
    "Usage dashboard: {error}": "Painel de uso: {error}",
})
