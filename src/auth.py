# -*- coding: utf-8 -*-
"""
src/auth.py — Autenticação e controle de acesso.

Fonte de usuários: aba `usuarios` da planilha, colunas:
  email | nome | dtc_nome | senha_hash | perfil | ativo | created_at

Regras:
  - Senha nunca em texto: verificação via bcrypt.checkpw contra senha_hash.
  - Sessão guardada em st.session_state["usuario"] (dict).
  - perfil: "admin" ou "dtc". ativo: "sim" / "nao" (soft delete).
  - Logins e logouts registrados na aba `log_acesso` (criada automaticamente).
"""

from datetime import datetime

import bcrypt
import streamlit as st

from src.sheets import ler_aba, append_registro, limpar_cache_leitura

COLS_LOG = ["email", "data_hora", "evento"]

COLS_USUARIOS = [
    "email", "nome", "dtc_nome", "senha_hash", "perfil", "ativo", "created_at",
]


# ------------------------------------------------------------------ internos

def _buscar_usuario(email: str) -> dict | None:
    """Busca usuário pelo e-mail (case-insensitive). Retorna dict ou None."""
    df = ler_aba("usuarios")
    if df.empty or "email" not in df.columns:
        return None
    df = df.copy()
    df["email"] = df["email"].astype(str).str.strip().str.lower()
    achado = df[df["email"] == email.strip().lower()]
    if achado.empty:
        return None
    return achado.iloc[0].to_dict()


def _senha_confere(senha: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode("utf-8"), str(senha_hash).encode("utf-8"))
    except (ValueError, TypeError):
        # hash malformado na planilha -> nunca autentica
        return False


def registrar_log(email: str, evento: str) -> None:
    """Grava evento na aba log_acesso. Falha de log não derruba o app."""
    try:
        append_registro("log_acesso", COLS_LOG, {
            "email": email,
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "evento": evento,
        })
    except Exception:
        pass


# ------------------------------------------------------------------- sessão

def usuario_atual() -> dict | None:
    return st.session_state.get("usuario")


def eh_admin() -> bool:
    u = usuario_atual()
    return bool(u) and str(u.get("perfil", "")).strip().lower() == "admin"


def logout() -> None:
    u = usuario_atual()
    if u:
        registrar_log(u["email"], "logout")
    st.session_state.pop("usuario", None)


def login(email: str, senha: str) -> tuple[bool, str]:
    """Tenta autenticar. Retorna (sucesso, mensagem)."""
    if not email or not senha:
        return False, "Informe e-mail e senha."

    u = _buscar_usuario(email)
    if u is None:
        registrar_log(email.strip().lower(), "login_falha_usuario")
        return False, "E-mail ou senha inválidos."

    ativo = str(u.get("ativo", "")).strip().lower()
    if ativo == "pendente":
        registrar_log(u["email"], "login_falha_pendente")
        return False, "Conta aguardando aprovação do administrador."

    if ativo == "banido":
        registrar_log(u["email"], "login_falha_banido")
        return False, "Acesso bloqueado. Fale com o administrador."

    if ativo != "sim":
        registrar_log(u["email"], "login_falha_inativo")
        return False, "Usuário inativo. Fale com o administrador."

    if not _senha_confere(senha, u.get("senha_hash", "")):
        registrar_log(u["email"], "login_falha_senha")
        return False, "E-mail ou senha inválidos."

    st.session_state["usuario"] = {
        "email": str(u["email"]).strip().lower(),
        "nome": str(u.get("nome", "")).strip(),
        "dtc_nome": str(u.get("dtc_nome", "")).strip(),
        "perfil": str(u.get("perfil", "dtc")).strip().lower(),
    }
    registrar_log(u["email"], "login_ok")
    return True, "Login realizado."


# ------------------------------------------------------------ telas de bloqueio

