"""SmartRecipe's own machine-learning models (no external API).

* ``intent``     – Ukrainian query classifier (TF-IDF char/word n-grams + one-vs-rest logistic regression)
                   for meal category, dietary intents and preferences;
* ``extract``    – deterministic time / servings extraction (numbers and Ukrainian number words);
* ``ranker``     – learning-to-rank model (gradient-boosted regression trees) over the explainable score
                   features plus the user's interaction history, with exact per-feature contributions;
* ``explain``    – Ukrainian explanation templates driven by those contributions;
* ``similarity`` – content-based recipe similarity (TF-IDF + cosine);
* ``training``   – reproducible training / evaluation (``python manage.py train_models``);
* ``bundle``     – versioned model artifact, loaded at runtime with a safe fallback.

Safety is never decided here: every result still passes ``apps.catalog.dietary``.
"""
