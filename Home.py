# -*- coding: utf-8 -*-
"""
Home.py — ponto de entrada e roteador do app.
Roda com: streamlit run Home.py

Fluxo:
  1. Configuração da página e bloqueio de indexação
  2. requer_login(): quem não está logado vê a tela de login e para aqui
  3. st.navigation(): o menu lateral é montado conforme o perfil —
     páginas de admin nem aparecem para usuários dtc
"""

import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.auth import requer_login, eh_admin, sidebar_usuario

st.set_page_config(
    page_title="Projeto Referência em Lançamento e Posicionamento de Produtos",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Bloqueio de indexação por buscadores
st.markdown('<meta name="robots" content="noindex, nofollow">', unsafe_allow_html=True)

requer_login()

# ------------------------------------------------ menu conforme o perfil

paginas = [
    st.Page("views/inicio.py", title="Início", default=True),
    st.Page("views/consultorias.py", title="Informações Consultorias"),
    st.Page("views/influenciadores.py", title="Influenciadores"),
    st.Page("views/investimentos.py", title="Investimentos"),
]

if eh_admin():
    paginas.append(st.Page("views/admin_usuarios.py", title="Usuários"))
    paginas.append(st.Page("views/materiais.py", title="Materiais"))

paginas.append(st.Page("views/minha_conta.py", title="Minha Conta"))

navegacao = st.navigation(paginas)

sidebar_usuario()

navegacao.run()