_CSS_LOGIN = """
<style>
/* esconde sidebar e navegação enquanto não há login */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display: none;}

/* fundo cinza-azulado, como no app */
.stApp {background: #F2F4F7;}

/* o bloco de abas vira o card grande e arredondado */
[data-testid="stTabs"] {
    background: #FFFFFF;
    border-radius: 22px;
    padding: 0 2.4rem 4rem;
    box-shadow: 0 14px 40px rgba(16, 24, 40, 0.10);
}

/* barra de abas centralizada, atravessando o card */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    justify-content: center;
    gap: 3rem;
    margin: 0 -2.4rem;
    padding-top: 0.9rem;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
    background: transparent;
    padding-bottom: 0.7rem;
}
[data-testid="stTabs"] [data-baseweb="tab"] p {font-size: 15px;}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    background-color: #1DBF73;
    height: 3px;
}
[data-testid="stTabs"] [data-baseweb="tab-border"] {background-color: #E5E7EB;}

/* card avulso (tela esqueci a senha) */
[data-testid="stForm"] {
    background: #FFFFFF;
    border: none;
    border-radius: 22px;
    padding: 1.8rem 2.4rem 3rem;
    box-shadow: 0 14px 40px rgba(16, 24, 40, 0.10);
}

/* formulários DENTRO das abas não formam card próprio */
[data-testid="stTabs"] [data-testid="stForm"] {
    background: transparent;
    border: none;
    border-radius: 0;
    box-shadow: none;
    padding: 1.4rem 0 0;
}

/* campos pílula: a borda fica no CONTÊINER (abraça input + olho da senha),
   garantindo a mesma largura para todos os campos */
.stTextInput [data-baseweb="input"] {
    border-radius: 999px;
    border: 1px solid #D6DAE1;
    background: #FFFFFF;
    overflow: hidden;
}
.stTextInput [data-baseweb="input"]:focus-within {
    border-color: #27AE60;
    box-shadow: 0 0 0 1px #27AE60;
}
.stTextInput input {
    border: none;
    background: transparent;
    padding: 0.95rem 1.4rem;
    font-size: 15px;
}
.stTextInput input:focus {
    box-shadow: none;
    outline: none;
}
.stTextInput input::placeholder {color: #6B7280;}

/* botão do olho dentro da pílula, sem fundo próprio */
.stTextInput [data-baseweb="input"] button {
    background: transparent;
    border: none;
    margin-right: 0.5rem;
}

/* botão pílula verde, centralizado e de largura contida */
[data-testid="stFormSubmitButton"] {display: flex; justify-content: center;}
[data-testid="stFormSubmitButton"] button {
    border-radius: 999px;
    background: #1DBF73;
    color: #FFFFFF;
    border: none;
    padding: 0.7rem 3.4rem;
    font-weight: 500;
    font-size: 15px;
    box-shadow: 0 6px 14px rgba(29, 191, 115, 0.35);
}
[data-testid="stFormSubmitButton"] button:hover {
    background: #17a864;
    color: #FFFFFF;
}
</style>
"""


