# -*- coding: utf-8 -*-
"""
views/admin_usuarios.py — Gestão de usuários (somente admin).

Formato: tabela única com busca; selecionar uma linha abre o painel de
gestão do usuário (ativo, perfil, senha). Cadastro e log em expanders.
Só aparece no menu para perfil admin (roteado pelo Home.py).
"""

import os
import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.auth import (
    requer_admin, sidebar_usuario, usuario_atual,
    criar_usuario, definir_ativo, redefinir_senha, definir_perfil,
    gerar_senha_provisoria, montar_mensagem_provisoria,
    banir_usuario, transferir_titularidade,
)
from src.sheets import ler_aba

import json
import streamlit.components.v1 as components


def botao_copiar(texto: str, chave: str) -> None:
    """Botão que copia `texto` para a área de transferência do navegador."""
    texto_js = json.dumps(texto)  # escapa aspas, quebras de linha etc.
    components.html(
        f"""
        <button id="btn_{chave}"
            style="border-radius:8px;background:#27AE60;color:#fff;border:none;
                   padding:8px 20px;font-weight:500;font-size:14px;
                   font-family:sans-serif;cursor:pointer;"
            onclick='navigator.clipboard.writeText({texto_js}).then(() => {{
                const b = document.getElementById("btn_{chave}");
                b.innerText = "Copiado!";
                b.style.background = "#219653";
                setTimeout(() => {{
                    b.innerText = "Copiar mensagem";
                    b.style.background = "#27AE60";
                }}, 2000);
            }})'>Copiar mensagem</button>
        """,
        height=45,
    )

requer_admin()  # defesa em profundidade: o menu já esconde, mas a página confere


@st.dialog("Como usar esta página")
def _modal_ajuda() -> None:
    st.markdown(
        """
Buscar — o campo no topo filtra a tabela por qualquer coluna:
nome, e-mail, DTC, perfil ou status. Digite `pendente` para ver só as
contas aguardando aprovação.

Gerenciar um usuário — clique na linha dele na tabela (a caixinha de
seleção à esquerda). O painel de gestão abre logo abaixo, com tudo daquele
usuário em um lugar só:

- Toggle Ativo — liga/desliga o acesso. É também como se aprova uma
  conta pendente (ligar) ou se bloqueia um usuário (desligar), sem
  apagar o histórico dele.
- Toggle Admin — promove a administrador ou retorna ao perfil dtc.
- Redefinir senha — gera uma senha provisória com mensagem pronta para
  copiar e enviar por e-mail/WhatsApp, ou define uma manualmente.

Adicionar usuário — o toggle ao lado da busca abre o formulário de
cadastro. Com "senha automática" ligado, a mensagem de boas-vindas sai
pronta para envio.

Log de acesso — no rodapé, registra logins, falhas, aprovações e
redefinições. Solicitações de "esqueci a senha" aparecem como
`reset_solicitado`.

Por segurança: você não gerencia o próprio usuário por aqui, e usuários
nunca são apagados — apenas desativados, preservando o histórico.
        """
    )


def _icone_info_html() -> str | None:
    """Ícone assets/info.png em base64, ou None se não existir."""
    import base64

    caminho = os.path.join("assets", "centro-de-informacoes.png")
    if not os.path.exists(caminho):
        return None
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode()


st.markdown(
    """
<style>
.st-key-btn_ajuda button {
    background: transparent;
    border: none;
    font-size: 22px;
    padding: 0 4px;
    box-shadow: none;
}
.st-key-btn_ajuda button:hover {background: transparent; transform: scale(1.15);}
.st-key-btn_ajuda button img {height: 26px; width: 26px; vertical-align: middle;}
</style>
""",
    unsafe_allow_html=True,
)

c_titulo, c_info = st.columns([1.3, 8])
with c_titulo:
    st.title("Usuários")
