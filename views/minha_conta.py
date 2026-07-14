# -*- coding: utf-8 -*-
"""
views/minha_conta.py — Configurações da própria conta.

Todo usuário logado acessa, mas só vê e edita OS PRÓPRIOS dados
(a gestão de terceiros é exclusiva da página Usuários, do admin).

Funções: editar nome de exibição, trocar a própria senha (comprovando a
atual) e foto de perfil — miniatura 128x128 comprimida e gravada em base64
na coluna foto_b64 da aba usuarios (célula do Sheets comporta até 50k chars).
"""

import base64
from io import BytesIO

import streamlit as st
from PIL import Image

from src.auth import (
    usuario_atual, requer_login,
    atualizar_nome, trocar_senha, salvar_foto, remover_foto, obter_foto,
)

requer_login()  # defesa em profundidade

u = usuario_atual()
email = u["email"]

st.title("Minha Conta")
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-0.6rem 0 1rem;'>"
    "Gerencie as configurações da sua conta e do seu perfil</p>",
    unsafe_allow_html=True,
)


# ------------------------------------------------------------- processamento

def _processar_foto(arquivo) -> str | None:
    """Recorte quadrado central + 128x128 + JPEG comprimido -> base64."""
    try:
        img = Image.open(arquivo).convert("RGB")
    except Exception:
        return None

    # recorte quadrado central (evita foto achatada no círculo)
    largura, altura = img.size
    lado = min(largura, altura)
    esq = (largura - lado) // 2
    topo = (altura - lado) // 2
    img = img.crop((esq, topo, esq + lado, topo + lado)).resize((128, 128))

    # comprime até caber com folga no limite da célula
    for qualidade in (85, 75, 65, 50):
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=qualidade)
        b64 = base64.b64encode(buf.getvalue()).decode()
        if len(b64) <= 45000:
            return b64
    return None


# ------------------------------------------------------------------- perfil

c_foto, c_dados = st.columns([1, 3])

foto_atual = obter_foto(email)

with c_foto:
    if foto_atual:
        st.markdown(
            f"<img src='data:image/jpeg;base64,{foto_atual}' "
            f"style='width:128px;height:128px;border-radius:50%;"
            f"object-fit:cover;'/>",
            unsafe_allow_html=True,
        )
    else:
        inicial = (u.get("nome") or "?")[:1].upper()
        st.markdown(
            f"<div style='width:128px;height:128px;border-radius:50%;"
            f"background:#E8F8F0;color:#27AE60;font-size:52px;"
            f"line-height:128px;text-align:center;'>{inicial}</div>",
            unsafe_allow_html=True,
        )

with c_dados:
    st.markdown(
        f"""
        <div style='padding:4px 0;'>
        <p style='font-size:20px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>{u['nome']}</p>
        <p style='font-size:14px;color:#6B7280;margin:0 0 2px;'>{email}</p>
        <p style='font-size:12px;color:#27AE60;text-transform:uppercase;margin:0 0 8px;'>{u['perfil']}</p>
        <p style='font-size:13px;color:#6B7280;margin:0;'>
        DTC na base de atuação: {u.get('dtc_nome') or '— não vinculado —'}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("---")

# --------------------------------------------------------------- editar nome

st.markdown(
    "<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>"
    "Nome de exibição</p>",
    unsafe_allow_html=True,
)
with st.form("form_nome"):
    c1, c2 = st.columns([3, 1])
    with c1:
        novo_nome = st.text_input(
            "Nome", value=u["nome"], label_visibility="collapsed"
        )
    with c2:
        salvar_nome = st.form_submit_button(
            "Salvar", type="primary", use_container_width=True
        )

if salvar_nome:
    ok, msg = atualizar_nome(email, novo_nome)
    (st.success if ok else st.error)(msg)
    if ok:
        st.rerun()

st.markdown("---")

# --------------------------------------------------------------- trocar senha

st.markdown(
    "<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>"
    "Trocar senha</p>",
    unsafe_allow_html=True,
)
st.caption("Se você recebeu uma senha provisória, este é o lugar de trocá-la.")

with st.form("form_senha", clear_on_submit=True):
    senha_atual = st.text_input("Senha atual", type="password")
    c1, c2 = st.columns(2)
    with c1:
        nova = st.text_input("Nova senha", type="password")
    with c2:
        nova2 = st.text_input("Confirmar nova senha", type="password")
    trocar = st.form_submit_button("Alterar senha", type="primary")

if trocar:
    ok, msg = trocar_senha(email, senha_atual, nova, nova2)
    (st.success if ok else st.error)(msg)

st.markdown("---")

# -------------------------------------------------------------- foto de perfil

st.markdown(
    "<p style='font-size:15px;font-weight:500;color:#1A1A1A;margin:0 0 2px;'>"
    "Foto de perfil</p>",
    unsafe_allow_html=True,
)
st.caption(
    "A imagem é recortada em quadrado e reduzida para miniatura. "
    "Formatos: PNG ou JPG."
)

arquivo = st.file_uploader(
    "Foto", type=["png", "jpg", "jpeg"], label_visibility="collapsed"
)

if arquivo is not None:
    b64_nova = _processar_foto(arquivo)
    if b64_nova is None:
        st.error("Não foi possível processar a imagem. Tente outro arquivo.")
    else:
        c1, c2 = st.columns([1, 4])
        with c1:
            st.markdown(
                f"<img src='data:image/jpeg;base64,{b64_nova}' "
                f"style='width:96px;height:96px;border-radius:50%;"
                f"object-fit:cover;'/>",
                unsafe_allow_html=True,
            )
        with c2:
            st.caption("Prévia da nova foto.")
            if st.button("Salvar foto", type="primary", key="bt_salvar_foto"):
                ok, msg = salvar_foto(email, b64_nova)
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()

if foto_atual:
    if st.button("Remover foto atual", key="bt_remover_foto"):
        ok, msg = remover_foto(email)
        (st.success if ok else st.error)(msg)
        if ok:
            st.rerun()