def _logo_html() -> str:
    """Logo centralizada, se assets/logo.png existir; senão, nada."""
    import base64
    import os

    caminho = os.path.join("assets", "logo.png")
    if not os.path.exists(caminho):
        return ""
    with open(caminho, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return (
        "<div style='text-align:center;margin:1.2rem 0 0.8rem;'>"
        f"<img src='data:image/png;base64,{b64}' style='height:130px;'/></div>"
    )


_CSS_LINKS = """
<style>
/* botões-link abaixo dos formulários */
.st-key-link_esqueci button, .st-key-link_voltar button {
    background: transparent;
    border: none;
    color: #1A1A1A;
    font-weight: 500;
    font-size: 14px;
    width: 100%;
    box-shadow: none;
}
.st-key-link_esqueci button:hover, .st-key-link_voltar button:hover {
    color: #1DBF73;
    background: transparent;
}

/* botão do modal de conta criada */
.st-key-btn_modal_ok button {
    border-radius: 999px;
    background: #1DBF73;
    color: #FFFFFF;
    border: none;
    font-weight: 500;
}
.st-key-btn_modal_ok button:hover {
    background: #17a864;
    color: #FFFFFF;
}
</style>
"""


def _tela_login() -> None:
    st.markdown(_CSS_LOGIN, unsafe_allow_html=True)
    st.markdown(_CSS_LINKS, unsafe_allow_html=True)
    st.markdown(_logo_html(), unsafe_allow_html=True)

    st.session_state.setdefault("tela_auth", "login")

    _, centro, _ = st.columns([1, 1.2, 1])
    with centro:
        if st.session_state["tela_auth"] == "esqueci":
            _view_esqueci()
        else:
            tab_login, tab_criar = st.tabs(["Log In", "Criar Conta"])
            with tab_login:
                _view_login()
            with tab_criar:
                _view_criar_conta()

    st.stop()


def _trocar_tela(nome: str) -> None:
    st.session_state["tela_auth"] = nome
    st.rerun()


def _view_login() -> None:
    with st.form("form_login"):
        st.markdown(
            "<h3 style='margin:0 0 2px;font-weight:500;'>Bem vindo de volta</h3>"
            "<p style='color:#6B7280;font-size:14px;margin:0 0 20px;'>"
            "Preencha as informações abaixo para acessar sua conta.</p>",
            unsafe_allow_html=True,
        )
        email = st.text_input("E-mail", placeholder="Email",
                              label_visibility="collapsed")
        senha = st.text_input("Senha", type="password", placeholder="Senha",
                              label_visibility="collapsed")
        entrar = st.form_submit_button("Log In", type="primary")

    if st.button("Esqueceu sua senha?", key="link_esqueci"):
        _trocar_tela("esqueci")

    if entrar:
        ok, msg = login(email, senha)
        if ok:
            st.rerun()
        else:
            st.error(msg)


@st.dialog("Conta criada")
def _modal_conta_criada() -> None:
    st.markdown(
        "<div style='text-align:center;padding:0.5rem 0 1rem;'>"
        "<div style='width:56px;height:56px;border-radius:50%;background:#E8F8F0;"
        "color:#1DBF73;font-size:28px;font-weight:400;line-height:56px;"
        "margin:0 auto 14px;'>&#10003;</div>"
        "<p style='font-size:17px;font-weight:500;color:#1A1A1A;margin:0 0 6px;'>"
        "Sua conta foi criada com sucesso!</p>"
        "<p style='font-size:14px;color:#6B7280;margin:0;line-height:1.6;'>"
        "Contate o administrador para liberar o seu acesso. "
        "Assim que for aprovado, é só fazer o Log In normalmente.</p>"
        "</div>",
        unsafe_allow_html=True,
    )
    if st.button("Entendi", key="btn_modal_ok", type="primary",
                 use_container_width=True):
        st.rerun()


def _view_criar_conta() -> None:
    with st.form("form_criar_conta", clear_on_submit=False):
        st.markdown(
            "<h3 style='margin:0 0 2px;font-weight:500;'>Criar sua conta</h3>"
            "<p style='color:#6B7280;font-size:14px;margin:0 0 20px;'>"
            "Preencha as informações abaixo. O acesso é liberado após "
            "aprovação do administrador.</p>",
            unsafe_allow_html=True,
        )
        nome = st.text_input("Nome", placeholder="Nome completo",
                             label_visibility="collapsed")
        email = st.text_input("E-mail", placeholder="Email",
                              label_visibility="collapsed")
        senha = st.text_input("Senha", type="password", placeholder="Senha",
                              label_visibility="collapsed")
        senha2 = st.text_input("Confirmar senha", type="password",
                               placeholder="Confirmar senha",
                               label_visibility="collapsed")
        criar = st.form_submit_button("Criar Conta", type="primary")

    if criar:
        ok, msg = solicitar_conta(nome, email, senha, senha2)
        if ok:
            _modal_conta_criada()
        else:
            st.error(msg)


def _view_esqueci() -> None:
    with st.form("form_esqueci"):
        st.markdown(
            "<h3 style='margin:0 0 2px;font-weight:500;'>Esqueceu sua senha?</h3>"
            "<p style='color:#6B7280;font-size:14px;margin:0 0 20px;'>"
            "Informe seu e-mail. O administrador receberá a solicitação e "
            "definirá uma senha provisória para você.</p>",
            unsafe_allow_html=True,
        )
        email = st.text_input("E-mail", placeholder="Email",
                              label_visibility="collapsed")
        pedir = st.form_submit_button("Solicitar redefinição", type="primary")

    if st.button("Voltar ao Log In", key="link_voltar"):
        _trocar_tela("login")

    if pedir:
        solicitar_reset(email)
        st.success(
            "Solicitação registrada. O administrador entrará em contato "
            "com sua senha provisória."
        )


def requer_login() -> None:
    """Coloque no topo de TODA página. Bloqueia quem não está logado."""
    if usuario_atual() is None:
        _tela_login()
        st.stop()


def requer_admin() -> None:
    """Coloque no topo das páginas administrativas."""
    requer_login()
    if not eh_admin():
        st.error("Acesso restrito a administradores.")
        st.stop()


def sidebar_usuario() -> None:
    """Bloco padrão da sidebar com avatar, dados do usuário e botão sair."""
    u = usuario_atual()
    if not u:
        return

    foto = obter_foto(u["email"])
    if foto:
        avatar = (
            f"<img src='data:image/jpeg;base64,{foto}' "
            f"style='width:64px;height:64px;border-radius:50%;"
            f"object-fit:cover;display:block;margin:0 auto 8px;'/>"
        )
    else:
        inicial = (u.get("nome") or "?")[:1].upper()
        avatar = (
            f"<div style='width:64px;height:64px;border-radius:50%;"
            f"background:#E8F8F0;color:#27AE60;font-size:26px;"
            f"line-height:64px;text-align:center;margin:0 auto 8px;'>"
            f"{inicial}</div>"
        )

    with st.sidebar:
        st.markdown(
            f"<div style='padding:0.5rem 0;border-bottom:1px solid #E5E7EB;"
            f"margin-bottom:0.5rem;text-align:center;'>"
            f"{avatar}"
            f"<p style='font-size:14px;color:#1A1A1A;font-weight:500;margin:0;'>{u['nome']}</p>"
            f"<p style='font-size:12px;color:#6B7280;margin:0;'>{u['email']}</p>"
            f"<p style='font-size:11px;color:#27AE60;font-weight:400;margin:2px 0 0;"
            f"text-transform:uppercase;'>{u['perfil']}</p>"
            f"</div>",
            unsafe_allow_html=True,
        )
        if st.button("Sair", icon=":material/logout:", use_container_width=True):
            logout()
            st.rerun()


# ------------------------------------------------- gestão de usuários (admin)

def criar_usuario(email: str, nome: str, dtc_nome: str, perfil: str, senha: str) -> tuple[bool, str]:
    """Cadastra usuário novo (chamado pela página Admin)."""
    email = email.strip().lower()
    if not email or "@" not in email:
        return False, "E-mail inválido."
    if len(senha) < 6:
        return False, "A senha precisa ter pelo menos 6 caracteres."
    if _buscar_usuario(email) is not None:
        return False, f"Já existe usuário com o e-mail {email}."

    senha_hash = bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    append_registro("usuarios", COLS_USUARIOS, {
        "email": email,
        "nome": nome.strip(),
        "dtc_nome": dtc_nome.strip(),
        "senha_hash": senha_hash,
        "perfil": perfil.strip().lower(),
        "ativo": "sim",
        "created_at": datetime.now().strftime("%Y-%m-%d"),
    })
    registrar_log(email, "usuario_criado")
    return True, f"Usuário {email} criado com sucesso."


def definir_ativo(email: str, ativo: bool) -> tuple[bool, str]:
    """Ativa/desativa usuário editando a célula `ativo` da linha correspondente.

    Única escrita não-append do app: justificada porque a aba usuarios é
    pequena, editada apenas pelo admin e sem concorrência.
    """
    from src.sheets import get_spreadsheet

    ws = get_spreadsheet().worksheet("usuarios")
    header = ws.row_values(1)
    try:
        col_email = header.index("email") + 1
        col_ativo = header.index("ativo") + 1
    except ValueError:
        return False, "Cabeçalho da aba usuarios fora do padrão."

    emails = [e.strip().lower() for e in ws.col_values(col_email)]
    email = email.strip().lower()
    if email not in emails:
        return False, "Usuário não encontrado."

    linha = emails.index(email) + 1  # 1-indexado; linha 1 é o cabeçalho
    ws.update_cell(linha, col_ativo, "sim" if ativo else "nao")
    limpar_cache_leitura()
    registrar_log(email, "usuario_ativado" if ativo else "usuario_desativado")
    return True, ("Usuário reativado." if ativo else "Usuário desativado.")


# ------------------------------------------------- autosserviço (tela pública)

def solicitar_conta(nome: str, email: str, senha: str, senha2: str) -> tuple[bool, str]:
    """Autocadastro com aprovação: cria a conta com ativo='pendente'."""
    email = email.strip().lower()
    if not nome.strip():
        return False, "Informe seu nome."
    if not email or "@" not in email:
        return False, "E-mail inválido."
    if len(senha) < 6:
        return False, "A senha precisa ter pelo menos 6 caracteres."
    if senha != senha2:
        return False, "As senhas não conferem."
    if _buscar_usuario(email) is not None:
        return False, "Já existe uma conta com este e-mail."

    senha_hash = bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    append_registro("usuarios", COLS_USUARIOS, {
        "email": email,
        "nome": nome.strip(),
        "dtc_nome": "",
        "senha_hash": senha_hash,
        "perfil": "dtc",
        "ativo": "pendente",
        "created_at": datetime.now().strftime("%Y-%m-%d"),
    })
    registrar_log(email, "conta_solicitada")
    return True, (
        "Conta criada! Seu acesso será liberado assim que o administrador aprovar."
    )


def solicitar_reset(email: str) -> None:
    """Registra pedido de redefinição de senha para o admin atender.

    Não revela se o e-mail existe (mesma resposta em ambos os casos).
    """
    email = email.strip().lower()
    if email:
        registrar_log(email, "reset_solicitado")


# ------------------------------------------------- redefinição de senha (admin)

def redefinir_senha(email: str, nova_senha: str) -> tuple[bool, str]:
    """Admin define nova senha para um usuário (sobrescreve senha_hash)."""
    from src.sheets import get_spreadsheet

    if len(nova_senha) < 6:
        return False, "A senha precisa ter pelo menos 6 caracteres."

    ws = get_spreadsheet().worksheet("usuarios")
    header = ws.row_values(1)
    try:
        col_email = header.index("email") + 1
        col_hash = header.index("senha_hash") + 1
    except ValueError:
        return False, "Cabeçalho da aba usuarios fora do padrão."

    emails = [e.strip().lower() for e in ws.col_values(col_email)]
    email = email.strip().lower()
    if email not in emails:
        return False, "Usuário não encontrado."

    novo_hash = bcrypt.hashpw(
        nova_senha.encode("utf-8"), bcrypt.gensalt(rounds=12)
    ).decode("utf-8")
    linha = emails.index(email) + 1
    ws.update_cell(linha, col_hash, novo_hash)
    limpar_cache_leitura()
    registrar_log(email, "senha_redefinida_pelo_admin")
    return True, f"Senha de {email} redefinida com sucesso."


def definir_perfil(email: str, perfil: str) -> tuple[bool, str]:
    """Admin altera o perfil (admin/dtc) de um usuário."""
    from src.sheets import get_spreadsheet

    perfil = perfil.strip().lower()
    if perfil not in ("admin", "dtc", "gr"):
        return False, "Perfil inválido."

    ws = get_spreadsheet().worksheet("usuarios")
    header = ws.row_values(1)
    try:
        col_email = header.index("email") + 1
        col_perfil = header.index("perfil") + 1
    except ValueError:
        return False, "Cabeçalho da aba usuarios fora do padrão."

    emails = [e.strip().lower() for e in ws.col_values(col_email)]
    email = email.strip().lower()
    if email not in emails:
        return False, "Usuário não encontrado."

    linha = emails.index(email) + 1
    ws.update_cell(linha, col_perfil, perfil)
    limpar_cache_leitura()
    registrar_log(email, f"perfil_alterado_para_{perfil}")
    return True, f"Perfil de {email} alterado para {perfil}."


def gerar_senha_provisoria(tamanho: int = 10) -> str:
    """Gera senha provisória legível, sem caracteres ambíguos (0/O, 1/l/I)."""
    import secrets

    alfabeto = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alfabeto) for _ in range(tamanho))