with c_info:
    st.write("")
    st.write("")
    _b64_info = _icone_info_html()
    if _b64_info:
        # botão nativo captura o clique; CSS desenha ícone + rótulo
        clicou_ajuda = st.button(
            "Informações", key="btn_ajuda", help="Como usar esta página"
        )
        st.markdown(
            f"""
<style>
.st-key-btn_ajuda button p {{
    display: inline;
    color: #6B7280;
    font-size: 14px;
    font-weight: 400;
    vertical-align: middle;
}}
.st-key-btn_ajuda button::before {{
    content: "";
    display: inline-block;
    width: 34px;
    height: 34px;
    margin-right: 8px;
    vertical-align: middle;
    background: url("data:image/png;base64,{_b64_info}") center/contain no-repeat;
}}
</style>
""",
            unsafe_allow_html=True,
        )
        if clicou_ajuda:
            _modal_ajuda()
    else:
        if st.button("ℹ️", key="btn_ajuda", help="Como usar esta página"):
            _modal_ajuda()
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-2.2rem 0 0.8rem;'>"
    "Admin — Gestão de usuários</p>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------- dados

try:
    df_usuarios = ler_aba("usuarios")
except Exception as e:
    st.error("Não foi possível ler a aba `usuarios`.")
    st.exception(e)
    st.stop()

if df_usuarios.empty:
    st.info("Nenhum usuário cadastrado.")
    st.stop()

df_usuarios["email"] = df_usuarios["email"].astype(str).str.strip().str.lower()
pendentes_qtd = (
    df_usuarios["ativo"].astype(str).str.strip().str.lower() == "pendente"
).sum()
if pendentes_qtd:
    st.warning(
        f"{pendentes_qtd} conta(s) aguardando aprovação — filtre por "
        "'pendente' na busca e ative pelo painel de gestão."
    )

# --------------------------------------------------------- busca + cadastro

c_busca, c_add = st.columns([3, 1])
with c_busca:
    busca = st.text_input(
        "Buscar usuários", placeholder="Buscar usuários...",
        label_visibility="collapsed",
    )
with c_add:
    add_aberto = st.toggle("Adicionar usuário", key="tg_add_usuario")

