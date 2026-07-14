# -*- coding: utf-8 -*-
"""
src/ibge.py — Municípios oficiais via API de localidades do IBGE.

Uso nos formulários: selectbox de UF -> selectbox de municípios daquela UF,
com grafia oficial garantida na fonte. Cache de 24h; se a API falhar, o
formulário degrada para digitação livre (o chamador decide).
"""

import requests
import streamlit as st

UFS = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
]

_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"


@st.cache_data(ttl=60 * 60 * 24, show_spinner=False)
def municipios(uf: str) -> list[str]:
    """Nomes oficiais dos municípios da UF, ordenados. [] se a API falhar."""
    try:
        resp = requests.get(
            _URL.format(uf=uf), params={"orderBy": "nome"}, timeout=8
        )
        resp.raise_for_status()
        return [m["nome"] for m in resp.json()]
    except Exception:
        return []