def montar_mensagem_provisoria(email: str, senha: str) -> str:
    """Mensagem pronta para enviar por e-mail ou WhatsApp."""
    return (
        "Olá! Seu acesso ao Projeto Referência (Lançamento e Posicionamento de Produtos) foi atualizado.\n"
        "\n"
        f"Login: {email}\n"
        f"Senha provisória: {senha}\n"
        "\n"
        "Guarde esta senha em local seguro e não a compartilhe. "
        "Qualquer dúvida, fale com o administrador."
    )


def banir_usuario(email: str) -> tuple[bool, str]:
    """Bloqueia o acesso do usuário (ativo='banido'). Histórico preservado."""
    from src.sheets import get_spreadsheet

    ws = get_spreadsheet().worksheet("usuarios")
    header = ws.row_values(1)
    try:
        col_email = header.index("email") + 1
        col_ativo = header.index("ativo") + 1
    except ValueError:
        return False, "Cabeçalho da aba usuarios fora do padrão."

    emails = [e.strip().lower() for e in ws.col_values(col_email)]
    email = email.strip().lower()
    if email not in emails:
        return False, "Usuário não encontrado."

    linha = emails.index(email) + 1
    ws.update_cell(linha, col_ativo, "banido")
    limpar_cache_leitura()
    registrar_log(email, "usuario_banido")
    return True, f"{email} banido. O acesso foi bloqueado."


