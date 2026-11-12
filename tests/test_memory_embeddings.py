from dataclasses import FrozenInstanceError

import pytest

from elion.core.memory.embeddings import (
    EmbeddingProvider,
    EmbeddingResult,
)


def criar_embedding(**overrides):
    dados = {
        "provider_id": "google",
        "model_id": "embedding-model",
        "dimensions": 3,
        "vector": [0.1, 0.2, 0.3],
    }
    dados.update(overrides)
    return EmbeddingResult(**dados)


def test_cria_embedding_valido():
    embedding = criar_embedding()

    assert embedding.provider_id == "google"
    assert embedding.model_id == "embedding-model"
    assert embedding.dimensions == 3
    assert embedding.vector == (0.1, 0.2, 0.3)


def test_converte_vetor_para_tupla():
    vector = [0.1, 0.2, 0.3]

    embedding = criar_embedding(vector=vector)
    vector.append(0.4)

    assert isinstance(embedding.vector, tuple)
    assert len(embedding.vector) == 3


def test_normaliza_valores_para_float():
    embedding = criar_embedding(vector=[1, 2, 3])

    assert embedding.vector == (1.0, 2.0, 3.0)
    assert all(isinstance(value, float) for value in embedding.vector)


def test_rejeita_provider_id_vazio():
    with pytest.raises(ValueError):
        criar_embedding(provider_id=" ")


def test_rejeita_model_id_vazio():
    with pytest.raises(ValueError):
        criar_embedding(model_id="")


@pytest.mark.parametrize("dimensions", [0, -1])
def test_rejeita_dimensao_nao_positiva(dimensions):
    with pytest.raises(ValueError):
        criar_embedding(dimensions=dimensions)


@pytest.mark.parametrize("dimensions", [True, 3.0, "3"])
def test_rejeita_dimensao_nao_inteira(dimensions):
    with pytest.raises(TypeError):
        criar_embedding(dimensions=dimensions)


def test_rejeita_dimensao_incompativel():
    with pytest.raises(ValueError):
        criar_embedding(dimensions=2)


def test_rejeita_vetor_de_tipo_invalido():
    with pytest.raises(TypeError):
        criar_embedding(vector="0.1,0.2,0.3")


@pytest.mark.parametrize(
    "value",
    [True, "0.1", None],
)
def test_rejeita_valores_nao_numericos(value):
    with pytest.raises(TypeError):
        criar_embedding(vector=[value, 0.2, 0.3])


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), -float("inf")],
)
def test_rejeita_valores_nao_finitos(value):
    with pytest.raises(ValueError):
        criar_embedding(vector=[value, 0.2, 0.3])


def test_embedding_e_imutavel():
    embedding = criar_embedding()

    with pytest.raises(FrozenInstanceError):
        embedding.dimensions = 4


def test_provider_abstrato_nao_pode_ser_instanciado():
    with pytest.raises(TypeError):
        EmbeddingProvider()


def test_normaliza_espacos_do_provider_id():
    embedding = criar_embedding(provider_id="  google  ")

    assert embedding.provider_id == "google"


def test_normaliza_espacos_do_model_id():
    embedding = criar_embedding(model_id="  embedding-model  ")

    assert embedding.model_id == "embedding-model"
