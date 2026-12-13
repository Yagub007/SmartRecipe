"""«Схожі рецепти»: content-based similarity.

Each recipe becomes a bag of tokens: its ingredients (``ing<id>``, basics such as water excluded),
tags, category and the words of its name. TF-IDF down-weights ingredients that occur everywhere (salt,
oil), and recipes are compared by cosine similarity. Only recipes the user may see are compared, and
results still go through the dietary hard filter.
"""
from __future__ import annotations

from apps.catalog.normalization import normalize_name


def recipe_tokens(cand) -> list[str]:
    tokens = [f"ing{r.ingredient_id}" for r in cand.required if r.ingredient_id and not r.assumed_available]
    tokens += [f"tag_{normalize_name(t).replace(' ', '_')}" for t in cand.tags]
    tokens.append(f"cat_{cand.category}")
    tokens += [f"w_{w}" for w in normalize_name(cand.name).split() if len(w) > 3]
    return tokens


def similarity_matrix(candidates):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel

    docs = [" ".join(recipe_tokens(c)) for c in candidates]
    vec = TfidfVectorizer(token_pattern=r"\S+", lowercase=False, sublinear_tf=True)
    X = vec.fit_transform(docs)  # rows are L2-normalised, so the linear kernel is the cosine
    return linear_kernel(X, X)


def similar_recipes(target_id: int, candidates, limit: int = 5, min_similarity: float = 0.05) -> list[tuple[object, float, list[str]]]:
    """Returns [(candidate, similarity, shared ingredient names)] for the target recipe."""
    idx = next((i for i, c in enumerate(candidates) if c.recipe and c.recipe.id == target_id), None)
    if idx is None or len(candidates) < 2:
        return []
    sims = similarity_matrix(candidates)[idx]
    target_ings = {r.ingredient_id for r in candidates[idx].required if r.ingredient_id and not r.assumed_available}
    order = sorted((i for i in range(len(candidates)) if i != idx), key=lambda i: -sims[i])
    out = []
    for i in order:
        if sims[i] < min_similarity or len(out) >= limit:
            break
        shared = [r.name for r in candidates[i].required if r.ingredient_id in target_ings]
        out.append((candidates[i], float(sims[i]), shared))
    return out