# Abas onde a titularidade (dtc_responsavel) é transferível. Quando as abas
# de dados de consultorias entrarem, adicione aqui as que representem
# responsabilidade ATUAL — lançamentos históricos não entram nesta lista.
ABAS_TITULARIDADE = ["consultoria_atuacao"]


def transferir_titularidade(email_origem: str, email_destino: str) -> tuple[bool, str]:
    """Transfere os vínculos de responsabilidade de um usuário para outro.

    Substitui o dtc_nome da origem pelo do destino na coluna dtc_responsavel
    das abas listadas em ABAS_TITULARIDADE. Lançamentos históricos
    (investimento/retorno) permanecem no nome de quem os registrou.
    """
    import gspread as _gs

    from src.sheets import get_spreadsheet

    origem = _buscar_usuario(email_origem)
    destino = _buscar_usuario(email_destino)
    if origem is None or destino is None:
        return False, "Usuário de origem ou destino não encontrado."

    dtc_origem = str(origem.get("dtc_nome", "")).strip()
    dtc_destino = str(destino.get("dtc_nome", "")).strip()
    if not dtc_origem:
        return False, "O usuário de origem não tem dtc_nome vinculado — nada a transferir."
    if not dtc_destino:
        return False, (
            "O usuário de destino não tem dtc_nome vinculado. Preencha o "
            "dtc_nome dele na aba usuarios antes de transferir."
        )
    if dtc_origem == dtc_destino:
        return False, "Origem e destino têm o mesmo dtc_nome."

    sh = get_spreadsheet()
    total = 0
    for nome_aba in ABAS_TITULARIDADE:
        try:
            ws = sh.worksheet(nome_aba)
        except _gs.WorksheetNotFound:
            continue
        header = ws.row_values(1)
        if "dtc_responsavel" not in header:
            continue
        col = header.index("dtc_responsavel") + 1
        valores = ws.col_values(col)
        celulas = [
            _gs.Cell(i, col, dtc_destino)
            for i, v in enumerate(valores[1:], start=2)
            if str(v).strip() == dtc_origem
        ]
        if celulas:
            ws.update_cells(celulas)
            total += len(celulas)

    limpar_cache_leitura()
    registrar_log(
        email_origem.strip().lower(),
        f"titularidade_transferida_para_{email_destino.strip().lower()}",
    )
    if total == 0:
        return True, (
            f"Nenhum vínculo de {dtc_origem} encontrado para transferir "
            "(a base de atuação pode ainda estar vazia)."
        )
    return True, f"{total} vínculo(s) transferido(s) de {dtc_origem} para {dtc_destino}."