if add_aberto:
    with st.container(border=True):
        st.markdown("<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>Novo usuário</p>", unsafe_allow_html=True)
        gerar_auto = st.toggle(
            "Gerar senha provisória automaticamente", value=True,
            key="tg_senha_auto",
        )
        try:
            df_atuacao = ler_aba("consultoria_atuacao")
            dtcs_conhecidos = sorted(
                d for d in
                df_atuacao["dtc_responsavel"].astype(str).str.strip().unique()
                if d
            )
        except Exception:
            dtcs_conhecidos = []

        with st.form("form_novo_usuario", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                email_novo = st.text_input("E-mail (será o login)")
                nome_novo = st.text_input("Nome completo")
                perfil_novo = st.selectbox(
                    "Perfil", ["dtc", "gr", "admin"],
                    help="dtc lança registros; gr acompanha a regional; "
                         "admin gerencia o sistema.",
                )
            with c2:
                if dtcs_conhecidos:
                    dtc_nome = st.selectbox(
                        "Nome na base (DTC ou GR)",
                        ["— sem vínculo com a base —"] + dtcs_conhecidos,
                        help="Para DTC: grafia exata de dtc_responsavel. "
                             "Para GR: grafia exata da coluna gr.",
                    )
                else:
                    dtc_nome = st.text_input(
                        "Nome na base (DTC ou GR) — opcional",
                        help="Para DTC: grafia exata de dtc_responsavel. "
                             "Para GR: grafia exata da coluna gr.",
                    )
                if not gerar_auto:
                    senha = st.text_input("Senha provisória", type="password")
                    senha2 = st.text_input("Confirmar senha", type="password")
                else:
                    senha = senha2 = ""
                    st.caption(
                        "A senha será gerada automaticamente e exibida em "
                        "uma mensagem pronta para envio."
                    )
            criar = st.form_submit_button("Cadastrar", type="primary")

        if criar:
            if gerar_auto:
                senha = senha2 = gerar_senha_provisoria()
            if senha != senha2:
                st.error("As senhas não conferem.")
            else:
                dtc_final = (
                    "" if dtc_nome == "— sem vínculo com a base —" else dtc_nome
                )
                ok, msg = criar_usuario(
                    email_novo, nome_novo, dtc_final, perfil_novo, senha
                )
                if ok and gerar_auto:
                    st.session_state["msg_cadastro"] = (
                        montar_mensagem_provisoria(
                            email_novo.strip().lower(), senha
                        )
                    )
                (st.success if ok else st.error)(msg)

        if st.session_state.get("msg_cadastro"):
            st.code(st.session_state["msg_cadastro"], language=None)
            botao_copiar(st.session_state["msg_cadastro"], "cad")
            st.caption(
                "Copie e envie ao usuário. A senha não fica salva além do "
                "hash — se perder a mensagem, use a redefinição de senha."
            )
            if st.button("Limpar mensagem", key="bt_limpa_msg_cad"):
                st.session_state.pop("msg_cadastro", None)
                st.rerun()

# ------------------------------------------------------------------- tabela

colunas_visiveis = [
    c for c in ["nome", "email", "dtc_nome", "perfil", "ativo", "created_at"]
    if c in df_usuarios.columns
]
df_vis = df_usuarios[colunas_visiveis].copy()

if busca.strip():
    q = busca.strip().lower()
    mascara = pd.Series(False, index=df_vis.index)
    for col in df_vis.columns:
        mascara |= df_vis[col].astype(str).str.lower().str.contains(q, na=False)
    df_vis = df_vis[mascara]

# status legível (a busca e a seleção continuam usando as demais colunas)
if "ativo" in df_vis.columns:
    _rotulos = {
        "sim": "ativo",
        "nao": "inativo",
        "pendente": "pendente",
        "banido": "banido",
    }
    df_vis = df_vis.copy()
    df_vis["ativo"] = (
        df_vis["ativo"].astype(str).str.strip().str.lower()
        .map(_rotulos).fillna(df_vis["ativo"])
    )


def _cor_status(valor: str) -> str:
    """Célula colorida por status: fundo claro + texto escuro do mesmo tom."""
    cores = {
        "ativo": ("#E8F8F0", "#1E7E34"),     # verde
        "pendente": ("#FEF3C7", "#92400E"),  # âmbar
        "banido": ("#FEE2E2", "#B91C1C"),    # vermelho
        "inativo": ("#F3F4F6", "#4B5563"),   # cinza
    }
    fundo, texto = cores.get(str(valor).strip().lower(), ("", ""))
    if not fundo:
        return ""
    return f"background-color: {fundo}; color: {texto};"


_estilo = df_vis.style
_aplicar = _estilo.map if hasattr(_estilo, "map") else _estilo.applymap
df_estilizado = _aplicar(_cor_status, subset=["ativo"]) if "ativo" in df_vis.columns else _estilo

evento = st.dataframe(
    df_estilizado,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="tbl_usuarios",
    column_config={
        "nome": "Nome",
        "email": "Email",
        "dtc_nome": "DTC na base",
        "perfil": "Perfil",
        "ativo": "Status",
        "created_at": "Criado em",
    },
)
st.caption("Selecione uma linha para gerenciar o usuário.")

# --------------------------------------------------------- painel de gestão

linhas_sel = evento.selection.rows if evento and evento.selection else []

if linhas_sel:
    email_sel = str(df_vis.iloc[linhas_sel[0]]["email"]).strip().lower()
    dados_sel = df_usuarios[df_usuarios["email"] == email_sel].iloc[0]
    eu = usuario_atual()["email"]

    with st.container(border=True):
        st.markdown(
            f"<p style='font-size:16px;font-weight:500;color:#1A1A1A;"
            f"margin:0 0 6px;'>Gerenciar usuário — "
            f"{dados_sel.get('nome', '')} ({email_sel})</p>",
            unsafe_allow_html=True,
        )

        if email_sel == eu:
            st.info(
                "Este é o seu usuário. Por segurança, altere seus próprios "
                "dados pela página Minha Conta; perfil e status de admin "
                "só podem ser alterados por outro administrador."
            )
        else:
            ativo_atual = (
                str(dados_sel.get("ativo", "")).strip().lower() == "sim"
            )
            pendente = (
                str(dados_sel.get("ativo", "")).strip().lower() == "pendente"
            )
            banido = (
                str(dados_sel.get("ativo", "")).strip().lower() == "banido"
            )
            perfil_atual = str(dados_sel.get("perfil", "dtc")).strip().lower()
            if perfil_atual not in ("dtc", "gr", "admin"):
                perfil_atual = "dtc"

            if pendente:
                st.warning(
                    "Conta pendente de aprovação — ligue o toggle Ativo "
                    "para liberar o acesso."
                )
            if banido:
                st.error(
                    "Usuário banido — acesso bloqueado. Ligue o toggle "
                    "Ativo para reverter."
                )

            c1, c2, c3 = st.columns([1, 1, 2])
            with c1:
                novo_ativo = st.toggle(
                    "Ativo", value=ativo_atual, key=f"tg_ativo_{email_sel}"
                )
            with c2:
                novo_perfil = st.selectbox(
                    "Perfil", ["dtc", "gr", "admin"],
                    index=["dtc", "gr", "admin"].index(perfil_atual),
                    key=f"sel_perfil_{email_sel}",
                )

            if novo_ativo != ativo_atual:
                ok, msg = definir_ativo(email_sel, novo_ativo)
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()

            if novo_perfil != perfil_atual:
                ok, msg = definir_perfil(email_sel, novo_perfil)
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()

            st.markdown("---")
            st.markdown("<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>Redefinir senha</p>", unsafe_allow_html=True)
            modo = st.radio(
                "Modo", ["Gerar senha automática", "Definir manualmente"],
                horizontal=True, label_visibility="collapsed",
                key=f"rd_modo_{email_sel}",
            )

            if modo == "Gerar senha automática":
                if st.button("Gerar e redefinir", type="primary",
                             key=f"bt_gerar_{email_sel}"):
                    senha_gerada = gerar_senha_provisoria()
                    ok, msg = redefinir_senha(email_sel, senha_gerada)
                    if ok:
                        st.session_state["msg_reset"] = (
                            montar_mensagem_provisoria(email_sel, senha_gerada)
                        )
                        st.session_state["msg_reset_para"] = email_sel
                    else:
                        st.error(msg)

                if (st.session_state.get("msg_reset_para") == email_sel
                        and st.session_state.get("msg_reset")):
                    st.success(
                        "Senha redefinida. Copie a mensagem e envie ao usuário:"
                    )
                    st.code(st.session_state["msg_reset"], language=None)
                    botao_copiar(st.session_state["msg_reset"], "reset")
            else:
                with st.form(f"form_reset_{email_sel}", clear_on_submit=True):
                    c1, c2 = st.columns(2)
                    with c1:
                        nova = st.text_input("Nova senha", type="password")
                    with c2:
                        nova2 = st.text_input("Confirmar", type="password")
                    resetar = st.form_submit_button("Redefinir", type="primary")
                if resetar:
                    if nova != nova2:
                        st.error("As senhas não conferem.")
                    else:
                        ok, msg = redefinir_senha(email_sel, nova)
                        (st.success if ok else st.error)(msg)

            st.markdown("---")
            st.markdown(
                """
<style>
/* botão que abre o popover de banimento */
.st-key-pop_banir [data-testid="stPopover"] > div > button {
    background: #DC2626;
    color: #FFFFFF;
    border: none;
}
.st-key-pop_banir [data-testid="stPopover"] > div > button:hover {
    background: #B91C1C;
    color: #FFFFFF;
}
/* botão de confirmação dentro do popover */
div[class*="st-key-bt_ban_"] button {
    background: #DC2626;
    color: #FFFFFF;
    border: none;
}
div[class*="st-key-bt_ban_"] button:hover {
    background: #B91C1C;
    color: #FFFFFF;
}
/* botão que abre o popover de transferência (âmbar, estilo Power BI) */
.st-key-pop_transf [data-testid="stPopover"] > div > button {
    background: #F2C811;
    color: #1A1A1A;
    border: none;
}
.st-key-pop_transf [data-testid="stPopover"] > div > button:hover {
    background: #D9B00C;
    color: #1A1A1A;
}
/* botão de confirmação dentro do popover */
div[class*="st-key-bt_transf_"] button {
    background: #F2C811;
    color: #1A1A1A;
    border: none;
}
div[class*="st-key-bt_transf_"] button:hover {
    background: #D9B00C;
    color: #1A1A1A;
}
</style>
""",
                unsafe_allow_html=True,
            )
            c_ban, c_transf = st.columns(2)

            with c_ban:
                st.markdown("<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>Banir usuário</p>", unsafe_allow_html=True)
                st.caption(
                    "Bloqueia o acesso imediatamente, preservando o "
                    "histórico. Reversível pelo toggle Ativo."
                )
                if banido:
                    st.caption("Este usuário já está banido.")
                else:
                    with st.container(key="pop_banir"):
                        with st.popover("Banir usuário"):
                            st.markdown(
                                f"Confirmar o banimento de {email_sel}?"
                            )
                            if st.button("Confirmar banimento",
                                         key=f"bt_ban_{email_sel}"):
                                ok, msg = banir_usuario(email_sel)
                                (st.success if ok else st.error)(msg)
                                if ok:
                                    st.rerun()

            with c_transf:
                st.markdown("<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>Transferir titularidade</p>", unsafe_allow_html=True)
                st.caption(
                    "Move os vínculos de responsabilidade (consultorias "
                    "atendidas) para outro usuário — útil quando alguém "
                    "sai da empresa. Lançamentos históricos permanecem "
                    "no nome de quem os registrou."
                )
                dtc_origem = str(dados_sel.get("dtc_nome", "")).strip()
                if not dtc_origem:
                    st.caption(
                        "Este usuário não tem dtc_nome vinculado — "
                        "nada a transferir."
                    )
                else:
                    destinos = df_usuarios[
                        (df_usuarios["email"] != email_sel)
                        & (df_usuarios["dtc_nome"].astype(str).str.strip() != "")
                    ]["email"].tolist()
                    if not destinos:
                        st.caption(
                            "Nenhum outro usuário com dtc_nome vinculado "
                            "para receber a titularidade."
                        )
                    else:
                        with st.container(key="pop_transf"):
                            with st.popover("Transferir titularidade"):
                                destino = st.selectbox(
                                    "Transferir para",
                                    destinos,
                                    key=f"sel_transf_{email_sel}",
                                )
                                st.markdown(
                                    f"Os vínculos de {email_sel} passarão "
                                    f"para {destino}."
                                )
                                if st.button("Confirmar transferência",
                                             key=f"bt_transf_{email_sel}"):
                                    ok, msg = transferir_titularidade(
                                        email_sel, destino
                                    )
                                    (st.success if ok else st.error)(msg)

# ------------------------------------------------------------------------ log

with st.expander("Log de acesso"):
    try:
        df_log = ler_aba("log_acesso")
        if df_log.empty:
            st.info("Nenhum evento registrado ainda.")
        else:
            st.dataframe(
                df_log.sort_values("data_hora", ascending=False).head(100),
                use_container_width=True,
                hide_index=True,
            )
    except Exception:
        st.info("A aba log_acesso ainda não existe — será criada no primeiro login.")
