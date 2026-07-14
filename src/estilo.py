# -*- coding: utf-8 -*-
"""
src/estilo.py — Estilo compartilhado dos formulários.

Replica o padrão visual do app Stine (FlutterFlow): seções em cards
brancos com título, campos pílula, seletores arredondados.
Uso nas páginas:
    from src.estilo import aplicar_estilo_formularios, secao
    aplicar_estilo_formularios()
    ...
    with st.container(border=True):
        secao("Informações Principais")
"""

import streamlit as st

_CSS_FORM = """
<style>
/* ---- campos pílula (texto, número, senha) */
.stTextInput [data-baseweb="input"],
.stNumberInput [data-baseweb="input"] {
    border-radius: 999px;
    border: 1px solid #D6DAE1;
    background: #FFFFFF;
    overflow: hidden;
}
.stTextInput [data-baseweb="input"]:focus-within,
.stNumberInput [data-baseweb="input"]:focus-within {
    border-color: #27AE60;
    box-shadow: 0 0 0 1px #27AE60;
}
.stTextInput input, .stNumberInput input {
    border: none;
    background: transparent;
    padding: 0.65rem 1.1rem;
}
.stTextInput input:focus, .stNumberInput input:focus {
    box-shadow: none;
    outline: none;
}

/* ---- seletores e multiseleção arredondados */
.stSelectbox [data-baseweb="select"] > div,
.stMultiSelect [data-baseweb="select"] > div {
    border-radius: 999px;
    border-color: #D6DAE1;
    background: #FFFFFF;
    padding-left: 0.5rem;
}
.stMultiSelect [data-baseweb="tag"] {
    border-radius: 999px;
}

/* ---- área de texto com cantos suaves */
.stTextArea textarea {
    border-radius: 16px;
    border-color: #D6DAE1;
}
.stTextArea textarea:focus {
    border-color: #27AE60;
    box-shadow: 0 0 0 1px #27AE60;
}

/* ---- labels discretos, como no app */
.stTextInput label, .stNumberInput label, .stSelectbox label,
.stMultiSelect label, .stTextArea label, .stDateInput label {
    font-size: 13px;
    color: #6B7280;
}

/* ---- cards de seção (st.container(border=True)) */
[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 14px;
    border-color: #E5E7EB;
    background: #FFFFFF;
}
</style>
"""


def aplicar_estilo_formularios() -> None:
    st.markdown(_CSS_FORM, unsafe_allow_html=True)


def secao(titulo: str, descricao: str = "") -> None:
    """Título de seção dentro de um card, no padrão do app."""
    html = (
        f"<p style='font-size:15px;font-weight:500;color:#1A1A1A;"
        f"margin:0 0 {'2px' if descricao else '10px'};'>{titulo}</p>"
    )
    if descricao:
        html += (
            f"<p style='font-size:12px;color:#6B7280;margin:0 0 10px;'>"
            f"{descricao}</p>"
        )
    st.markdown(html, unsafe_allow_html=True)


# ------------------------------------------------------------- botão de info

@st.cache_data(show_spinner=False)
def _icone_info_b64() -> str:
    """assets/centro-de-informacoes.png em base64, ou '' se não existir."""
    import base64
    import os

    caminho = os.path.join("assets", "centro-de-informacoes.png")
    if not os.path.exists(caminho):
        return ""
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode()


def botao_info(chave: str, tooltip: str, rotulo: str = "",
               tamanho: int = 22) -> bool:
    """Botão com o ícone padrão de informações do app.

    - `rotulo` opcional aparece em cinza ao lado do ícone
      (ex.: 'Informações' no cabeçalho de páginas).
    - Retorna True no clique (uso: `if botao_info(...): _modal()`).
    - Sem o PNG em assets, degrada para o emoji.
    """
    b64 = _icone_info_b64()
    if not b64:
        return st.button(rotulo or "ℹ️", key=chave, help=tooltip)

    st.markdown(
        f"""
<style>
.st-key-{chave} button {{
    background: transparent; border: none; padding: 0 4px;
    box-shadow: none;
    min-width: {tamanho + 12}px;
    min-height: {tamanho + 12}px;
    line-height: 1;
}}
.st-key-{chave} button:hover {{background: transparent; transform: scale(1.12);}}
.st-key-{chave} button p {{
    display: {'inline' if rotulo else 'none'};
    color: #6B7280; font-size: 14px; font-weight: 400;
    vertical-align: middle;
}}
.st-key-{chave} button::before {{
    content: "";
    display: inline-block;
    width: {tamanho}px; height: {tamanho}px;
    min-width: {tamanho}px; min-height: {tamanho}px;
    margin-right: {'8px' if rotulo else '0'};
    vertical-align: middle;
    background: url("data:image/png;base64,{b64}") center/contain no-repeat;
}}
</style>
""",
        unsafe_allow_html=True,
    )
    return st.button(rotulo or "info", key=chave, help=tooltip)


def estilizar_popover_info(chave_container: str, tamanho: int = 34) -> None:
    """Veste o gatilho de um st.popover com o ícone padrão de informações.

    Uso: envolva o popover em st.container(key=chave_container) e chame
    esta função antes dele. O rótulo do popover fica oculto e o ícone
    de assets/ assume o lugar — mesmo visual do botao_info, para
    contextos onde modal não funciona (dentro de st.dialog).
    """
    b64 = _icone_info_b64()
    if not b64:
        return
    st.markdown(
        f"""
<style>
.st-key-{chave_container} [data-testid="stPopover"] button {{
    background: transparent; border: none; padding: 0 4px;
    box-shadow: none;
    min-width: {tamanho + 12}px;
    min-height: {tamanho + 12}px;
    line-height: 1;
}}
.st-key-{chave_container} [data-testid="stPopover"] button:hover {{
    background: transparent; transform: scale(1.12);
}}
.st-key-{chave_container} [data-testid="stPopover"] button p,
.st-key-{chave_container} [data-testid="stPopover"] button svg {{
    display: none;
}}
.st-key-{chave_container} [data-testid="stPopover"] button::before {{
    content: "";
    display: inline-block;
    width: {tamanho}px; height: {tamanho}px;
    min-width: {tamanho}px; min-height: {tamanho}px;
    background: url("data:image/png;base64,{b64}") center/contain no-repeat;
}}
</style>
""",
        unsafe_allow_html=True,
    )