# --------------------------------------------------- minha conta (autosserviço)

def _atualizar_celula_usuario(
    email: str, coluna: str, valor: str, criar_coluna: bool = False
) -> tuple[bool, str]:
    """Atualiza uma célula da linha do usuário na aba usuarios."""
    from src.sheets import get_spreadsheet

    ws = get_spreadsheet().worksheet("usuarios")
    header = ws.row_values(1)

    if coluna not in header:
        if not criar_coluna:
            return False, f"Coluna {coluna} não existe na aba usuarios."
        ws.update_cell(1, len(header) + 1, coluna)
        header.append(coluna)

    try:
        col_email = header.index("email") + 1
        col_alvo = header.index(coluna) + 1
    except ValueError:
        return False, "Cabeçalho da aba usuarios fora do padrão."

    emails = [e.strip().lower() for e in ws.col_values(col_email)]
    email = email.strip().lower()
    if email not in emails:
        return False, "Usuário não encontrado."

    ws.update_cell(emails.index(email) + 1, col_alvo, valor)
    limpar_cache_leitura()
    return True, ""


def atualizar_nome(email: str, novo_nome: str) -> tuple[bool, str]:
    """Usuário atualiza o próprio nome de exibição."""
    novo_nome = novo_nome.strip()
    if len(novo_nome) < 2:
        return False, "Informe um nome válido."

    ok, msg = _atualizar_celula_usuario(email, "nome", novo_nome)
    if not ok:
        return False, msg

    if st.session_state.get("usuario", {}).get("email") == email.strip().lower():
        st.session_state["usuario"]["nome"] = novo_nome
    registrar_log(email, "nome_atualizado")
    return True, "Nome atualizado."


