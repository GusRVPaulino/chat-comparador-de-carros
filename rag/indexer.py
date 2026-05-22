import json
import os
from rich.console import Console
from config import DATA_DIR, CAR_TYPES
from rag.store import get_collection, collection_exists_and_populated

console = Console(highlight=False)


def car_to_text(car: dict) -> str:
    """Converte um dicionário de carro em texto rico para embedding."""
    lines = [
        f"Marca: {car['marca']}",
        f"Modelo: {car['modelo']}",
        f"Tipo: {car['tipo']}",
        f"Ano: {car['ano']}",
        f"Preço base: {car['preco_base']}",
        f"Motor: {car['motor']}",
        f"Potência: {car['potencia']}",
        f"Torque: {car['torque']}",
        f"Transmissão: {car['transmissao']}",
        f"Tração: {car['tracao']}",
    ]

    if "consumo_cidade" in car:
        lines.append(f"Consumo cidade: {car['consumo_cidade']}")
        lines.append(f"Consumo estrada: {car['consumo_estrada']}")
    if "autonomia" in car:
        lines.append(f"Autonomia elétrica: {car['autonomia']}")
        lines.append(f"Bateria: {car['bateria']}")
        lines.append(f"Recarga rápida: {car['recarga_rapida']}")
    if "capacidade_carga" in car:
        lines.append(f"Capacidade de carga: {car['capacidade_carga']}")
        lines.append(f"Capacidade de reboque: {car['capacidade_reboque']}")
    if "camba" in car:
        lines.append(f"Cacamba: {car['camba']}")

    if "porta_malas" in car:
        lines.append(f"Porta-malas: {car['porta_malas']}")
    lines.append(f"Lugares: {car['lugares']}")
    lines.append(f"Altura do solo: {car['altura_solo']}")
    lines.append(f"Comprimento: {car['comprimento']}")

    if "diferenciais" in car:
        lines.append("Diferenciais e equipamentos: " + "; ".join(car["diferenciais"]))
    if "pros" in car:
        lines.append("Pontos positivos: " + "; ".join(car["pros"]))
    if "contras" in car:
        lines.append("Pontos negativos: " + "; ".join(car["contras"]))

    lines.append(f"Público-alvo: {car['publico_alvo']}")
    lines.append(f"Descrição geral: {car['descricao']}")

    return "\n".join(lines)


def index_car_type(car_type: str, force: bool = False) -> int:
    """Indexa todos os carros de um tipo no ChromaDB. Retorna quantos foram indexados."""
    data_file = os.path.join(DATA_DIR, f"{car_type}.json")
    if not os.path.exists(data_file):
        return 0

    if not force and collection_exists_and_populated(car_type):
        return 0

    with open(data_file, "r", encoding="utf-8") as f:
        cars = json.load(f)

    collection = get_collection(car_type, task_type="retrieval_document")

    # Limpa a coleção antes de reindexar
    if force:
        ids_existentes = collection.get()["ids"]
        if ids_existentes:
            collection.delete(ids=ids_existentes)

    documents, metadatas, ids = [], [], []
    for car in cars:
        doc_id = f"{car['marca']}_{car['modelo']}_{car['ano']}".replace(" ", "_").lower()
        documents.append(car_to_text(car))
        metadatas.append({
            "marca": car["marca"],
            "modelo": car["modelo"],
            "tipo": car["tipo"],
            "ano": str(car["ano"]),
            "preco": car["preco_base"],
        })
        ids.append(doc_id)

    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    return len(documents)


def build_all_indexes(force: bool = False):
    """Constrói (ou reconstrói) todos os índices."""
    total = 0
    for car_type in CAR_TYPES:
        console.print(f"  Indexando [cyan]{car_type.upper()}[/cyan]...", end=" ")
        count = index_car_type(car_type, force=force)
        if count > 0:
            console.print(f"[green]{count} modelos[/green]")
        else:
            console.print("[dim]ja indexado[/dim]")
        total += count
    return total


def retrieve(query: str, car_types: list[str] | None = None, top_k: int = 4) -> list[dict]:
    """Busca os carros mais relevantes para a query via similaridade semântica."""
    if car_types is None:
        car_types = CAR_TYPES

    results = []
    for car_type in car_types:
        if not collection_exists_and_populated(car_type):
            continue
        collection = get_collection(car_type, task_type="retrieval_query")
        res = collection.query(
            query_texts=[query],
            n_results=min(top_k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            results.append({
                "documento": doc,
                "metadata": meta,
                "score": 1 - dist,  # distância cosseno → similaridade
            })

    # Ordena por relevância e retorna os top_k globais
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]


def detect_car_types(query: str) -> list[str]:
    """Detecta quais tipos de carro são relevantes para a query."""
    q = query.lower()
    tipos = []

    suv_keywords = ["suv", "utilitário", "crossover", "bronco", "territory", "explorer",
                    "rav4", "tracker", "compass", "creta", "hr-v"]
    sedan_keywords = ["sedan", "mustang", "corolla", "civic", "virtus", "onix plus",
                      "passat", "jetta", "fusca", "cruze"]
    pickup_keywords = ["pickup", "caminhonete", "ranger", "hilux", "s10", "amarok",
                       "maverick", "saveiro", "frontier", "caçamba", "reboque"]
    eletrico_keywords = ["elétrico", "eletrico", "ev", "bateria", "autonomia", "recarga",
                         "mach-e", "model y", "id.4", "atto", "bolt", "ion", "carregamento"]

    if any(k in q for k in suv_keywords):
        tipos.append("suv")
    if any(k in q for k in sedan_keywords):
        tipos.append("sedan")
    if any(k in q for k in pickup_keywords):
        tipos.append("pickup")
    if any(k in q for k in eletrico_keywords):
        tipos.append("eletrico")

    return tipos if tipos else CAR_TYPES  # se não detectou nada, busca em tudo
