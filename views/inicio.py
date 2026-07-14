# -*- coding: utf-8 -*-
"""
views/inicio.py — Página inicial (conteúdo).
Configuração de página, login e sidebar ficam no roteador (Home.py).
"""

import streamlit as st

from src.auth import usuario_atual, eh_admin

u = usuario_atual()

st.markdown(
    "<h1 style='margin-bottom:0;'>Projeto Referência</h1>"
    "<p style='font-size:18px;color:#374151;margin-top:4px;'>"
    "Lançamento e Posicionamento de Produtos — Stine Seed</p>",
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div style='background:#FFFFFF;border:1px solid #E5E7EB;border-left:4px solid #27AE60;
    border-radius:10px;padding:20px;margin:1rem 0 1.5rem;'>
    <p style='font-size:12px;color:#6B7280;text-transform:uppercase;letter-spacing:0.05em;
    font-weight:600;margin:0 0 6px;'>Bem-vindo(a)</p>
    <p style='font-size:20px;color:#1A1A1A;font-weight:600;margin:0 0 8px;'>Olá, {u['nome']}!</p>
    <p style='font-size:14px;color:#374151;margin:0;line-height:1.6;'>
    Use o menu lateral para acessar os módulos. Registros de investimento e retorno
    ficam vinculados ao seu usuário automaticamente.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def card(titulo: str, subtitulo: str, descricao: str) -> None:
    st.markdown(
        f"""
        <div style='background:#FFFFFF;border:1px solid #E5E7EB;border-radius:10px;
        padding:20px;margin-bottom:1rem;min-height:150px;'>
        <p style='font-size:17px;font-weight:700;color:#1A1A1A;margin:0 0 2px;'>{titulo}</p>
        <p style='font-size:12px;color:#6B7280;margin:0 0 10px;'>{subtitulo}</p>
        <p style='font-size:14px;color:#374151;margin:0;line-height:1.5;'>{descricao}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


c1, c2 = st.columns(2)
with c1:
    card(
        "Registrar Investimento",
        "Em construção",
        "Lançamento de investimentos por consultoria e safra: sementes para ensaio, "
        "eventos, visitas técnicas e outros.",
    )
with c2:
    card(
        "Registrar Retorno",
        "Em construção",
        "Lançamento de indicadores de retorno por consultoria e safra, base do "
        "cálculo de ROI.",
    )

if eh_admin():
    c3, c4 = st.columns(2)
    with c3:
        card(
            "Usuários",
            "Disponível no menu",
            "Cadastre usuários, aprove contas, defina perfis e redefina senhas.",
        )
    with c4:
        card(
            "Minha Conta",
            "Em construção",
            "Edite seus dados, troque sua senha e adicione uma foto de perfil.",
        )