def trocar_senha(email: str, senha_atual: str, nova: str, nova2: str) -> tuple[bool, str]:
    """Usuário troca a própria senha, comprovando a atual."""
    if nova != nova2:
        return False, "As senhas novas não conferem."
    if len(nova) < 6:
        return False, "A nova senha precisa ter pelo menos 6 caracteres."

    u = _buscar_usuario(email)
    if u is None:
        return False, "Usuário não encontrado."
    if not _senha_confere(senha_atual, u.get("senha_hash", "")):
        registrar_log(email, "troca_senha_falha_senha_atual")
        return False, "Senha atual incorreta."

    novo_hash = bcrypt.hashpw(
        nova.encode("utf-8"), bcrypt.gensalt(rounds=12)
    ).decode("utf-8")
    ok, msg = _atualizar_celula_usuario(email, "senha_hash", novo_hash)
    if not ok:
        return False, msg
    registrar_log(email, "senha_trocada_pelo_usuario")
    return True, "Senha alterada com sucesso."


def salvar_foto(email: str, foto_b64: str) -> tuple[bool, str]:
    """Grava a foto de perfil (miniatura em base64) na coluna foto_b64."""
    if len(foto_b64) > 48000:  # margem sob o limite de 50k chars por célula
        return False, "Imagem grande demais mesmo após compressão."
    ok, msg = _atualizar_celula_usuario(email, "foto_b64", foto_b64, criar_coluna=True)
    if not ok:
        return False, msg
    registrar_log(email, "foto_atualizada")
    return True, "Foto atualizada."


def remover_foto(email: str) -> tuple[bool, str]:
    ok, msg = _atualizar_celula_usuario(email, "foto_b64", "", criar_coluna=True)
    if not ok:
        return False, msg
    registrar_log(email, "foto_removida")
    return True, "Foto removida."


def obter_foto(email: str) -> str:
    """Retorna a foto (base64) do usuário, ou '' se não houver."""
    try:
        df = ler_aba("usuarios")
        if df.empty or "foto_b64" not in df.columns:
            return ""
        df = df.copy()
        df["email"] = df["email"].astype(str).str.strip().str.lower()
        achado = df[df["email"] == email.strip().lower()]
        if achado.empty:
            return ""
        return str(achado.iloc[0].get("foto_b64", "") or "").strip()
    except Exception:
        return ""
