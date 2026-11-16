"""Synthetic, invented training rows for pipeline tests. Not real data, not for real training."""

import pandas as pd

ROOT_TEMPLATES = {
    "positive": [("en", "I love this item {i}, it works great"), ("es", "Me encanta el producto {i}, es excelente"),
                 ("ru", "Отличный товар {i}, очень доволен"), ("hi", "उत्पाद {i} बहुत अच्छा है")],
    "negative": [("en", "Item {i} broke quickly, terrible quality"), ("es", "El producto {i} es malo, no funciona"),
                 ("ru", "Товар {i} ужасный, сломался сразу"), ("hi", "उत्पाद {i} बहुत खराब है")],
    "neutral": [("en", "Order {i} was delivered on Tuesday"), ("es", "El pedido {i} llegó el martes"),
                ("ru", "Заказ {i} доставлен во вторник"), ("hi", "ऑर्डर {i} मंगलवार को आया")],
    "mixed": [("en", "Great screen on model {i}, but the battery is terrible"),
              ("es", "Buena pantalla en el modelo {i}, pero la batería es mala"),
              ("ru", "Хороший экран у модели {i}, но батарея ужасная"),
              ("hi", "मॉडल {i} की स्क्रीन अच्छी है, लेकिन बैटरी खराब है")],
}


def training_frame(repeats: int = 3) -> pd.DataFrame:
    rows = []
    for label, templates in ROOT_TEMPLATES.items():
        for i in range(repeats):
            for lang, template in templates:
                rows.append({"comment_id": f"{label}_{lang}_{i}", "text": template.format(i=i),
                             "language": lang, "sentiment": label})
    return pd.DataFrame(rows, dtype=str)
